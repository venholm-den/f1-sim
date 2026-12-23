"""Exercise the Workbench entrypoint and changes during a save."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from portable_app.web_backend import PortableWebApi
from src.app_services import fantasy_decisions as decisions


@pytest.mark.parametrize("change", ["expiry", "market", "team", "deadline", "unchanged"])
def test_workbench_rechecks_decision_before_write(tmp_path, monkeypatch, change):
    now = datetime(2026, 12, 5, 13, 30, tzinfo=timezone.utc)
    clock = now
    event = dict(season=2026, round=23, event="Abu Dhabi Grand Prix",
                 lock=(now + timedelta(minutes=10)).isoformat(), open=True)
    quote = now - decisions.MARKET_REFRESH_INTERVAL + timedelta(seconds=1)
    index = {"captures": {"official_2026_23": {"captured_at": quote.isoformat()}}}
    plan = dict(team_slot="T1", current=["AAA"], bank=2)
    api = SimpleNamespace(_jobs=SimpleNamespace(root=tmp_path), _fantasy_workspace=lambda: tmp_path,
                          _fantasy_plan_settings=PortableWebApi._fantasy_plan_settings)
    monkeypatch.setattr(decisions, "utc_now", lambda: clock)
    monkeypatch.setattr(decisions, "_weekend", lambda *_: event)
    def history(_):
        if saving and change == "team" and clock > now:
            decisions._save(tmp_path, dict(weekend=event, record_type="starting_team",
                                           team_slot="T1", plan=plan), clock)
        return [], index, []

    monkeypatch.setattr(decisions, "history", history)
    monkeypatch.setattr(decisions, "_archived_review", lambda _: {})
    monkeypatch.setattr(decisions, "_score", lambda *_: None)
    saving = False

    def evaluate(local, workspace, rows, settings, timestamp):
        nonlocal clock, index
        if saving:
            if change == "expiry":
                clock = now + timedelta(seconds=1)
            elif change == "market":
                index = {"captures": {"official_2026_23": {"captured_at": now.isoformat()}}}
            elif change == "team":
                clock = now + timedelta(milliseconds=100)
            elif change == "deadline":
                clock = now + timedelta(minutes=10)
        return dict(weekend=event, quote_time=quote.isoformat(), quote_valid=True,
                    projections={"FP3": {}}, lineups={"Keep": {}}, plan=settings)

    monkeypatch.setattr(decisions, "_decision", evaluate)
    preview = PortableWebApi.fantasy_decision(api, plan)
    assert preview["quote_expires_at"] == (now + timedelta(seconds=1)).isoformat()
    assert preview["readiness"]["can_save"]
    saving = True
    if change in ("team", "market", "deadline"):
        with pytest.raises(ValueError, match=change + " changed"):
            PortableWebApi.fantasy_decision(api, plan, preview["save_token"])
    else:
        result = PortableWebApi.fantasy_decision(api, plan, preview["save_token"])
        if change == "expiry":
            assert result["save_status"] == "stale_prices"
            assert not result["readiness"]["can_save"]
        else:
            assert result["save_status"] == "saved"
    files = list((tmp_path / "outputs/fantasy_decisions").glob("comparison-*.json"))
    assert len(files) == int(change == "unchanged")
