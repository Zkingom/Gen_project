"""Phase 6：报告一键生成的冒烟测试（小数据集上跑通，检查产物与样本内/外标注）。"""

import pandas as pd

from reports.generate import run
from reports.markdown import _single_factor_conclusions
from research.pipeline import ResearchConfig
from tests.conftest import SMALL_CFG


def test_report_generates(store_root, tmp_path):
    cfg = ResearchConfig(root=str(store_root), start=SMALL_CFG.start, end=SMALL_CFG.end, top_n=20,
                         adv_lookback=25, min_history=30)
    path = run(cfg, tmp_path, window=180, refit=20)
    text = path.read_text(encoding="utf-8")
    assert "过去 25 天平均成交额取前 20 名（至少 30 个有效收盘价）" in text
    assert "walk-forward 窗口 180 天、每 20 天重估一次" in text
    assert "20 个参数变体 + 40 个纯噪音因子" in text
    assert "数据来源未确认" in text  # build_store 夹具未写入来源标签
    assert "本报告基于合成数据" not in text
    for fig in ["fig_ic_timeseries.png", "fig_quantiles.png", "fig_factor_corr.png",
                "fig_composite_nav.png", "fig_cost_sensitivity.png"]:
        assert (tmp_path / fig).stat().st_size > 10_000
        assert fig in text
    # 每一条结论都要带样本内/样本外标签
    bullets = [l for l in text.splitlines() if l.startswith("- ") and "：" in l and "数据源" not in l
               and "标的总数" not in l and "股票池" not in l]
    assert bullets and all("【样本内】" in b or "【样本外】" in b for b in bullets)


def test_turnover_is_measured_from_top_group_membership():
    # 排名自相关最小的因子未必是最高组换手最大的因子。
    summary = pd.DataFrame(
        {"t": [0.1, 0.2], "rank_autocorr": [0.1, 0.8], "top_turnover": [0.2, 0.4]},
        index=["low_autocorr", "high_turnover"],
    )
    conclusions = _single_factor_conclusions(summary)
    assert any("high_turnover（40.0%）" in line for line in conclusions)
