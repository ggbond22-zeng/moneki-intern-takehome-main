"""doc_id 以文件名开头的编号为准（契约 §0），不能被 YAML 头带偏。

现场：知识库里有一份文件名是 `KB-074_...` 的通知，是从别的通知复制模板改的，
文件头里的 `doc_id:` 忘了改，还写着 `KB-047`。检索命中它时返回的 doc_id 成了 KB-047。
更糟的是 `load_knowledge_base` 按 doc_id 去重，它会被当成 KB-047 的重复文件直接丢掉，
等于这份通知根本没进索引。

用例自己造知识库目录，不依赖 knowledge_base/，换文档之后依然成立。
"""

from __future__ import annotations

from pathlib import Path

from kbqa.index import build_index
from kbqa.loader import load_document, load_knowledge_base
from kbqa.retriever import Hit


def _write(path: Path, body: str, declared_doc_id: str, effective_from: str = "2026-06-01") -> None:
    path.write_text(
        "---\n"
        "doc_id: %s\n"
        "title: %s\n"
        "type: 通知\n"
        "status: 现行\n"
        "effective_from: %s\n"
        "---\n\n%s\n" % (declared_doc_id, path.stem, effective_from, body),
        encoding="utf-8",
    )


def _kb(tmp_path: Path) -> Path:
    kb = tmp_path / "kb"
    (kb / "notices").mkdir(parents=True)
    _write(
        kb / "notices" / "KB-047_会员积分调整通知.md",
        "# 会员积分调整通知\n\n积分兑换饮料的门槛由 500 分调整为 600 分，自 2026-06-01 起执行。",
        "KB-047",
    )
    # 复制模板时只改了正文，文件头里的 doc_id 忘了改。
    _write(
        kb / "notices" / "KB-074_门店空调检修通知.md",
        "# 门店空调检修通知\n\nS03 门店空调检修，检修期间营业时间调整为 11:00-20:00，外卖照常。",
        "KB-047",
        effective_from="2026-07-10",
    )
    return kb


def test_doc_id_comes_from_filename_not_front_matter(tmp_path):
    kb = _kb(tmp_path)
    document = load_document(kb / "notices" / "KB-074_门店空调检修通知.md")
    assert document is not None
    assert document.doc_id == "KB-074", "doc_id 取了 YAML 头里的值，没有用文件名开头的编号"


def test_mismatched_file_is_not_deduped_away(tmp_path):
    documents, warnings = load_knowledge_base(_kb(tmp_path))
    ids = {document.doc_id for document in documents}
    assert ids == {"KB-047", "KB-074"}, "文件头编号撞车的文件被当成重复文档丢掉了"
    assert not any("重复" in warning for warning in warnings), "去重把两份不同的文档判成了同一份"
    assert any("文件名" in warning for warning in warnings), "文件头与文件名不一致这件事没有留下告警"


def test_file_without_number_is_not_a_document(tmp_path):
    """契约 §0：doc_id 指文件名开头的编号。没编号的文件不是文档，头里写什么都不算。"""
    kb = tmp_path / "kb"
    kb.mkdir()
    (kb / "README.md").write_text(
        "---\ndoc_id: KB-999\ntitle: 目录说明\n---\n\n本文件只是目录说明，不是知识库文档。\n",
        encoding="utf-8",
    )
    assert load_document(kb / "README.md") is None


def test_retrieval_returns_filename_id(tmp_path):
    """响应里的 doc_id 来自 chunk.doc_id，所以这一段就是「检索会返回什么编号」。

    这里不直接调 `Retriever.search`：`conftest.py` 为了跑得快，把整个检索换成了
    固定返回，直接调会测到那个替身上去。
    """
    index = build_index(_kb(tmp_path))
    assert "KB-074" in index.docs_meta, "KB-074 没进索引"
    assert index.docs_meta["KB-074"]["filename"].startswith("KB-074")

    chunks = index.chunks_of("KB-074")
    assert chunks, "KB-074 一个片段都没有"
    assert all(chunk.chunk_id.startswith("KB-074#") for chunk in chunks)

    hit = Hit(
        doc_id=chunks[0].doc_id,
        chunk_id=chunks[0].chunk_id,
        score=1.0,
        text=chunks[0].text,
        source_text=chunks[0].source_text,
        meta=index.docs_meta["KB-074"],
    )
    assert hit.as_result()["doc_id"] == "KB-074", "检索结果里的 doc_id 不是文件名编号"
