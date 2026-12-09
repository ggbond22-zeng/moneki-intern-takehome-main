"""索引缓存的回归测试：知识库内容变了，缓存键必须跟着变。"""

from __future__ import annotations

from kbqa.index import content_key


def test_cache_key_follows_file_content(tmp_path):
    kb = tmp_path / "kb"
    kb.mkdir()
    doc = kb / "KB-900_临时通知.md"
    doc.write_text("---\ndoc_id: KB-900\ntitle: 临时通知\n---\n\n退款时效是 24 小时。\n", encoding="utf-8")
    first = content_key(kb)

    doc.write_text("---\ndoc_id: KB-900\ntitle: 临时通知\n---\n\n退款时效是 48 小时。\n", encoding="utf-8")
    assert content_key(kb) != first, "文档内容变了但缓存键没变"
