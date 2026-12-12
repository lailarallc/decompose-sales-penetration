"""Client-mode tests for Decompose (checklist §6).

Skipped unless the shared ``lailara_engagement`` lib is installed. The fixture is
tuned to reproduce the engine golden (period A 100hh×2.0×$10 = $2,000; period B
120hh×2.2×$10.5 = $2,772; delta $772, buying-households dominant).
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

pytest.importorskip("lailara_engagement")

import client_mode  # noqa: E402


def _transactions():
    rows = []
    # Period A: 100 households × 2 trips × $10.
    for h in range(100):
        for k in range(2):
            rows.append((f"H{h:03d}", "2025-Q1", f"A-{h}-{k}", 10.0, 1))
    # Period B: 264 trips over 120 households (24 with 3 trips, 96 with 2) × $10.50.
    for h in range(120):
        n = 3 if h < 24 else 2
        for k in range(n):
            rows.append((f"H{h:03d}", "2025-Q2", f"B-{h}-{k}", 10.5, 1))
    return pd.DataFrame(rows, columns=["household_id", "period", "trip_id", "spend", "units"])


def _write(d: Path, tx=None):
    tx = tx if tx is not None else _transactions()
    p = d / "transactions.csv"
    tx.to_csv(p, index=False)
    return p


def _cfg(d: Path, period_a="2025-Q1", period_b="2025-Q2"):
    import yaml
    p = d / "engagement.demo.yml"
    p.write_text(yaml.safe_dump({
        "client": {"name": "Cinderhaven Provisions (demo)"}, "engagement": {"id": "T-1"},
        "as_of_date": "2025-12-27", "demo": True,
        "basis": {"period_a": period_a, "period_b": period_b}}), encoding="utf-8")
    return p


def _args(transactions=None, period_a=None, period_b=None):
    return SimpleNamespace(transactions=transactions, period_a=period_a, period_b=period_b)


def test_clean_run_reproduces_the_golden_decomposition(tmp_path):
    tp = _write(tmp_path)
    cfg = _cfg(tmp_path)
    res = client_mode.run(str(cfg), str(tmp_path / "out"), _args(str(tp)))
    assert res["status"] == "ok"
    assert res["delta"] == 772.00
    assert res["reconciles"] is True
    assert res["headline_lever"] == "buying_households"
    assert Path(res["report"]).is_file() and Path(res["metrics_csv"]).is_file()


def test_deliverable_shows_verdict_and_reconciliation(tmp_path):
    tp = _write(tmp_path)
    cfg = _cfg(tmp_path)
    res = client_mode.run(str(cfg), str(tmp_path / "out"), _args(str(tp)))
    html = Path(res["report"]).read_text(encoding="utf-8")
    assert "more households buying the brand" in html
    assert "exact Shapley attribution" in html
    assert "household panel (not store POS)" in html   # provenance grain note
    assert "DRAFT" in html


def test_period_labels_track_config_not_hardcoded(tmp_path):
    """The rendered period labels ('A → B', 'Sales A .. → B ..') must be
    basis.period_a / period_b from the data, not a hardcoded default. The suite
    asserted the delta and verdict but never the period text — hardcoded periods
    matching the demo would pass, the gap that let trade-spend quote 26 weeks as
    'trailing 52 weeks'.

    Both halves: relabel the panel to distinctive periods and assert they render,
    AND assert the demo default labels are absent."""
    tx = _transactions()
    tx["period"] = tx["period"].replace({"2025-Q1": "2024-H1", "2025-Q2": "2024-H2"})
    tp = _write(tmp_path, tx=tx)
    cfg = _cfg(tmp_path, period_a="2024-H1", period_b="2024-H2")
    res = client_mode.run(str(cfg), str(tmp_path / "out"), _args(str(tp)))
    assert res["status"] == "ok"
    html = Path(res["report"]).read_text(encoding="utf-8")
    assert "2024-H1 → 2024-H2" in html
    assert "2025-Q1" not in html and "2025-Q2" not in html    # demo defaults must not survive


def test_missing_spend_column_blocks(tmp_path):
    tp = _write(tmp_path)
    pd.read_csv(tp).drop(columns=["spend"]).to_csv(tp, index=False)
    cfg = _cfg(tmp_path)
    res = client_mode.run(str(cfg), str(tmp_path / "out"), _args(str(tp)))
    assert res["status"] == "blocked"
    assert "spend" in Path(res["readiness_report"]).read_text(encoding="utf-8")


def test_partly_blank_trip_id_counts_each_untagged_row_as_a_trip():
    """A blank trip_id must not group rows: H1 has tagged trip T1 plus two untagged
    rows, H2 one untagged row -> 4 trips over 2 buyers, not 3 (the collapse bug)."""
    tx = pd.DataFrame({"household_id": ["H1", "H1", "H1", "H2"], "period": ["Q1"] * 4,
                       "trip_id": ["T1", "", "", ""], "spend": [5.0, 5.0, 5.0, 4.0]})
    m = client_mode.period_metrics(tx).loc["Q1"]
    assert m["frequency"] == 2.0
    assert m["spend_per_trip"] == 19.0 / 4


def test_all_null_trip_id_falls_back_to_one_trip_per_row():
    """An all-null trip_id column (e.g. NaN from pandas) means 'absent': each row is
    a trip. Previously str(NaN)=='nan' read as a real id and collapsed to 1/hh."""
    tx = pd.DataFrame({"household_id": ["H1", "H1", "H2"], "period": ["Q1"] * 3,
                       "trip_id": [None, float("nan"), None], "spend": [3.0, 3.0, 6.0]})
    m = client_mode.period_metrics(tx).loc["Q1"]
    assert m["frequency"] == 1.5
    assert m["spend_per_trip"] == 4.0


def test_tagged_line_items_still_group_into_one_trip():
    """Two line items sharing (household, trip_id) remain one trip."""
    tx = pd.DataFrame({"household_id": ["H1", "H1"], "period": ["Q1"] * 2,
                       "trip_id": ["T1", "T1"], "spend": [2.0, 3.0]})
    m = client_mode.period_metrics(tx).loc["Q1"]
    assert m["frequency"] == 1.0
    assert m["spend_per_trip"] == 5.0


def test_partly_blank_trip_id_is_disclosed_in_report(tmp_path):
    tx = _transactions()
    tx.loc[tx.index[:10], "trip_id"] = ""
    tp = _write(tmp_path, tx=tx)
    cfg = _cfg(tmp_path)
    res = client_mode.run(str(cfg), str(tmp_path / "out"), _args(str(tp)))
    assert res["status"] == "ok" and res["reconciles"] is True
    html = Path(res["report"]).read_text(encoding="utf-8")
    assert f"10 of {len(tx):,} rows in 2025-Q1 and 2025-Q2 have no trip_id" in html


def test_fully_tagged_trip_id_adds_no_untagged_disclosure(tmp_path):
    tp = _write(tmp_path)
    res = client_mode.run(str(_cfg(tmp_path)), str(tmp_path / "out"), _args(str(tp)))
    html = Path(res["report"]).read_text(encoding="utf-8")
    assert "have no trip_id" not in html


def test_all_blank_trip_id_is_disclosed_and_reconciles(tmp_path):
    tx = _transactions()
    tx["trip_id"] = ""
    tp = _write(tmp_path, tx=tx)
    res = client_mode.run(str(_cfg(tmp_path)), str(tmp_path / "out"), _args(str(tp)))
    assert res["status"] == "ok" and res["reconciles"] is True
    html = Path(res["report"]).read_text(encoding="utf-8")
    assert f"{len(tx):,} of {len(tx):,} rows in 2025-Q1 and 2025-Q2 have no trip_id" in html


def test_absent_trip_id_column_adds_no_untagged_disclosure(tmp_path):
    tp = _write(tmp_path, tx=_transactions().drop(columns=["trip_id"]))
    res = client_mode.run(str(_cfg(tmp_path)), str(tmp_path / "out"), _args(str(tp)))
    assert res["status"] == "ok" and res["reconciles"] is True
    html = Path(res["report"]).read_text(encoding="utf-8")
    assert "have no trip_id" not in html


def test_same_trip_id_in_two_households_counts_as_two_trips():
    """The trip key is (household_id, trip_id), not trip_id alone."""
    tx = pd.DataFrame({"household_id": ["H1", "H2"], "period": ["Q1"] * 2,
                       "trip_id": ["T1", "T1"], "spend": [2.0, 4.0]})
    m = client_mode.period_metrics(tx).loc["Q1"]
    assert m["frequency"] == 1.0
    assert m["spend_per_trip"] == 3.0


def test_unknown_period_errors(tmp_path):
    tp = _write(tmp_path)
    cfg = _cfg(tmp_path, period_b="2099-Q9")
    with pytest.raises(SystemExit):
        client_mode.run(str(cfg), str(tmp_path / "out"), _args(str(tp)))
