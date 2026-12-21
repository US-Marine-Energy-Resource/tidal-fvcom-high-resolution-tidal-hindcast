"""Behavioral and regression tests for metadata standardization and citations."""

from tidal_fvcom.config import config


def test_contributor_names_match_roles_count():
    attrs = config["global_attributes"]
    names = [n.strip() for n in attrs["contributor_name"].split(",")]
    roles = [r.strip() for r in attrs["contributor_role"].split(",")]
    assert len(names) == len(roles)
