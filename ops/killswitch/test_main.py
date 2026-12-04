"""Offline test of the budget rule (no network). Run: python -m pytest ops/killswitch -q"""

import importlib.util
import pathlib
import sys
import types

sys.modules.setdefault("functions_framework", types.SimpleNamespace(cloud_event=lambda f: f))
spec = importlib.util.spec_from_file_location("ks", pathlib.Path(__file__).with_name("main.py"))
ks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ks)


def test_over_budget_only_at_or_above_the_amount():
    assert not ks.over_budget({"costAmount": 49.9, "budgetAmount": 100})
    assert ks.over_budget({"costAmount": 100, "budgetAmount": 100})
    assert ks.over_budget({"costAmount": 150.2, "budgetAmount": 100})


def test_missing_amounts_never_trigger():
    assert not ks.over_budget({})
    assert not ks.over_budget({"costAmount": 5})


def _event(raw: bytes) -> dict:
    import base64
    return {"message": {"data": base64.b64encode(raw).decode()}}


def test_bad_messages_are_dropped_not_retried(capsys):
    class E:
        data = _event(b"{dryRun: true}")  # what PowerShell 5.1 sends after stripping quotes
    ks.stop_billing(E())
    assert "Ignored" in capsys.readouterr().out
    E.data = _event(b"[1, 2]")
    ks.stop_billing(E())
    assert "Ignored" in capsys.readouterr().out


def test_under_budget_takes_no_action(capsys):
    class E:
        data = _event(b'{"costAmount": 12.5, "budgetAmount": 100, "currencyCode": "INR"}')
    ks.stop_billing(E())
    assert "Under budget" in capsys.readouterr().out
