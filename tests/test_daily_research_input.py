"""Unit tests for scripts/daily_research_input.py using a mocked graph."""

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tradingagents.default_config import DEFAULT_CONFIG

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "daily_research_input.py"
_spec = importlib.util.spec_from_file_location("daily_research_input", _SCRIPT)
dri = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dri)

pytestmark = pytest.mark.unit


def _fake_state(ticker):
    return {
        "company_of_interest": ticker,
        "market_report": "Market looks steady.",
        "news_report": "No major macro news.",
        "investment_debate_state": {"bull_history": "bull", "bear_history": "bear", "judge_decision": "hold-ish"},
        "trader_investment_plan": "Plan: hold.",
        "risk_debate_state": {"aggressive_history": "agg"},
        "final_trade_decision": f"**Rating: Hold** for {ticker}",
    }


@pytest.fixture
def factory(tmp_path, monkeypatch):
    monkeypatch.setitem(DEFAULT_CONFIG, "results_dir", str(tmp_path / "results"))
    calls = []

    def _factory(config, results_root):
        graph = MagicMock()
        graph.propagate.side_effect = lambda t, d: (_fake_state(t), "Hold")
        calls.append((config, results_root, graph))
        return graph

    _factory.calls = calls
    return _factory


def test_defaults(monkeypatch):
    monkeypatch.setattr(dri, "today_taipei", lambda: "2026-12-03")
    args = dri.parse_args([])
    assert args.tickers == ["0050.TW", "SPY"]
    assert args.date == "2026-12-03"
    assert args.out_dir == Path("/home/box/shared/passive-income-tracking/tradingagents/")


def test_rejects_bad_date():
    with pytest.raises(SystemExit):
        dri.parse_args(["--date", "03-12-2026"])


def test_writes_summary_per_ticker(tmp_path, factory):
    out_dir = tmp_path / "out"
    rc = dri.main(["--tickers", "0050.TW", "SPY", "--date", "2026-12-03", "--out-dir", str(out_dir)],
                  graph_factory=factory)
    assert rc == 0
    assert sorted(p.name for p in out_dir.iterdir()) == ["2026-12-03-0050.TW.md", "2026-12-03-SPY.md"]

    text = (out_dir / "2026-12-03-0050.TW.md").read_text(encoding="utf-8")
    assert "**Ticker:** 0050.TW" in text
    assert "**Date:** 2026-12-03" in text
    assert "**Executor:** claude-code" in text
    assert "**Rating:** Hold" in text
    assert "**Rating: Hold** for 0050.TW" in text
    assert "Not fund-level advice" in text

    report_line = next(l for l in text.splitlines() if l.startswith("- **Full report:**"))
    report_path = Path(report_line.split("** ", 1)[1])
    assert report_path.exists()
    assert "Market looks steady." in report_path.read_text(encoding="utf-8")

    # Shallow, subscription-only config.
    for config, results_root, graph in factory.calls:
        assert config["max_debate_rounds"] == 1
        assert config["max_risk_discuss_rounds"] == 1
        assert config["llm_provider"] is None
        assert results_root.is_relative_to(tmp_path / "results")
    assert [c[2].propagate.call_args.args for c in factory.calls] == [
        ("0050.TW", "2026-12-03"), ("SPY", "2026-12-03")
    ]


def test_failure_continues_and_returns_nonzero(tmp_path, factory):
    out_dir = tmp_path / "out"
    rc = dri.main(["--tickers", "../evil", "SPY", "--date", "2026-12-03", "--out-dir", str(out_dir)],
                  graph_factory=factory)
    assert rc == 1
    assert [p.name for p in out_dir.iterdir()] == ["2026-12-03-SPY.md"]


def test_default_factory_uses_claude_code(tmp_path, monkeypatch):
    import tradingagents.graph.trading_graph as tg

    fake_cls = MagicMock()
    monkeypatch.setattr(tg, "TradingAgentsGraph", fake_cls)
    dri.default_graph_factory(dri.build_config(), tmp_path / "r")
    kwargs = fake_cls.call_args.kwargs
    assert kwargs["executor"] == "claude-code"
    assert kwargs["selected_analysts"] == ["market", "news"]
    assert Path(kwargs["mcp_config"]).exists()


def _factory_with(tmp_path, monkeypatch, decision, rating):
    monkeypatch.setitem(DEFAULT_CONFIG, "results_dir", str(tmp_path / "results"))

    def _factory(config, results_root):
        graph = MagicMock()

        def _propagate(t, d):
            state = _fake_state(t)
            if t == "SPY":
                state["final_trade_decision"] = decision
                return state, rating
            return state, "Hold"

        graph.propagate.side_effect = _propagate
        return graph

    return _factory


@pytest.mark.parametrize(
    "decision,rating",
    [
        ("", "Hold"),                                 # empty decision; graph defaulted to Hold
        (None, "Hold"),
        ("   \n", None),
        ("The committee could not agree.", "Hold"),   # no rating word -> graph's default Hold
        ("**Rating: Hold**", "NONE"),                 # graph rating itself invalid
        ("**Rating: Hold**", ""),
        ("**Rating: Hold**", "Strong Buy"),
    ],
)
def test_no_valid_decision_reports_none_and_fails(tmp_path, monkeypatch, decision, rating):
    out_dir = tmp_path / "out"
    factory = _factory_with(tmp_path, monkeypatch, decision, rating)
    rc = dri.main(["--tickers", "0050.TW", "SPY", "--date", "2026-12-03", "--out-dir", str(out_dir)],
                  graph_factory=factory)
    assert rc == 1
    # Summary is still written for both tickers; the bad one says NONE.
    spy = (out_dir / "2026-12-03-SPY.md").read_text(encoding="utf-8")
    assert "- **Rating:** NONE (no decision)" in spy
    for r in ("Buy", "Overweight", "Hold", "Underweight", "Sell"):
        assert f"**Rating:** {r}" not in spy
    ok = (out_dir / "2026-12-03-0050.TW.md").read_text(encoding="utf-8")
    assert "**Rating:** Hold" in ok


@pytest.mark.parametrize("rating", ["Buy", "Overweight", "Hold", "Underweight", "Sell"])
def test_valid_ratings_pass_through(rating):
    assert dri.resolve_rating(rating, f"**Rating: {rating}**") == rating
