"""清洗规则的回归测试，对齐 KB-001 §3.6 对重复行的定义。"""

from __future__ import annotations

from kbqa.cleaning import clean_rows


def _row(order_id: str, product_id: str, qty: int, amount: str) -> dict:
    return {
        "order_id": order_id,
        "date": "2026-06-01",
        "store_id": "S01",
        "product_id": product_id,
        "qty": str(qty),
        "amount": amount,
        "payment": "微信",
    }


def test_multi_line_order_is_kept():
    """同一订单号、不同商品是合法多行订单，KB-001 §3.6 要求全部保留。"""
    rows = [_row("A1", "P01", 1, "38.00"), _row("A1", "P02", 2, "50.00")]
    kept, report = clean_rows(rows, {"S01"}, {"P01", "P02"})
    assert len(kept) == 2, "多行订单被当成重复行删掉了"
    assert report.removed["6_duplicate_row"] == 0


def test_identical_rows_are_deduped():
    row = _row("A2", "P01", 1, "38.00")
    kept, report = clean_rows([row, dict(row)], {"S01"}, {"P01"})
    assert len(kept) == 1
    assert report.removed["6_duplicate_row"] == 1
