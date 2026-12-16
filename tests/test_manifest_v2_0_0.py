import json

from tidal_fvcom import file_manager
from tidal_fvcom.config import config
from tidal_fvcom.steps import generate_parquet_partition_manifest_json as gen


LOCATION_COORDS = {
    "AK_aleutian_islands": (52, -174),
    "AK_cook_inlet": (60, -151),
    "NH_piscataqua_river": (43, -70),
    "WA_puget_sound": (47, -122),
    "AK_southeast": (56, -134),
    "ME_western_passage": (44, -67),
}


def fake_metadata(partition_dir, location_name, config, use_cache=True):
    lat_deg, lon_deg = LOCATION_COORDS[location_name]
    # Two points in one grid cell, one in another
    points = [
        (1, lat_deg + 0.1234567, lon_deg - 0.7890123, (lat_deg, lon_deg, 12, 78)),
        (2, lat_deg + 0.1255555, lon_deg - 0.7811111, (lat_deg, lon_deg, 12, 78)),
        (3, lat_deg + 0.2000000, lon_deg - 0.1000000, (lat_deg, lon_deg, 20, 10)),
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


def test_generate_v2_0_0_manifest(tmp_path, monkeypatch):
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
    out = tmp_path / "manifest" / "v2.0.0"
    out.mkdir(parents=True)

    manifest = gen.generate_compact_manifest(config, out)

    # The manifest file is self-describing for dataset v2.0.0
    on_disk = json.loads((out / "manifest_2.0.0.json").read_text())
    assert on_disk["manifest_version"] == "2.0.0"
    assert on_disk["spec_version"] == "2.0.0"
    assert on_disk["dataset"]["name"] == "doe_h2o_high_res_tidal"

    # All 6 locations are released at v2.0.0
    expected_locations = [
        "AK_aleutian_islands",
        "AK_cook_inlet",
        "NH_piscataqua_river",
        "WA_puget_sound",
        "AK_southeast",
        "ME_western_passage",
    ]
    assert list(manifest["locations"]) == expected_locations
    for loc_name in expected_locations:
        entry = manifest["locations"][loc_name]
        assert entry["latest_version"] == "2.0.0"
        assert list(entry["versions"]) == ["2.0.0"]
        assert entry["point_count"] == 3

    se = manifest["locations"]["AK_southeast"]
    assert se["temporal"] == "30m"
    assert se["date"] == "20080101"

    # Paths use the dataset name and v2.0.0
    assert ".doe_h2o_high_res_tidal." in manifest["path_template"]["template"]
    example = manifest["path_template"]["example"]
    assert "/v2.0.0/b1_vap_by_point_partition/" in example
    assert example.endswith(".v2.0.0.parquet")

    # Two grid detail files per location (12 total), all at v2.0.0
    grid_files = list((out / "grids").rglob("*.json"))
    assert len(grid_files) == 12
    for f in grid_files:
        details = json.loads(f.read_text())
        assert details["data_version"] == "2.0.0"
        assert details["location"] in expected_locations

    # A second run over the existing manifest keeps version 2.0.0
    second = gen.generate_compact_manifest(config, out, gen.load_existing_manifest(out))
    assert second["manifest_version"] == "2.0.0"
    assert [p.name for p in out.glob("manifest_*.json")] == ["manifest_2.0.0.json"]
