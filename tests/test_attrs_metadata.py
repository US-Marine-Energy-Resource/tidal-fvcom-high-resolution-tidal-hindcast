"""Behavioral and regression tests for metadata standardization and citations."""

import numpy as np
import pytest
import xarray as xr

from tidal_fvcom.attrs_manager import extract_git_repo_versioning
from tidal_fvcom.citation_manager import format_standard_citation
from tidal_fvcom.config import config
from tidal_fvcom.standardize import FVCOMStandardizer


def test_contributor_names_match_roles_count():
    attrs = config["global_attributes"]
    names = [n.strip() for n in attrs["contributor_name"].split(",")]
    roles = [r.strip() for r in attrs["contributor_role"].split(",")]
    assert len(names) == len(roles)


def test_ugrid_mesh_topology_preserved_by_standardizer():
    std = FVCOMStandardizer()
    ds = xr.Dataset(
        {
            "nv": (("face_node_index", "face"), np.array([[1], [2], [3]], dtype=np.int32)),
        },
        coords={
            "lon_node": ("node", np.array([0.0, 1.0, 0.0], dtype=np.float32)),
            "lat_node": ("node", np.array([0.0, 0.0, 1.0], dtype=np.float32)),
            "lon_center": ("face", np.array([0.33], dtype=np.float32)),
            "lat_center": ("face", np.array([0.33], dtype=np.float32)),
        },
    )
    ds = std._add_mesh_topology_attrs(ds)
    ds = std.add_face_nodes_dimension(
        ds,
        {
            "lat_face_nodes": np.array([[0.0, 0.0, 1.0]], dtype=np.float32),
            "lon_face_nodes": np.array([[0.0, 1.0, 0.0]], dtype=np.float32),
        },
    )
    required = config["standardized_variable_specification"]
    ds = std.clean_variables(ds, required)

    assert "mesh" in ds
    assert ds["mesh"].dtype == np.int32
    assert ds["mesh"].dims == ()
    assert ds["mesh"].attrs["cf_role"] == "mesh_topology"
    assert ds["mesh"].attrs["face_node_connectivity"] == "nv"
    assert ds["mesh"].attrs["face_dimension"] == "face"


def test_extract_git_repo_versioning_uses_configured_url():
    repo_url = config["code"]["repository_url"]
    meta = extract_git_repo_versioning(repository_url=repo_url)
    assert meta["code_url"] == f"{repo_url}/tree/{meta['code_version']}"


def test_location_citations_have_no_doubled_doi_prefix():
    for loc_key, loc in config["location_specification"].items():
        assert "https://doi.org/https://doi.org/" not in loc["citation"], (
            f"Doubled DOI prefix in {loc_key} citation"
        )


def test_format_standard_citation():
    assert format_standard_citation("iec_62600_201") == "IEC/TS 62600-201 Ed. 1.0 (2015)"

    with pytest.raises(ValueError):
        format_standard_citation("mhkdr_submission")
