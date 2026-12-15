import random
import sys
from pathlib import Path

import numpy as np
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.app import BoundedLRUCache
from backend.bgp_router import BGPPolicyRouter, RoutingPolicy
from cpp_engine import nexus_engine

GRAPH_DIR = PROJECT_ROOT / "data" / "compiled_graph"


@pytest.fixture(scope="module")
def engine():
    assert (GRAPH_DIR / "fwd_offsets.bin").exists(), "Compiled graph missing in data/compiled_graph/"
    return nexus_engine.CSRGraphEngine(str(GRAPH_DIR), True)


@pytest.fixture(scope="module")
def router(engine):
    return BGPPolicyRouter(engine, GRAPH_DIR)


@pytest.fixture(scope="module")
def sample_pairs(engine, router):
    fwd_off = np.fromfile(GRAPH_DIR / "fwd_offsets.bin", dtype=np.uint64)
    rev_off = np.fromfile(GRAPH_DIR / "rev_offsets.bin", dtype=np.uint64)
    starts = np.flatnonzero((np.diff(fwd_off) >= 10) & (router.asn > 0)).tolist()
    targets = np.flatnonzero((np.diff(rev_off) >= 10) & (router.asn > 0)).tolist()

    rng = random.Random(1337)
    pairs = []
    for _ in range(400):
        s, t = rng.choice(starts), rng.choice(targets)
        if s != t and router.asn[s] != router.asn[t]:
            r = engine.bidirectional_bfs(s, t)
            if r.found and r.hops >= 2:
                pairs.append((s, t))
                if len(pairs) >= 25:
                    break
    assert len(pairs) >= 10, "Could not sample enough connected cross-AS pairs"
    return pairs


def test_trivial_self_path(engine):
    res = engine.bidirectional_bfs(0, 0)
    assert res.found is True
    assert res.hops == 0
    assert list(res.path) == [0]
    assert res.verified is True


def test_bibfs_matches_bfs_exactness(engine, sample_pairs):
    for s, t in sample_pairs:
        r_bfs = engine.bfs(s, t)
        r_bi = engine.bidirectional_bfs(s, t)
        assert r_bfs.found == r_bi.found
        assert r_bfs.hops == r_bi.hops
        assert r_bi.verified is True
        assert engine.verify_path(r_bi.path, s, t) is True


def test_bgp_valley_free_and_verified_edges(engine, router, sample_pairs):
    policy = RoutingPolicy(valley_free=True, ttl=16)
    converged = 0
    for s, t in sample_pairs:
        res = router.route(s, t, policy, _compute_pre_outage=False)
        if res["found"]:
            converged += 1
            assert res["verified"] is True
            assert res["is_valley_free"] is True
            assert res["hops"] <= 16
            node_ids = [step["id"] for step in res["path"]]
            assert engine.verify_path(node_ids, s, t) is True
    assert converged > 0


def test_link_cut_outage_is_respected(router, sample_pairs):
    for s, t in sample_pairs:
        base = router.route(s, t, RoutingPolicy(valley_free=True, ttl=16), _compute_pre_outage=False)
        if not base["found"] or len(base["path"]) < 3:
            continue
        u = base["path"][0]["id"]
        v = base["path"][1]["id"]
        outage_res = router.route(s, t, RoutingPolicy(valley_free=True, ttl=16, cut_edges={(u, v)}))
        if outage_res["found"]:
            edges_used = {
                (outage_res["path"][i]["id"], outage_res["path"][i + 1]["id"])
                for i in range(len(outage_res["path"]) - 1)
            }
            assert (u, v) not in edges_used
            assert outage_res["reconvergence"] is not None
        return
    pytest.skip("No multi-hop BGP route found to inject cut")


def test_ttl_enforcement(router, sample_pairs):
    for s, t in sample_pairs:
        res = router.route(s, t, RoutingPolicy(valley_free=True, ttl=1), _compute_pre_outage=False)
        assert res["found"] is False


def test_lru_fib_cache_eviction():
    cache = BoundedLRUCache(capacity=2)
    cache.put("a", 1)
    cache.put("b", 2)
    assert cache.get("a") == 1  # refreshes "a"
    cache.put("c", 3)           # evicts "b"
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3
    assert cache.stats()["evictions"] == 1