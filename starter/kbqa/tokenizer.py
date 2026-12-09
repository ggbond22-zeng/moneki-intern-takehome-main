"""分词：中文按二元组切，英文与数字按词切。

索引侧（BM25）与句子侧（docfacts / units）共用这一套切法，
两边切法一旦不一致，检索和引用就永远对不上。
"""

from __future__ import annotations

import re
import unicodedata

#: 分词规则变了，索引缓存必须失效。
TOKENIZER_VERSION = "tokenizer-3"

#: 中文里几乎不携带信息的字。只用在“查询覆盖率”上，索引照常保留全部词。
STOP_CHARS = frozenset("的了吗呢是在有和与及或就都也还把被给对从向于个些这那哪什么怎样如何多少几请帮我你他它可以能要想会一下少吧啊呀们么样过得着为所")
STOP_WORDS = frozenset("the a an of to in is are and or for on at it this that how what".split())

#: 连续汉字与英文/数字词分开处理：中文没有空格，必须自己切。
_CJK_RUN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+")
_ASCII_WORD = re.compile(r"[a-z0-9]+(?:[._\-/][a-z0-9]+)*")


def normalise(text: str) -> str:
    """全角转半角、统一大小写，比较与分词都走这一层。"""
    return unicodedata.normalize("NFKC", text or "").lower()


def tokenize(text: str) -> list[str]:
    """返回 BM25 用的词序列。

    中文整句当成一个词的话，问句与文档永远没有公共词，BM25 一个都命中不了。
    二元组不需要词典，召回够用，索引规模也只是字符数的量级。
    英文与数字保持整词，`S05`、`P21`、`500` 这类编号才不会被切碎。
    """
    normalised = normalise(text)
    tokens: list[str] = []
    for match in _CJK_RUN.finditer(normalised):
        run = match.group(0)
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    tokens.extend(match.group(0) for match in _ASCII_WORD.finditer(normalised))
    return tokens


def content_tokens(text: str) -> list[str]:
    """去掉虚词之后的查询词，用来算“这个问题被文档覆盖了多少”。"""
    kept = []
    for token in tokenize(text):
        if token in STOP_WORDS:
            continue
        if all(char in STOP_CHARS for char in token):
            continue
        kept.append(token)
    return kept
