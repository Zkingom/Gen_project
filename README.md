# Cross-sectional factor research for perpetual futures

A Python pipeline for testing whether a daily signal ranks contracts by their next return. Eight price, liquidity and funding factors share a point-in-time universe, a cost-aware long/short backtest and a walk-forward evaluation.

**What changes when you select a factor after seeing the data?** In the [synthetic study](reports/sample_synthetic/report.md), the five best training signals among 40 random controls averaged **+0.0060 RankIC in training and −0.0042 on the held-out dates**. RankIC measures the cross-sectional rank correlation between a signal and forward returns. This is a selection-bias check on simulated data with deliberately injected signals. It provides no estimate of trading performance on Binance.

[Research design (中文)](docs/DECISIONS.md) · [Sample notes and corrections (中文)](docs/PROGRESS.md) · [Backtest tests](tests/test_backtest.py)

## Reproduce the study

Run from the repository root with Python 3.12 on Linux or macOS. After dependency installation, the default test suite and synthetic study run offline.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest -q
python -m cryptodata.build --source synthetic --root data/synthetic
python -m reports.generate --root data/synthetic --out reports/output
```

Open `reports/output/report.md` for the tables and five figures. The [generator](cryptodata/synthetic.py) uses seed 7 for 150 contracts from 2020-01-01 through 2025-06-30. The archived sample flags 43 as delisted using a gap of more than three days at the end of the dataset.

**Sample correction.** Section 6.2 of the archived report labels 26 parameter variants. The [candidate generator](research/overfit.py) constructs 20 (8 reversal, 5 momentum, 4 funding and 3 volatility) plus the 40 random controls. New reports count the candidates directly.

## How the evaluation works

| Stage | Design decision | Check |
| --- | --- | --- |
| [Market data](cryptodata/align.py) | Store each contract in Parquet. Assign funding settlements to the holding interval from just after UTC midnight through the following midnight, inclusive. | [Midnight boundaries, missing prices and delistings](tests/test_data.py) |
| [Universe](cryptodata/universe.py) | Require a valid close and 60 valid observations. Retain up to 50 contracts by 30-day mean quote volume, including historically eligible contracts that later delist. | [Perturb future data and recompute](tests/test_data.py) |
| [Signals](factors/) | Rank each signal against [forward returns](research/labels.py) across contracts. Evaluate horizons of 1, 2, 3, 5, 10 and 20 days. | [Truncate or corrupt future observations](tests/test_factors.py) and [test against a perfect predictor](tests/test_evaluation.py) |
| [Combination](research/combine.py) | Compare equal weights, a deliberately in-sample full-history fit and rolling RankIC weights. Shift IC by the label horizon before fitting. Use a 365-day window and refit every 30 days. | [Check weight timing and future-data invariance](tests/test_combine.py) |
| [Accounting](research/backtest.py) | Target 50% long the top quintile and 50% short the bottom. Accrue P&L and funding on prior positions, then rebalance and charge 5 bp fees plus 5 bp slippage per side by default. | [Reconcile cash flows on a two-contract example](tests/test_backtest.py) |

### Execution assumptions

The baseline trades at the same close used to compute signals. Set `BacktestConfig.execution_lag` to delay fills in a custom backtest. Funding uses opening notional. Slippage is proportional to turnover, with no depth or market-impact model. The [cost grid](reports/generate.py) compares six one-way cost levels at daily, three-day and weekly rebalancing intervals.

*Synthetic cost sensitivity. Daily rebalancing gives the highest Sharpe at 10 bp and falls behind both lower frequencies at 50 bp in this simulation.*

![Synthetic study showing Sharpe sensitivity to trading costs and rebalance frequency](reports/sample_synthetic/fig_cost_sensitivity.png)

## Check the public data adapter

The optional integration tests list and download **January 2024 BTCUSDT** archives from Binance, verify SHA-256 checksums, then parse and clean **31 daily bars and 93 funding settlements**. They require network access and no API credentials.

```bash
BINANCE_ARCHIVE_TEST=1 python -m pytest -q tests/test_archive.py
```

This checks one contract-month. The published multi-contract study uses synthetic data throughout. Use a fresh data root for each source and symbol set. The [builder](cryptodata/build.py) leaves existing files in place, and the panel loader reads all symbols by default.

## Development history

The author supplied the initial requirements and constraints. Claude implemented substantial portions of the original code, tests and documentation in an automated workflow. The [development record](docs/history/CLAUDE.md) preserves the scope and attribution.
