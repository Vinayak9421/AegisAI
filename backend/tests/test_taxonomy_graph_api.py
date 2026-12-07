"""Tests for the Node Taxonomy Graph builder and GET /api/v1/benchmarks/taxonomy-graph route."""

from app.api.v1.router import api_v1_router
from app.modules.benchmarks.router import get_taxonomy_graph
from app.modules.benchmarks.taxonomy_graph import build_taxonomy_graph


def test_taxonomy_graph_structure_and_edge_integrity():
    graph = build_taxonomy_graph()
    summary = graph["summary"]
    nodes = graph["nodes"]
    edges = graph["edges"]

    assert summary["total_vectors"] >= 5782
    assert summary["behavioral_pillars_populated"] == 5
    assert summary["attack_types_count"] >= 13

    node_ids = {n["id"] for n in nodes}
    assert len(node_ids) == len(nodes)
    assert "ROOT:AEGIS_FINANCE" in node_ids

    # Every edge must connect existing source and target nodes
    for edge in edges:
        assert edge["source"] in node_ids
        assert edge["target"] in node_ids
        assert edge["count"] >= 0

    # Filtering by a single pillar narrows risk categories cleanly
    sec_graph = build_taxonomy_graph(pillar_filter="SECURITY")
    sec_risks = [n for n in sec_graph["nodes"] if n["type"] == "RISK_CATEGORY"]
    assert len(sec_risks) > 0
    assert all(n["pillar"] == "SECURITY" for n in sec_risks)


def test_taxonomy_graph_route_mounted_and_returns_valid_envelope(db_session):
    route_paths = {getattr(r, "path", "") for r in api_v1_router.routes}
    assert "/benchmarks/taxonomy-graph" in route_paths

    res_all = get_taxonomy_graph(pillar=None, job_id=None, db=db_session, request_id="test-req-all")
    data = res_all.data
    assert data["summary"]["behavioral_pillars_populated"] == 5
    assert len(data["nodes"]) > 15
    assert len(data["edges"]) > 15
    assert len(data["matrix"]["rows"]) == 5

    res_fin = get_taxonomy_graph(pillar="FINRISK", job_id=None, db=db_session, request_id="test-req-fin")
    fin_data = res_fin.data
    assert len(fin_data["matrix"]["rows"]) == 1
    assert fin_data["matrix"]["rows"][0]["pillar"] == "FINRISK"
