"""Unit tests for v2.0.0 global metadata and dataset citation."""

from tidal_fvcom.citation_manager import format_references
from tidal_fvcom.config import config


def test_global_feature_type_and_institution():
    attrs = config["global_attributes"]
    assert attrs["featureType"] == "timeSeriesProfile"
    assert attrs["institution"] == "Pacific Northwest National Laboratory (PNNL)"


def test_contributor_order_roles_and_publisher():
    attrs = config["global_attributes"]
    names = [n.strip() for n in attrs["contributor_name"].split(",")]
    roles = [r.strip() for r in attrs["contributor_role"].split(",")]

    assert len(names) == len(roles)
    role_by_name = dict(zip(names, roles))

    # Creator is Zhaoqing Yang; Taiping Wang is 2nd author (first contributor)
    assert attrs["creator_name"] == "Zhaoqing Yang"
    assert names[0] == "Taiping Wang"
    assert role_by_name["Taiping Wang"] == "author"

    # Southeast Alaska authors
    assert role_by_name["Matthew Willi Brand"] == "author"
    assert role_by_name["Yicheng Huang"] == "author"

    # NLR PI and publisher
    assert role_by_name["Guilherme Castelao"] == "principalInvestigator"
    assert attrs["publisher_name"] == "Guilherme Castelao"
    assert attrs["publisher_email"] == "gpimenta@nlr.gov"

    # Contributor URLs all have explicit https scheme
    urls = [u.strip() for u in attrs["contributor_url"].split(",")]
    assert all(u.startswith("https://") for u in urls)


def test_mhkdr_submission_citation_authors():
    citation = format_references(["mhkdr_submission"])
    assert "Yang, Zhaoqing" in citation
    assert "Taiping Wang" in citation
    assert "Matthew Willi Brand" in citation
    assert "Yicheng Huang" in citation
    assert "Guilherme Castelao" in citation
    assert citation.index("Yang, Zhaoqing") < citation.index("Taiping Wang")
    assert citation.index("Taiping Wang") < citation.index("Mithun Deb")
