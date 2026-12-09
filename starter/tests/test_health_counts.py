"""健康检查的回归测试：kb_docs 数的是实际进索引的文档，不是目录里的文件数。"""

from __future__ import annotations

from kbqa.config import load_settings


def test_health_counts_indexed_documents(client):
    body = client.get("/api/health").json()
    expected = len(
        [path for path in load_settings().kb_dir.rglob("*") if path.is_file() and path.name.startswith("KB-")]
    )
    assert body["kb_docs"] == expected, "kb_docs 把没有编号的目录说明文件也数进去了"
