"""把研究结果拼成 markdown 报告。结论文字根据数字自动生成，每条都带【样本内】/【样本外】标签。"""

import pandas as pd

IS, OOS = "【样本内】", "【样本外】"


def md_table(df: pd.DataFrame, fmt=None, index_name: str = "") -> str:
    """不依赖 tabulate 的简易 markdown 表格。fmt: {列名: 格式字符串} 或统一的格式字符串。"""
    def cell(col, v):
        f = fmt.get(col) if isinstance(fmt, dict) else fmt
        if f and isinstance(v, (int, float)) and not isinstance(v, bool) and pd.notna(v):
            return format(v, f)
        return str(v)
    idx_name = index_name or (df.index.name or "")
    lines = ["| " + " | ".join([idx_name] + [str(c) for c in df.columns]) + " |",
             "|" + "---|" * (len(df.columns) + 1)]
    for i, row in df.iterrows():
        label = " / ".join(map(str, i)) if isinstance(i, tuple) else str(i)
        lines.append("| " + " | ".join([label] + [cell(c, v) for c, v in row.items()]) + " |")
    return "\n".join(lines)


def _overview(o: dict) -> str:
    warn = ""
    if o["source"] == "synthetic":
        warn = ("\n> ⚠️ **本报告基于合成数据**（`cryptodata/synthetic.py`），数据里人为植入了反转、动量、"
                "资金费率三种弱信号。所有数字只用于验证研究流程是否正确，**不代表真实市场规律**。"
                "切换到真实数据见 `docs/PROGRESS.md`。\n")
    elif o["source"] != "binance":
        warn = "\n> **数据来源未确认**。请核对数据目录及构建记录。\n"
    return f"""## 1. 数据概况
{warn}
- 数据源：`{o['source']}`；区间 {o['start']} ~ {o['end']}
- 本地数据仓库标的总数 {o['n_symbols']}（其中 **{o['n_delisted']} 个疑似下架**，最后有效收盘价距仓库末日超过 3 天）
- 股票池：每天按过去 {o['adv_lookback']} 天平均成交额取前 {o['top_n']} 名（至少 {o['min_history']} 个有效收盘价），非空日平均 {o['avg_universe']:.1f} 个标的
"""


def _single_factor_conclusions(s: pd.DataFrame) -> list[str]:
    out = []
    sig_pos = s.index[s["t"] > 2].tolist()
    sig_neg = s.index[s["t"] < -2].tolist()
    weak = s.index[s["t"].abs() <= 2].tolist()
    if sig_pos:
        best = s.loc[sig_pos, "RankIC"].idxmax()
        out.append(f"{IS} 方向与先验一致且 t>2 的因子：{', '.join(sig_pos)}；"
                   f"其中 RankIC 最高的是 {best}（{s.loc[best, 'RankIC']:.3f}）。")
    if sig_neg:
        out.append(f"{IS} t<−2 且方向与先验**相反**的因子：{', '.join(sig_neg)}。")
    if weak:
        out.append(f"{IS} |t|≤2 的因子：{', '.join(weak)}，该样本中的方向证据较弱。")
    if s["top_turnover"].notna().any():
        fast = s["top_turnover"].idxmax()
        out.append(f"{IS} 最高组成分换手率最大的是 {fast}（{s.loc[fast, 'top_turnover']:.1%}）。")
    return out


def _single_factor(ctx) -> str:
    s, d = ctx["summary"], ctx["decay"]
    best = s["RankIC"].idxmax()
    half = d.loc[best][d.loc[best] < d.loc[best].iloc[0] / 2]
    decay_txt = (f"{IS} {best} 的 RankIC 在持有期 {half.index[0]} 天时降到 1 天的一半以下，"
                 "说明它的信息主要在这之前兑现。" if len(half) else
                 f"{IS} {best} 的 RankIC 在 20 天内没有衰减到一半以下。")
    concl = "\n".join(f"- {c}" for c in _single_factor_conclusions(s) + [decay_txt])
    fmt = {"IC": ".4f", "RankIC": ".4f", "ICIR": ".3f", "t": ".2f", "LS_ann": ".1%",
           "LS_sharpe": ".2f", "rank_autocorr": ".3f", "top_turnover": ".1%"}
    return f"""## 2. 单因子评估 {IS}

所有因子已按先验方向调整符号（值越大预期收益越高）。统计区间为全样本，属于样本内结果。
LS_ann / LS_sharpe 为 Q5−Q1 多空组合（不含成本）的年化收益和夏普。

{md_table(s, fmt, "因子")}

### IC 衰减（不同持有期的平均 RankIC）{IS}

{md_table(d, ".4f", "因子 \\ 持有期(天)")}

![IC 时序](fig_ic_timeseries.png)

![分组收益](fig_quantiles.png)

**结论**

{concl}
"""


def _correlation(ctx) -> str:
    c = ctx["corr"]
    pairs = [(a, b, c.loc[a, b]) for i, a in enumerate(c.index) for b in c.columns[i + 1:]
             if abs(c.loc[a, b]) > 0.4]
    txt = "；".join(f"{a} 与 {b}：{v:+.2f}" for a, b, v in pairs) or "没有 |相关| > 0.4 的因子对"
    return f"""## 3. 因子相关性 {IS}

![因子相关性](fig_factor_corr.png)

**结论**

- {IS} 相关性较高的因子对：{txt}。正相关可能重复暴露，负相关可能抵消部分暴露。
"""


def _composite(ctx) -> str:
    t = ctx["wf_table"]
    is_row = [i for i in t.index if "样本内" in i][0]
    oos_row = [i for i in t.index if "样本外" in i][0]
    eq_row = t.index[0]
    fmt = {"RankIC": ".4f", "ICIR": ".3f", "t": ".2f", "ann_return": ".1%", "sharpe": ".2f",
           "max_dd": ".1%", "turnover": ".1%"}
    w = pd.DataFrame({"全样本权重【样本内】": ctx["wf_weights_full"],
                      "walk-forward 最新一期权重": ctx["wf_weights_last"]})
    gap = t.loc[is_row, "sharpe"] - t.loc[oos_row, "sharpe"]
    return f"""## 4. 因子合成：等权 vs IC 加权，样本内 vs 样本外

三种方法都在同一区间（{ctx['oos_start']} 起）评估；多空组合，每日调仓，
扣除 0.05% 手续费 + 0.05% 滑点和资金费。walk-forward 窗口 {ctx['window']} 天、每 {ctx['refit']} 天重估一次。

{md_table(t, fmt, "合成方式")}

权重（平均 RankIC，正负号表示使用方向）：

{md_table(w, ".4f", "因子")}

![合成因子净值](fig_composite_nav.png)

**结论**

- {IS} 用全样本权重时，夏普 {t.loc[is_row, 'sharpe']:.2f}、RankIC {t.loc[is_row, 'RankIC']:.4f}。
- {OOS} 用 walk-forward 权重时，夏普 {t.loc[oos_row, 'sharpe']:.2f}、RankIC {t.loc[oos_row, 'RankIC']:.4f}，
  全样本权重与滚动权重的夏普差值（前者减后者）为 {gap:+.2f}。
- {OOS} 等权合成（不估计任何参数）夏普 {t.loc[eq_row, 'sharpe']:.2f}。
"""


def _costs(ctx) -> str:
    g = ctx["cost_grid"]
    g_show = g.copy()
    g_show.index = [f"{c * 1e4:.0f} bp" for c in g.index]
    g_show.columns = [f"每 {c} 天调仓" for c in g.columns]
    at10 = g.loc[0.001]
    m = ctx["net_metrics"]
    top_cost = g.index.max() * 1e4
    return f"""## 5. 成本敏感性 {OOS}

对象：walk-forward IC 加权合成因子的多空组合（样本外区间）。

{md_table(g_show, ".2f", "单边成本")}

![成本敏感性](fig_cost_sensitivity.png)

**结论**

- {OOS} 默认设置（每日调仓、单边 10bp）：年化 {m['ann_return']:.1%}，夏普 {m['sharpe']:.2f}，
  最大回撤 {m['max_drawdown']:.1%}，日均换手 {m['turnover_daily']:.0%}；
  手续费年化 {m['fee_ann']:.1%}、滑点 {m['slippage_ann']:.1%}、资金费 {m['funding_ann']:+.1%}（负数表示净收入）。
- {OOS} 单边成本 10bp 时，夏普最高的调仓频率是每 {at10.idxmax()} 天（{at10.max():.2f}）。
- {OOS} 单边成本 {top_cost:.0f}bp 时，表中夏普最高的调仓频率是每 {g.iloc[-1].idxmax()} 天（夏普 {g.iloc[-1].max():.2f}）。
"""


def _split_and_selection(ctx) -> str:
    fmt = {"RankIC": ".4f", "ICIR": ".3f", "t": ".2f", "ann_return": ".1%", "sharpe": ".2f",
           "max_dd": ".1%", "turnover": ".1%"}
    s = ctx["sel_summary"]
    candidates = ctx["sel_table"]
    n_noise = int(candidates["is_noise"].sum())
    top = candidates.head(8)[["train_ic", "test_ic", "is_noise"]]
    return f"""## 6. 训练/测试切分与选择偏差

### 6.1 前半段训练、后半段测试（切分日 {ctx['split_date']}）

{md_table(ctx['split'], fmt, "信号 / 区间")}

### 6.2 选择偏差实验：在 {len(candidates) - n_noise} 个参数变体 + {n_noise} 个纯噪音因子中按训练集 IC 挑选

{md_table(s, ".4f", "")}

训练集 IC 最高的 8 个候选：

{md_table(top, {"train_ic": ".4f", "test_ic": ".4f"}, "候选")}

**结论**

- {IS}→{OOS} 只在噪音因子里挑出的 Top-5，训练集 IC {s.iloc[1, 0]:+.4f}，测试集 {s.iloc[1, 1]:+.4f}。
  这组随机对照用于观察按训练集排名挑选候选时的选择偏差。
"""


def build_markdown(ctx: dict) -> str:
    parts = ["# 加密货币横截面因子研究报告\n",
             "标签说明：" + IS + " = 评估数据参与了因子挑选或参数估计，结果偏乐观；"
             + OOS + " = 只使用决策时已知的信息估计权重，滚动估计可以纳入先前已实现的标签。\n",
             _overview(ctx["overview"]), _single_factor(ctx), _correlation(ctx),
             _composite(ctx), _costs(ctx), _split_and_selection(ctx)]
    return "\n".join(parts)
