"""索引构建的回归测试：每一块都要进索引，不能按文档压成一块。"""

from __future__ import annotations

from pathlib import Path

from kbqa.config import load_settings
from kbqa.index import build_index


def _kb_dir() -> Path:
    return load_settings().kb_dir


def test_index_keeps_every_chunk():
    index = build_index(_kb_dir())
    per_doc: dict[str, int] = {}
    for chunk in index.chunks:
        per_doc[chunk.doc_id] = per_doc.get(chunk.doc_id, 0) + 1

    assert len(index.chunks) > len(index.docs_meta), "每篇文档只剩一个片段"
    assert sum(per_doc.values()) == len(index.chunks)
    assert max(per_doc.values()) > 1, "没有一篇文档被切成多块，切块环节被跳过了"


def test_chunk_ids_are_unique():
    index = build_index(_kb_dir())
    ids = [chunk.chunk_id for chunk in index.chunks]
    assert len(ids) == len(set(ids))
