"""分词回归测试：中文必须切成二元组，否则 BM25 与句子打分全部命中不了。"""

from __future__ import annotations

from kbqa.tokenizer import tokenize


def _is_cjk(token: str) -> bool:
    return all("\u4e00" <= char <= "\u9fff" for char in token)


def test_chinese_is_segmented():
    tokens = tokenize("外卖订单多久内可以退款")
    assert len(tokens) > 1, "中文整句被当成一个词：%r" % (tokens,)
    assert "退款" in tokens
    assert "外卖" in tokens


def test_chinese_tokens_are_at_most_two_chars():
    for token in tokenize("净营业额怎么算，退款算不算进去"):
        if _is_cjk(token):
            assert len(token) <= 2, "切出了 %d 个汉字的词：%s" % (len(token), token)


def test_english_and_digits_stay_whole():
    tokens = tokenize("S05 的 P21 卖了 500")
    assert "s05" in tokens
    assert "p21" in tokens
    assert "500" in tokens


def test_query_and_document_share_tokens():
    query = set(tokenize("外卖订单多久内可以退款"))
    document = set(tokenize("外卖订单在送达后 24 小时内可以申请退款。"))
    assert query & document, "问句与文档没有任何共同词，检索不可能命中"
