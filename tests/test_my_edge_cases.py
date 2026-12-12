"""Test riêng cho các trường hợp biên của digest, gate, release và drift."""

import json

import pytest

from lab.bundle import compute_digest
from lab.drift import psi
from lab.gate import QUALITY_CHECKS, decide
from test_public import FakeBundle, FakeRegistry  # noqa: E402

BUNDLE = {"name": "x", "model": "logix-mini", "params": {"temperature": 0.2, "max_tokens": 256},
          "prompt": "Trả về JSON", "tools": [{"name": "lookup_order", "parameters": {"order_id": "string"}}]}


# ---------- digest ----------
def test_digest_independent_of_nested_key_order():
    reordered = {"tools": BUNDLE["tools"], "prompt": BUNDLE["prompt"],
                 "params": {"max_tokens": 256, "temperature": 0.2}, "model": "logix-mini"}
    assert compute_digest(reordered) == compute_digest(BUNDLE)


@pytest.mark.parametrize("field", ["name", "description", "commit_message", "owner"])
def test_digest_ignores_non_pinned(field):
    assert compute_digest({**BUNDLE, field: "khác"}) == compute_digest(BUNDLE)


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(model="logix-pro"),
    lambda d: d.update(prompt=d["prompt"] + " "),
    lambda d: d["params"].update(max_tokens=40),
    lambda d: d["tools"][0].update(parameters={"orderId": "string"}),
])
def test_digest_changes_on_any_pinned_change(mutate):
    other = json.loads(json.dumps(BUNDLE))
    mutate(other)
    assert compute_digest(other) != compute_digest(BUNDLE)


# ---------- gate ----------
def test_gate_small_drop_above_absolute_still_fails(policy, metrics):
    g = decide(metrics(score=0.90), metrics(score=0.87), policy)  # 87% vẫn "cao" nhưng tụt 3 điểm
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"] if not c["ok"]] == ["score_drop"]


def test_gate_exact_threshold_passes(policy, metrics):
    g = decide(metrics(score=0.80), metrics(score=0.78, p95_latency_ms=1300.0, cost_per_item_usd=0.0002,
                                            json_valid_rate=0.95, tool_error_rate=0.05), policy)
    assert g["decision"] == "PASS"


def test_gate_reports_all_failed_checks(policy, metrics):
    g = decide(metrics(), metrics(json_valid_rate=0.5, tool_error_rate=0.5, score=0.1,
                                  p95_latency_ms=5000.0, cost_per_item_usd=0.01), policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"]] == list(QUALITY_CHECKS)
    assert not any(c["ok"] for c in g["checks"]) and len(g["reasons"]) == 5


@pytest.mark.parametrize("base_kw,cand_kw", [
    ({}, {"judge_coverage": 0.5}),
    ({"n": 10}, {}),
    ({}, {"score": None}),
    ({"p95_latency_ms": 0.0}, {}),
    ({"cost_per_item_usd": 0.0}, {}),
])
def test_gate_inconclusive_beats_fail(policy, metrics, base_kw, cand_kw):
    # candidate cũng tệ (tool_error cao) nhưng thiếu bằng chứng -> INCONCLUSIVE chứ không FAIL
    g = decide(metrics(**base_kw), metrics(tool_error_rate=0.9, **cand_kw), policy)
    assert g["decision"] == "INCONCLUSIVE" and g["reasons"]
    assert g["policy_version"] == policy["policy_version"]


def test_gate_missing_key_inconclusive(policy, metrics):
    cand = metrics()
    del cand["cost_per_item_usd"]
    assert decide(metrics(), cand, policy)["decision"] == "INCONCLUSIVE"


# ---------- release ----------
def _run(tmp_path, policy, decision, override=None):
    from lab.release import AUDIT_FIELDS, decide_and_record

    reg = FakeRegistry()
    rec = decide_and_record(release_id="rel-x", gate_result={"decision": decision}, candidate=FakeBundle(),
                            baseline_entry=reg.by_label(), registry=reg, audit_path=tmp_path / "a.jsonl",
                            policy=policy, dataset_version="ds-x", evidence={"gate": "g.json"}, actor="t",
                            override=override)
    assert set(AUDIT_FIELDS) <= set(rec)
    return reg, rec


OK_OVERRIDE = {"name": "emergency-promotion-v1", "reason": "sales ép", "ticket": "INC-1"}


def test_inconclusive_pauses(tmp_path, policy):
    reg, rec = _run(tmp_path, policy, "INCONCLUSIVE")
    assert rec["action"] == "paused" and reg.labels["production"] == 1
    assert rec["production_version_after"] == 1 and rec["candidate_version"] == 2
    assert rec["release_id"] == "rel-x" and rec["stage"] == "production" and rec["override"] is None


@pytest.mark.parametrize("decision", ["FAIL", "INCONCLUSIVE"])
def test_valid_override_promotes(tmp_path, policy, decision):
    reg, rec = _run(tmp_path, policy, decision, override=OK_OVERRIDE)
    assert rec["action"] == "override-promoted" and reg.labels["production"] == 2
    assert rec["override"] == OK_OVERRIDE and rec["production_version_after"] == 2


@pytest.mark.parametrize("bad", [
    {"name": "yolo", "reason": "r", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "   ", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "r"},
])
def test_invalid_override_writes_nothing(tmp_path, policy, bad):
    with pytest.raises(ValueError):
        _run(tmp_path, policy, "FAIL", override=bad)
    assert not (tmp_path / "a.jsonl").exists()


# ---------- drift ----------
def test_psi_properties():
    e = {"a": 0.5, "b": 0.5}
    assert psi(e, e) == 0
    assert psi(e, {"a": 0.9, "b": 0.1}) > 0.2
    assert psi({"a": 1.0}, {"b": 1.0}) > 0  # key thiếu -> 0 rồi áp eps
