"""金额为 0 的明细不属于任何一类行，回归测试对齐 KB-001 §4 与契约 §1。

KB-001 §4 只定义了两类行：销售行（amount > 0）与退款行（amount < 0）。
契约 §1 的 valid_sales_rows 又明确写着「销售行 + 退款行」。
所以 amount = 0（无论写成 0.00、¥0.00 还是 0）解析得出来、但它哪一类都不是，
既不能算进有效行数，也不能进订单数与销量。

用例自己造一份最小的 pos.db，不依赖 data/，换数据之后依然成立。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from kbqa.cleaning import build_clean_db, clean_rows
from kbqa.tools import DataTools

SOURCE_SCHEMA = """
CREATE TABLE stores (store_id TEXT PRIMARY KEY, store_name TEXT, category TEXT, district TEXT);
CREATE TABLE products (product_id TEXT PRIMARY KEY, product_name TEXT,
                       product_category TEXT, unit_price REAL);
CREATE TABLE sales (order_id TEXT, date TEXT, store_id TEXT, product_id TEXT,
                    qty TEXT, amount TEXT, payment TEXT);
"""

#: 三种零金额写法都在这一份数据里；O1 是一张「一单两行、其中一行 0 元」的多行订单。
_ROWS = [
    ("O1", "2026-06-01", "S01", "P01", "1", "38.00", "微信"),
    ("O1", "2026-06-01", "S01", "P02", "2", "0.00", "微信"),
    ("O2", "2026-06-01", "S01", "P01", "1", "¥0.00", "支付宝"),
    ("O3", "2026-06-02", "S01", "P02", "3", "0", "现金"),
    ("O4", "2026-06-03", "S01", "P01", "1", "26.00", "微信"),
    ("O4", "2026-06-03", "S01", "P01", "1", "-26.00", "微信"),
]


def _source_db(tmp_path: Path) -> Path:
    path = tmp_path / "pos.db"
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SOURCE_SCHEMA)
        conn.execute("INSERT INTO stores VALUES ('S01', '测试店', 'poke', '南区')")
        conn.executemany(
            "INSERT INTO products VALUES (?,?,?,?)",
            [("P01", "牛肉poke", "主食", 38.0), ("P02", "饮料", "饮品", 12.0)],
        )
        conn.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?)", _ROWS)
        conn.commit()
    finally:
        conn.close()
    return path


def test_zero_amount_is_dropped_in_cleaning():
    """三种写法都要被剔除，且不能落到「重复行」这个篮子里。"""
    rows = [
        {"order_id": "Z1", "date": "2026-06-01", "store_id": "S01", "product_id": "P01",
         "qty": "1", "amount": "0.00", "payment": "微信"},
        {"order_id": "Z2", "date": "2026-06-01", "store_id": "S01", "product_id": "P01",
         "qty": "2", "amount": "¥0.00", "payment": "微信"},
        {"order_id": "Z3", "date": "2026-06-01", "store_id": "S01", "product_id": "P02",
         "qty": "3", "amount": "0", "payment": "现金"},
        {"order_id": "Z4", "date": "2026-06-01", "store_id": "S01", "product_id": "P01",
         "qty": "1", "amount": "38.00", "payment": "微信"},
    ]
    kept, report = clean_rows(rows, {"S01"}, {"P01", "P02"})
    assert len(kept) == 1, "金额为 0 的行被当成有效明细留了下来"
    assert report.removed["2b_zero_amount"] == 3, "零金额行没有被单独记到剔除台账里"
    assert report.removed["6_duplicate_row"] == 0


def test_zero_amount_does_not_count_as_row_order_or_qty(tmp_path):
    report = build_clean_db(_source_db(tmp_path), tmp_path / "clean.db")
    assert report.kept_rows == 3, "有效行数应只含 2 条销售行 + 1 条退款行"

    tools = DataTools(tmp_path / "clean.db")
    assert tools.valid_sales_rows() == 3, "health 的 valid_sales_rows 把零金额行算进去了"

    got = tools.query_metrics("2026-06-01", "2026-06-30")
    assert got["orders"] == 2, "订单数只数销售行里的不同 order_id（O1、O4）"
    assert got["qty"] == 1, "销量应为销售行 2 件减退款 1 件；零金额行不能把数量减成负数"
    assert round(got["net_revenue"] * 100) == 3800
    assert round(got["refund_amount"] * 100) == 2600
