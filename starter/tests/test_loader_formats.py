"""知识库加载的回归测试：带 KB 编号的文件都要进索引，与格式无关。"""

from __future__ import annotations

from pathlib import Path

from kbqa.config import load_settings
from kbqa.loader import SUPPORTED_SUFFIXES, load_knowledge_base


def _kb_dir() -> Path:
    return load_settings().kb_dir


def _kb_files() -> list[Path]:
    return [path for path in _kb_dir().rglob("*") if path.is_file() and path.name.startswith("KB-")]


def test_every_kb_file_is_loaded():
    documents, _warnings = load_knowledge_base(_kb_dir())
    assert len(documents) == len(_kb_files()), "有 KB 编号的文件没有全部进入索引"


def test_all_kb_formats_are_supported():
    suffixes = {path.suffix.lower() for path in _kb_files()}
    missing = suffixes - SUPPORTED_SUFFIXES
    assert not missing, "这些格式没有被 loader 接受：%s" % ", ".join(sorted(missing))

    documents, _warnings = load_knowledge_base(_kb_dir())
    loaded = {document.path.suffix.lower() for document in documents}
    for suffix in suffixes:
        assert suffix in loaded, "%s 格式的文件没有被加载" % suffix
    assert all(document.fmt in {"md", "txt", "html"} for document in documents)
