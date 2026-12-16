"""End to end test of zarr_manager on small synthetic b1 partitions.

Run with:
    python -m pytest tests/test_zarr_manager.py
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from tidal_fvcom import zarr_manager as zm

N_FACE, N_NODE, N_SIGMA = 350, 180, 3

LOCATION = {
    "output_name": "XX_test",
    "start_date_utc": "2005-01-01 00:00:00",
    "expected_delta_t_seconds": 3600,
    "face_count": N_FACE,
    "sigma_layers": N_SIGMA,
}

CONFIG = {
    "dataset": {
        "name": "doe_h2o_high_res_tidal",
        "version": "1.1.0",
        "encoding": {
            "chunk_spec": {"target_size_mb": 6.4, "multiple": 100, "preferred_dim": "face"},
            "var": {"time": {"units": "seconds since 1970-01-01", "calendar": "proleptic_gregorian"}},
        },
    },
    # Tiny budget so the test gets more than one write task.
    "zarr": {"memory_budget_gb": 0.02},
}


def _write_partition(path, start, value):
    t = pd.date_range(start, periods=120, freq="1h")
    ds = xr.Dataset(
        {
            "u": (("time", "sigma_layer", "face"), np.random.rand(120, N_SIGMA, N_FACE).astype("float32"), {"units": "m/s"}),
            "speed_depth_avg": (("time", "face"), np.full((120, N_FACE), value, "float32")),
            "zeta": (("time", "node"), np.random.rand(120, N_NODE).astype("float32")),
            "h_center": (("face",), np.arange(N_FACE, dtype="float32"), {"long_name": "depth"}),
            "nv": (("face_node_index", "face"), np.ones((3, N_FACE), dtype="int32")),
            "vap_jurisdiction": (("face",), np.array(["EEZ"] * N_FACE)),
            "scalar_float": ((), np.float32(3.5), {"units": "m"}),
            "scalar_str": ((), np.array("label")),
        },
        coords={"time": t},
        attrs={"title": "synthetic b1"},
    )
    ds.to_netcdf(
        path,
        engine="h5netcdf",
        encoding={"time": {"units": "seconds since 1970-01-01", "dtype": "int64"}},
    )


@pytest.fixture
def b1_dir(tmp_path):
    d = tmp_path / "b1"
    d.mkdir()
    # Gap before the third partition to check NaN padding.
    for i, start in enumerate(["2005-01-01", "2005-01-06", "2005-01-16"]):
        _write_partition(d / f"part_{i}.nc", start, i)
    return d


def test_task_count_from_config_only():
    assert zm.task_count(LOCATION, CONFIG) == 2


def test_build_store_end_to_end(b1_dir, tmp_path):
    files = zm.list_b1_files(b1_dir)
    store = tmp_path / zm.zarr_store_name(CONFIG, LOCATION)
    build_dir = tmp_path / "build"

    plan = zm.build_plan(files, LOCATION, CONFIG, store)
    zm.save_plan(plan, build_dir)
    assert plan["n_tasks"] == 2
    assert plan["variables"]["u"]["chunks"] == [8760, 1, 100]
    assert plan["variables"]["zeta"]["chunks"] == [8760, 100]
    assert plan["blocks"]["face"] == [[0, 200], [200, 350]]

    zm.create_store(plan, CONFIG)
    assert zm.missing_blocks(plan, build_dir) == [0, 1]
    for i in range(plan["n_tasks"]):
        zm.write_block(plan, i, build_dir)
    summary = zm.finalize_store(plan, build_dir)
    assert summary["n_tasks"] == 2
    assert (build_dir / zm.COMPLETE_MARKER).exists()

    ds = xr.open_zarr(store, consolidated=True)
    assert ds.sizes == {"time": 8760, "sigma_layer": N_SIGMA, "face": N_FACE, "node": N_NODE, "face_node_index": 3}
    assert str(ds.time.values[0]) == "2005-01-01T00:00:00.000000000"
    assert str(ds.time.values[-1]) == "2005-12-31T23:00:00.000000000"
    sda = ds.speed_depth_avg.isel(face=5).values
    assert sda[0] == 0.0 and sda[130] == 1.0 and sda[400] == 2.0
    assert np.isnan(sda[300])
    assert ds.vap_jurisdiction.values[0] == "EEZ"
    assert float(ds.h_center[10]) == 10.0
    assert ds.u.attrs["units"] == "m/s"
    assert ds.attrs["title"] == "synthetic b1"


def test_overlapping_partitions_rejected(b1_dir, tmp_path):
    _write_partition(b1_dir / "part_dup.nc", "2005-01-03", 9)
    with pytest.raises(ValueError, match="Overlapping"):
        zm.build_plan(zm.list_b1_files(b1_dir), LOCATION, CONFIG, tmp_path / "x.zarr")
