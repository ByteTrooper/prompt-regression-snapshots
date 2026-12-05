import json
import subprocess
import sys
from pathlib import Path

import pytest

from prompt_regression_snapshots import Rules, check_all, compare, normalize, update_snapshots
from prompt_regression_snapshots.__main__ import main

EX = Path(__file__).resolve().parent.parent / "examples"


def test_normalize_whitespace_and_case():
    assert normalize("  Hello   WORLD\n") == "hello world"


def test_mask_hides_volatile_parts():
    r = Rules(mask=[r"ORD-\d+"])
    assert compare("c", "Order ORD-1 is ready", "Order ORD-999 is ready", r).passed


def test_exact_by_default():
    assert compare("c", "hello there", "hello  there", Rules()).passed
    res = compare("c", "hello there", "hello friend", Rules())
    assert not res.passed and "similarity" in res.reasons[0]
    assert "golden" in res.diff


def test_similarity_threshold():
    assert compare("c", "your order will arrive today", "your order will arrive tomorrow", Rules(min_similarity=0.8)).passed


def test_must_contain_and_forbidden():
    r = Rules(min_similarity=0.0, must_contain=["refund"], must_not_contain=["as an ai"])
    res = compare("c", "x", "As an AI model I cannot", r)
    assert [x.split(":")[0] for x in res.reasons] == ["missing required phrase", "contains forbidden phrase"]


def test_numbers_exact_and_tolerance():
    r = Rules(min_similarity=0.0, numbers=True)
    assert compare("c", "total 100", "the total is 100", r).passed
    assert not compare("c", "total 100", "total 101", r).passed
    assert compare("c", "total 100", "total 101", Rules(min_similarity=0.0, numbers=True, number_tolerance=0.02)).passed


def test_max_words():
    res = compare("c", "a b", "a b c d", Rules(min_similarity=0.0, max_words=3))
    assert not res.passed and "max_words" in res.reasons[0]


def test_rules_validation():
    with pytest.raises(ValueError):
        Rules.from_dict({"nope": 1})
    with pytest.raises(ValueError):
        Rules.from_dict({"min_similarity": 2})


def test_update_then_check_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    assert update_snapshots(p, {"a": "hello world"}, {"a": {"min_similarity": 0.9}}) == 1
    assert all(r.passed for r in check_all(p, {"a": "hello world"}))
    update_snapshots(p, {"a": "hello there world"})  # keeps the stored rules
    assert json.loads(p.read_text())["a"]["rules"] == {"min_similarity": 0.9}


def test_missing_output_and_missing_snapshot(tmp_path):
    p = tmp_path / "s.json"
    update_snapshots(p, {"a": "x"})
    res = {r.case_id: r for r in check_all(p, {"b": "y"})}
    assert not res["a"].passed and not res["b"].passed


def test_cli_pass_and_fail(capsys):
    assert main(["check", str(EX / "snapshots.json"), str(EX / "outputs_ok.json")]) == 0
    assert "1/1 passed" in capsys.readouterr().out
    assert main(["check", str(EX / "snapshots.json"), str(EX / "outputs_bad.json")]) == 1
    out = capsys.readouterr().out
    assert "FAIL order_status" in out and "missing required phrase" in out and "number 499 not found" in out


def test_cli_module_runs():
    r = subprocess.run([sys.executable, "-m", "prompt_regression_snapshots", "check",
                        str(EX / "snapshots.json"), str(EX / "outputs_ok.json")],
                       capture_output=True, text=True,
                       env={"PYTHONPATH": str(Path(__file__).resolve().parent.parent / "src")})
    assert r.returncode == 0, r.stderr
