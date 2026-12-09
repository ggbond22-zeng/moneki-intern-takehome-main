"""指标口径的回归测试，对齐 KB-001 §4。

只写口径本身的不变量（净营业额含退款、订单数按单计、销量减退款），
不写某个月的具体金额，换一套数据之后仍然成立。
"""

from __future__ import annotations

from pathlib import Path

from kbqa.cleaning import build_clean_db, open_readonly
from kbqa.config import load_settings
from kbqa.tools import DataTools


def _clean_db(tmp_path: Path) -> Path:
    target = tmp_path / "clean.db"
    build_clean_db(load_settings().source_db, target)
    return target


def test_summary_follows_kb001(tmp_path):
    db = _clean_db(tmp_path)
    tools = DataTools(db)
    period = tools.data_period()
    got = tools.query_metrics(period["start"], period["end"])

    conn = open_readonly(db)
    try:
        net_cents = conn.execute("SELECT COALESCE(SUM(amount_cents), 0) FROM sales_clean").fetchone()[0]
        refund_cents = conn.execute(
            "SELECT COALESCE(-SUM(amount_cents), 0) FROM sales_clean WHERE amount_cents < 0"
        ).fetchone()[0]
        orders = conn.execute(
            "SELECT COUNT(DISTINCT order_id) FROM sales_clean WHERE amount_cents > 0"
        ).fetchone()[0]
        qty = conn.execute(
            "SELECT COALESCE(SUM(CASE WHEN amount_cents > 0 THEN qty ELSE -qty END), 0) FROM sales_clean"
        ).fetchone()[0]
    finally:
        conn.close()

    assert round(got["net_revenue"] * 100) == net_cents, "净营业额没有把退款行算进去"
    assert round(got["refund_amount"] * 100) == refund_cents, "退款金额没有按退款行统计，或符号写反了"
    assert got["orders"] == orders, "有效订单数应按不同 order_id 计，不是明细行数"
    assert got["qty"] == qty, "销量应扣掉退款行的数量"


def test_empty_range_returns_zero_and_null_aov(tmp_path):
    tools = DataTools(_clean_db(tmp_path))
    got = tools.query_metrics("2020-01-01", "2020-01-31")
    assert got["net_revenue"] == 0
    assert got["orders"] == 0
    assert got["aov"] is None
