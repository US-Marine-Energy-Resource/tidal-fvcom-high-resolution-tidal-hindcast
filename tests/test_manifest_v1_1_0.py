import json

from tidal_fvcom import file_manager
from tidal_fvcom.config import config
from tidal_fvcom.steps import generate_parquet_partition_manifest_json as gen


def fake_metadata(partition_dir, location_name, config, use_cache=True):
    # Two points in one grid cell, one in another
    points = [
        (1, 56.1234567, -134.7890123, (56, -134, 12, 78)),
        (2, 56.1255555, -134.7811111, (56, -134, 12, 78)),
        (3, 56.2000000, -134.1000000, (56, -134, 20, 10)),
    ]
    return [
        {
            "face_id": face_id,
            "lat": lat,
            "lon": lon,
            "location": location_name,
            "dataset": config["dataset"]["name"],
            "temporal": "30m",
            "partition": dict(zip(["lat_deg", "lon_deg", "lat_dec", "lon_dec"], p)),
            "file_path": "x.parquet",
        }
        for face_id, lat, lon, p in points
    ]


def test_generate_v1_1_0_manifest(tmp_path, monkeypatch):
    # Runs the manifest generator end to end with the real config.
    # Only the partition scan and the NetCDF bounds read are replaced,
    # because the data is on the HPC.

    # Every location gets a partition dir, so selection must come from config
    def partition_dir(config, location, use_temp_base_path=False):
        d = tmp_path / "data" / location["output_name"]
        d.mkdir(parents=True, exist_ok=True)
        return d

    monkeypatch.setattr(file_manager, "get_vap_partition_output_dir", partition_dir)
    monkeypatch.setattr(gen, "scan_parquet_partitions", fake_metadata)
    monkeypatch.setattr(gen, "extract_geospatial_bounds_from_nc", lambda c, loc: None)
    out = tmp_path / "manifest" / "v1.1.0"
    out.mkdir(parents=True)

    manifest = gen.generate_compact_manifest(config, out)

    # The manifest file is self-describing for dataset v1.1.0
    on_disk = json.loads((out / "manifest_1.1.0.json").read_text())
    assert on_disk["manifest_version"] == "1.1.0"
    assert on_disk["spec_version"] == "2.0.0"
    assert on_disk["dataset"]["name"] == "doe_h2o_high_res_tidal"

    # Only locations released at v1.1.0 are listed
    assert list(manifest["locations"]) == ["AK_southeast"]
    se = manifest["locations"]["AK_southeast"]
    assert se["latest_version"] == "1.1.0"
    assert list(se["versions"]) == ["1.1.0"]
    assert se["temporal"] == "30m"
    assert se["date"] == "20080101"
    assert se["point_count"] == 3

    # Paths use the new dataset name and version
    assert ".doe_h2o_high_res_tidal." in manifest["path_template"]["template"]
    example = manifest["path_template"]["example"]
    assert example.startswith("AK_southeast/v1.1.0/b1_vap_by_point_partition/")
    assert example.endswith(".b1.20080101.000000.v1.1.0.parquet")

    # One grid detail file per grid cell, all at v1.1.0
    grid_files = list((out / "grids").rglob("*.json"))
    assert len(grid_files) == 2
    for f in grid_files:
        details = json.loads(f.read_text())
        assert details["data_version"] == "1.1.0"
        assert details["location"] == "AK_southeast"

    # A second run over the existing manifest keeps version 1.1.0
    second = gen.generate_compact_manifest(config, out, gen.load_existing_manifest(out))
    assert second["manifest_version"] == "1.1.0"
    assert [p.name for p in out.glob("manifest_*.json")] == ["manifest_1.1.0.json"]
