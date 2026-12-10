"""问「某个过去时间」的规定时，要返回当时有效的那一版（KB 目录说明 §二.4）。

现场三例：
- 「2026年5月的时候外卖订单的退款期限是多久」→ top-5 里应有退款政策 v1（当时生效的那版）
- 「2026年6月的时候充500送多少」→ top-5 里应有会员储值政策 v1
- 退款政策再出一版、v2 改为已废止后，「今年7月的时候外卖订单多久内可以退款」→ top-5 里应有 v2

`timeparse.parse_time` 早就能算出「那段时间的最后一天」（`as_of`），
但 `/api/retrieve` 直接调检索、没有规划器，as_of 永远是「今天」，
于是已废止的那一版被硬过滤掉，永远取不回来。

用例自己造知识库（带若干干扰文档），不依赖 knowledge_base/。
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from kbqa.index import build_index
from kbqa.retriever import Retriever

TODAY = date(2026, 9, 1)

#: conftest 会把 Retriever.search 换成固定返回（为了让接口测试不依赖真实知识库），
#: 这里在模块导入时先留一份真身，测试用真身跑检索。
_REAL_SEARCH = Retriever.search

#: (文件名, doc_id, status, effective_from, superseded_by, 标题, 正文)
_DOCS = [
    ("KB-101_退款政策_v1.md", "KB-101", "已废止", "2025-10-01", "KB-102",
     "退款政策 v1",
     "## 一、受理条件\n\n1. 顾客在购买后 7 天内凭小票可以申请退款，堂食、自提、外卖订单都适用。\n"
     "2. 没有小票、也无法在小程序里查到对应订单的，不予退款。\n"),
    ("KB-102_退款政策_v2.md", "KB-102", "现行", "2026-06-15", None,
     "退款政策 v2",
     "## 一、受理窗口\n\n1. 堂食订单须当场提出，顾客离店后不再受理。\n"
     "2. 外卖订单在送达后 24 小时内提出，超过 24 小时不再受理。\n"),
    ("KB-110_会员储值政策_v1.md", "KB-110", "已废止", "2026-01-01", "KB-111",
     "会员储值政策 v1",
     "## 二、储值与赠送\n\n1. 单笔充值满 500 元，赠送 50 元。\n2. 单笔 500 元以下的充值不赠送。\n"),
    ("KB-111_会员储值政策_v2.md", "KB-111", "现行", "2026-07-01", None,
     "会员储值政策 v2",
     "## 二、储值与赠送\n\n1. 单笔充值满 500 元，赠送 60 元。\n"
     "2. 单笔充值满 1000 元，赠送 150 元。\n"),
    ("KB-120_门店档案_S01.md", "KB-120", "现行", "2026-01-01", None,
     "门店档案 S01",
     "## 营业信息\n\n营业时间 10:00-22:00，周五延长到 23:00。店内有 32 个座位。\n"),
    ("KB-121_门店档案_S02.md", "KB-121", "现行", "2026-01-01", None,
     "门店档案 S02",
     "## 营业信息\n\n营业时间 11:00-21:30，周末不休息。主打 poke 与沙拉。\n"),
    ("KB-122_常见问题FAQ.md", "KB-122", "现行", "2026-01-01", None,
     "常见问题 FAQ",
     "## 退款与小票\n\n申请退款请带上小票；小票丢失可以在小程序里查订单。发票在前台开具。\n"),
    ("KB-123_S01店长周报.md", "KB-123", "现行", "2026-06-21", None,
     "S01 店长周报 0615-0621",
     "## 本周情况\n\n本周营业额约 4.1 万元，订单量比上周略增，退款 3 笔，都是出餐错误。\n"),
    ("KB-124_排班与考勤制度.md", "KB-124", "现行", "2026-02-01", None,
     "排班与考勤制度",
     "## 排班\n\n门店每周四前提交下周排班表，换班需店长同意。迟到 3 次进入面谈。\n"),
]

#: 退款政策再出一版：KB-102 变已废止，由 KB-103 取代（生效日 2026-08-01）。
_NEW_VERSION = (
    "KB-103_退款政策_v3.md", "KB-103", "现行", "2026-08-01", None,
    "退款政策 v3",
    "## 一、受理窗口\n\n1. 外卖订单在送达后 48 小时内提出，超过 48 小时不再受理。\n",
)


def _write(kb: Path, name: str, status: str, effective: str, superseded, title: str, body: str) -> None:
    lines = [
        "---",
        "doc_id: %s" % name.split("_")[0],
        "title: %s" % title,
        "type: 政策",
        "status: %s" % status,
        "effective_from: %s" % effective,
    ]
    if superseded:
        lines.append("superseded_by: %s" % superseded)
    lines.append("---")
    (kb / name).write_text("\n".join(lines) + "\n\n# %s\n\n%s" % (title, body), encoding="utf-8")


def _kb(tmp_path: Path, new_refund_version: bool = False) -> Path:
    kb = tmp_path / ("kb_new" if new_refund_version else "kb")
    kb.mkdir()
    for name, _id, status, effective, superseded, title, body in _DOCS:
        if new_refund_version and name.startswith("KB-102_"):
            status, superseded = "已废止", "KB-103"
        _write(kb, name, status, effective, superseded, title, body)
    if new_refund_version:
        name, _new_id, status, effective, superseded, title, body = _NEW_VERSION
        _write(kb, name, status, effective, superseded, title, body)
    return kb


def _ids(tmp_path: Path, query: str, new_refund_version: bool = False) -> list[str]:
    index = build_index(_kb(tmp_path, new_refund_version))
    result = _REAL_SEARCH(Retriever(index, TODAY), query, top_k=5)
    return [hit.doc_id for hit in result.hits]


def test_may_query_returns_the_version_in_force_then(tmp_path):
    ids = _ids(tmp_path, "2026年5月的时候外卖订单的退款期限是多久")
    assert "KB-101" in ids, "问 5 月的规定，当时生效的退款政策 v1 没进前 5 条：%s" % ids
    assert "KB-102" not in ids, "问 5 月的规定，6 月才生效的 v2 不该出现在前 5 条：%s" % ids


def test_june_topup_query_returns_the_version_in_force_then(tmp_path):
    ids = _ids(tmp_path, "2026年6月的时候充500送多少")
    assert "KB-110" in ids, "问 6 月的储值政策，当时生效的 v1 没进前 5 条：%s" % ids
    assert "KB-111" not in ids, "问 6 月的储值政策，7 月才生效的 v2 不该出现在前 5 条：%s" % ids


def test_query_without_time_still_returns_current_version(tmp_path):
    ids = _ids(tmp_path, "外卖订单多久内可以退款")
    assert "KB-102" in ids, "没问时间就是问现在，现行版本应在前 5 条：%s" % ids
    assert "KB-101" not in ids, "没问时间时已废止的版本不该出现在前 5 条：%s" % ids


def test_after_new_version_july_query_returns_the_superseded_one(tmp_path):
    """v3 生效后 v2 变已废止，但问 7 月时 v2 才是当时的现行版本。"""
    ids = _ids(tmp_path, "今年7月的时候外卖订单多久内可以退款", new_refund_version=True)
    assert "KB-102" in ids, "问 7 月的规定，当时生效的 v2 没进前 5 条：%s" % ids
    assert "KB-103" not in ids, "问 7 月的规定，8 月才生效的 v3 不该出现在前 5 条：%s" % ids


def test_after_new_version_no_time_query_returns_the_new_one(tmp_path):
    ids = _ids(tmp_path, "外卖订单多久内可以退款", new_refund_version=True)
    assert "KB-103" in ids, "没问时间就是问现在，现行版本应是 v3：%s" % ids
