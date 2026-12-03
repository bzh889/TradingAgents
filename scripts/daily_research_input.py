"""Daily research input: run a shallow TradingAgents pass per ticker and write
a short markdown summary for the daily Taiwan mutual-fund passive-income review.

Read-only and non-interactive:
  * executor is always ``claude-code`` (subscription CLI; no API keys needed),
  * no ordering / trading / brokerage / account actions are performed,
  * shallow depth: 1 debate round, 1 risk round, minimal analysts.

The output is a macro / market input, NOT fund-level investment advice.
See docs/daily-research-input.md.

Usage:
    python scripts/daily_research_input.py
    python scripts/daily_research_input.py --tickers 0050.TW SPY --date 2026-12-03
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Optional
from zoneinfo import ZoneInfo

EXECUTOR = "claude-code"
DEFAULT_TICKERS = ["0050.TW", "SPY"]
DEFAULT_ANALYSTS = ["market", "news"]
DEFAULT_OUT_DIR = Path("/home/box/shared/passive-income-tracking/tradingagents/")
TZ = ZoneInfo("Asia/Taipei")
NO_DECISION = "NONE"


def today_taipei() -> str:
    return dt.datetime.now(TZ).strftime("%Y-%m-%d")


def _valid_date(value: str) -> str:
    try:
        dt.datetime.strptime(value, "%Y-%m-%d")
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"invalid date {value!r}, expected YYYY-MM-DD") from e
    return value


def parse_args(argv: Optional[Iterable[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--tickers", nargs="+", default=DEFAULT_TICKERS,
                   help="Tickers to analyse (default: %(default)s)")
    p.add_argument("--date", type=_valid_date, default=None,
                   help="Analysis date YYYY-MM-DD (default: today, Asia/Taipei)")
    p.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR,
                   help="Directory for YYYY-MM-DD-<TICKER>.md summaries (default: %(default)s)")
    args = p.parse_args(list(argv) if argv is not None else None)
    args.date = args.date or today_taipei()
    return args


def build_config() -> dict:
    from tradingagents.default_config import DEFAULT_CONFIG

    config = copy.deepcopy(DEFAULT_CONFIG)
    config["max_debate_rounds"] = 1
    config["max_risk_discuss_rounds"] = 1
    # Subscription CLI is the model; no langchain provider is constructed.
    config["llm_provider"] = None
    config["checkpoint_enabled"] = False
    return config


def write_full_report(final_state: dict, path: Path) -> Path:
    """Write the graph's report sections into a single markdown file."""
    debate = final_state.get("investment_debate_state") or {}
    risk = final_state.get("risk_debate_state") or {}
    sections = [
        ("Market Analyst", final_state.get("market_report")),
        ("Social Analyst", final_state.get("sentiment_report")),
        ("News Analyst", final_state.get("news_report")),
        ("Fundamentals Analyst", final_state.get("fundamentals_report")),
        ("Bull Researcher", debate.get("bull_history")),
        ("Bear Researcher", debate.get("bear_history")),
        ("Research Manager", debate.get("judge_decision")),
        ("Trader", final_state.get("trader_investment_plan")),
        ("Aggressive Analyst", risk.get("aggressive_history")),
        ("Conservative Analyst", risk.get("conservative_history")),
        ("Neutral Analyst", risk.get("neutral_history")),
        ("Portfolio Manager", final_state.get("final_trade_decision")),
    ]
    body = "\n\n".join(f"## {name}\n\n{text}" for name, text in sections if text)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body + "\n", encoding="utf-8")
    return path


def resolve_rating(rating: Any, decision: str) -> Optional[str]:
    """Return a valid 5-tier rating, or None when the graph made no real decision.

    ``parse_rating`` silently defaults to "Hold" when the decision text carries
    no rating, so the graph's own rating is only trusted when the decision text
    itself contains one.
    """
    from tradingagents.agents.utils.rating import RATINGS_5_TIER, parse_rating

    if not decision.strip() or parse_rating(decision, default="") == "":
        return None
    candidate = str(rating or "").strip().strip("*").capitalize()
    return candidate if candidate in RATINGS_5_TIER else None


def render_summary(ticker: str, date: str, rating: str, decision: str, report_path: Path) -> str:
    return (
        f"# TradingAgents daily research input — {ticker} — {date}\n\n"
        f"- **Ticker:** {ticker}\n"
        f"- **Date:** {date}\n"
        f"- **Executor:** {EXECUTOR}\n"
        f"- **Rating:** {rating}\n"
        f"- **Full report:** {report_path}\n\n"
        "> Macro/market input for the daily Taiwan mutual-fund passive-income review.\n"
        "> Not fund-level advice. No orders or account actions were taken.\n\n"
        f"## Final decision\n\n{decision.strip() or '(empty)'}\n"
    )


def default_graph_factory(config: dict, results_root: Path) -> Any:
    from tradingagents.executors.mcp_config import write_mcp_config
    from tradingagents.graph.trading_graph import TradingAgentsGraph

    results_root.mkdir(parents=True, exist_ok=True)
    mcp_config_path = str(write_mcp_config(target_dir=results_root))
    return TradingAgentsGraph(
        selected_analysts=DEFAULT_ANALYSTS,
        debug=False,
        config=config,
        executor=EXECUTOR,
        mcp_config=mcp_config_path,
    )


def run_ticker(
    ticker: str,
    date: str,
    out_dir: Path,
    graph_factory: Callable[[dict, Path], Any] = default_graph_factory,
) -> tuple[Path, Optional[str]]:
    """Run one ticker and write its summary.

    Returns ``(summary_path, rating)``; ``rating`` is None when the graph
    produced no valid decision (the summary then says ``Rating: NONE``).
    """
    from tradingagents.dataflows.utils import safe_ticker_component

    safe = safe_ticker_component(ticker)
    config = build_config()
    results_root = Path(config["results_dir"]) / safe / date
    graph = graph_factory(config, results_root)
    final_state, rating = graph.propagate(ticker, date)

    decision = str(final_state.get("final_trade_decision") or "")
    resolved = resolve_rating(rating, decision)
    report_path = write_full_report(final_state, results_root / "daily_research_report.md")
    summary = render_summary(
        ticker, date, resolved or f"{NO_DECISION} (no decision)", decision, report_path
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{date}-{safe}.md"
    out_path.write_text(summary, encoding="utf-8")
    return out_path, resolved


def main(
    argv: Optional[Iterable[str]] = None,
    graph_factory: Callable[[dict, Path], Any] = default_graph_factory,
) -> int:
    args = parse_args(argv)
    failures = 0
    for ticker in args.tickers:
        try:
            out, rating = run_ticker(ticker, args.date, args.out_dir, graph_factory)
            if rating is None:
                failures += 1
                print(f"[fail] {ticker} {args.date}: no valid decision (Rating: {NO_DECISION}) -> {out}",
                      file=sys.stderr)
            else:
                print(f"[ok] {ticker} {args.date} {rating} -> {out}")
        except Exception as e:  # keep going for the remaining tickers
            failures += 1
            print(f"[fail] {ticker} {args.date}: {type(e).__name__}: {e}", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
