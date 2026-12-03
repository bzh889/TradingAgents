# Daily research input

`scripts/daily_research_input.py` runs a short, non-interactive TradingAgents pass
for a few market tickers and writes one markdown summary per ticker. It feeds the
**daily Taiwan mutual-fund passive-income review** as a *macro / market input*.

> This is not fund-level advice. It says nothing about any specific mutual fund,
> and it is one input among several for a human review.

## What it does

- Uses the `claude-code` executor (Claude subscription CLI). No API keys needed.
- Read-only: it places no orders, takes no trading actions and touches no accounts.
- Shallow run: 1 investment-debate round, 1 risk round, analysts `market` + `news`.
- For each ticker, writes `<out-dir>/YYYY-MM-DD-<TICKER>.md` with the ticker, date,
  executor, rating, final decision text and the path to the full report.
  The full report goes in `<results_dir>/<TICKER>/<DATE>/daily_research_report.md`
  (default `~/.tradingagents/logs/...`).

## Usage

```bash
# Defaults: 0050.TW and SPY, today's date in Asia/Taipei,
# out-dir /home/box/shared/passive-income-tracking/tradingagents/
python scripts/daily_research_input.py

python scripts/daily_research_input.py --tickers 0050.TW SPY QQQ --date 2026-12-03 --out-dir /tmp/ta
```

The exit code is non-zero if any ticker failed or produced no valid decision
(empty/`NONE`/unrecognised rating — its summary then says `Rating: NONE (no decision)`);
the remaining tickers still run.
Each ticker takes several minutes (about 2 min per graph node with `claude-code`).

Tests: `pytest tests/test_daily_research_input.py` (uses a mocked graph).
