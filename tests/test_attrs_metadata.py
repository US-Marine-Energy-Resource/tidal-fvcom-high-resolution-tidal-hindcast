"""Behavioral and regression tests for metadata standardization and citations."""

import numpy as np
import xarray as xr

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
