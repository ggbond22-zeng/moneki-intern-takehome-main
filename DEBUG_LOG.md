# DEBUG_LOG

第一轮排查记录。基线 7.00 / 22.00（31.8%），修复后 22.00 / 22.00（100%）。
下文「第 N 次提交」按仓库从第一个提交算起的顺序编号，与 GitHub 上的提交顺序一致。
第二轮（进阶题，换第三份数据与改动过的知识库）的记录在文末的「第二轮」章节，接着往下编号。

评测命令（Windows，本机没有 `make`）：

```bash
starter/.venv/Scripts/python.exe eval/run_eval.py \
  --base-url http://127.0.0.1:8000 --questions eval/public_questions.jsonl
```

## 环境与基线

- 第 1 次提交：初始化环境。CPython 3.12.16（uv 建的 venv），
  fastapi 0.166.0 / uvicorn 0.56.0 / httpx 0.29.0 / pytest 9.2.0。
  `requirements.txt` 没有锁版本，交付环境是 fastapi 0.165.2，四个接口行为一致。
- 第 2 次提交：未改动代码跑第一次评测，7.00 / 22.00（31.8%）。
  `/api/health`：`kb_docs=36`、`kb_chunks=25`、`valid_sales_rows=17839`，
  与契约期望的 `35`、`412 量级`、`18168` 都不一致。
- README 里的 `make setup / rebuild / run / test` 在这台机器上不可用：没有 `make`，
  且 `Makefile:4` 的 `PY ?= .venv/bin/python` 是 POSIX 布局。改用等价命令：
  `.venv/Scripts/python.exe -m kbqa.rebuild`、`-m uvicorn kbqa.server:app --host 127.0.0.1 --port 8000`、
  `-m pytest tests -q`。
- **重建前必须先停服务**：Windows 上服务持有 `var/clean.db` 的只读连接，
  `build_clean_db` 里的 `target.unlink()` 会失败（`Device or resource busy`）。
  验证时如果不想停服务，可以给验证实例单独指定 `VAR_DIR`。

## 假设与拍板（需求模糊的地方）

1. 口径只认 KB-001 v3。KB-002 已废止，只在「以前怎么算」这类问题里作为历史版本出现。
2. 退款行按**退款行自己的日期**归属，不回溯到原单日期（KB-001 §4 最后一条）。
3. `amount` 为空的行直接剔除、**不回填**（v3 §3.2），不退回 v2 的 `qty × unit_price`。
4. `products.unit_price` 是建档价，只做参考；金额以 `amount` 实收为准（§5.3）。
5. 不重写技术栈，在 starter 上改；`/api/chat`、planner、llm 那一半不在评测范围，本轮不动。
6. 系统的「今天」固定 2026-09-01，不加任何「取当前时间」的兜底。
7. 索引缓存不进仓库（`.cache/` 加入 `.gitignore`），否则换知识库后重建会失效。
8. **尚未生效的文档只降权、不硬排除**。`retriever.py` 的 `_eligible` 只对「处在取代链上」的文档做生效时间硬过滤
   （`doc_id in self._in_chain`），其余文档即使 `effective_from` 晚于 2026-09-01 也只乘 `FUTURE_PENALTY = 0.6`。
   理由：契约 §0 只规定「今天固定为 2026-09-01」，没有要求检索层做时间过滤；而「什么时候恢复供应」这类问题的答案
   确实写在尚未生效的文档里，硬排除会把它一起挡掉。
   代价：这与「已废止文档硬排除」不对称——问「现在」的规定时，未生效文档仍可能进 top-k。
   当前知识库里没有这种文档，本轮不触发；换一套知识库后若出现，需要重新拍板。
9. **`store_id` / `product_id` 传空串时按「不过滤」处理**，等价于不传（`tools.py` 的 `if store_id:`）。
   理由：契约只说这两个参数可选，没有定义空串语义；当成「没传」比当成「查不到」更符合常见 HTTP 客户端的行为
   （很多前端会把未选中的下拉框序列化成空串）。
   代价：`store_id=""` 返回的是全部门店的数，而不是 0。这两种语义都讲得通，选了前者并写在这里。

## 问题 1：中文问句和文档没有任何公共词

| 项 | 内容 |
|---|---|
| 现象 | 15 道检索题里 10 道全红（R01/R02/R03/R04/R05/R08/R10/R11/R13/R15），返回的 5 条文档看着像随机排序；`kb_chunks=25`。 |
| 假设 | ①知识库根本没进索引 ②`chunk_document` 写坏了 ③中文没有分词。先排①：`kb_docs=36`、`kb_chunks=25`，索引存在；再排②：直接调 `chunk_document` 能切出 10 块，切块函数没问题 → 只剩③。 |
| 验证 | `tokenize("外卖订单多久内可以退款")` 返回 `['外卖订单多久内可以退款']`，整句一个 token。与任意文档的 token 集合交集为空，`idf()` 对未登录词返回 0，而 `score_terms` 里 `if idf <= 0: continue` 直接跳过，于是所有片段分数为 0、top_k 全靠 `padded` 补位 —— 这解释了「每次排序都不一样」。 |
| 根因 | `kbqa/tokenizer.py:20-22`（修复前）：`return normalise(text).split()`。`docfacts.vocab_coverage` 的注释写着「单个汉字在二元组索引里本来就不会出现」，下游早就假设是二元组。 |
| 修复 | 第 3 次提交。中文按二元组切（长度 1 的汉字单独成词），英文与数字保持整词；`TOKENIZER_VERSION` 升到 `tokenizer-3`。7/22 → 13/22（59.1%）。 |
| 回归测试 | `tests/test_tokenizer.py::test_chinese_is_segmented`、`::test_query_and_document_share_tokens`。改动前红：`AssertionError: 中文整句被当成一个词：['外卖订单多久内可以退款']`。 |

## 问题 2：每篇文档只剩最后一块

| 项 | 内容 |
|---|---|
| 现象 | 修完分词后 `kb_chunks` 从 25 变成 32，恰好等于 md 文档数，一篇正好一块。 |
| 假设 | ①切块参数不合适 ②构建时被去重 ③缓存没刷新。 |
| 验证 | 打开 `.cache/index.json`：`docs=32、chunks=32`，且 KB-001 的 `chunk_id` 是 `KB-001#10` —— 编号是 10，说明 chunker 切了 10 块，只留下最后一块。问题在构建阶段，不在 chunker。 |
| 根因 | `kbqa/index.py:161`（修复前）：`{chunk.doc_id: chunk for chunk in chunk_documents(documents)}`，字典按 doc_id 覆盖。 |
| 修复 | 第 4 次提交，改成 `chunk_documents(documents)` 直接展开；`INDEX_VERSION` 升到 `bm25-4`。13/22 → 14/22（63.6%）。 |
| 回归测试 | `tests/test_index_chunks.py::test_index_keeps_every_chunk`（改动前红：`assert 32 > 32`）、`::test_chunk_ids_are_unique`。 |

## 问题 3：txt / html 从来没进过索引

| 项 | 内容 |
|---|---|
| 现象 | R03(`KB-062`)、R04(`KB-022`)、R05(`KB-061`) 的 gold 文档在 top-5 里一次都没出现过；交接文档却写着「md、txt、html 三种格式都支持」。 |
| 假设 | ①编码解不开（KB-062 是旧 OA 导出的 GBK）②没有 YAML 头导致 doc_id 认不出来 ③后缀白名单没过。 |
| 验证 | `load_knowledge_base` 只返回 32 篇，而目录里 `KB-*` 文件有 35 个，差的正好是 2 个 `.txt` + 1 个 `.html`。`decode_bytes` 有 gb18030 回退、doc_id 从文件名正则取，排除 ① ②。 |
| 根因 | `kbqa/loader.py:13`（修复前）：`SUPPORTED_SUFFIXES = {".md", ".markdown"}`。 |
| 修复 | 第 5 次提交，加 `.txt/.html/.htm`；`fmt` 映射本来就有 txt/html 分支，解析逻辑没动。**单独提交不改变分数**，原因见问题 4。 |
| 回归测试 | `tests/test_loader_formats.py::test_every_kb_file_is_loaded`、`::test_all_kb_formats_are_supported`。改动前红：`这些格式没有被 loader 接受：.html, .txt`。 |

## 问题 4：修完 loader，分数一动不动

| 项 | 内容 |
|---|---|
| 现象 | 修完第 3 条、重启进程后重跑，分数仍是 63.6%，`kb_chunks` 仍是 171 —— 正是 README 说的「修掉一处之后分数可能纹丝不动」。 |
| 假设 | ①进程没重启、还是旧代码 ②代码没生效 ③命中了旧索引缓存。 |
| 验证 | 确认 PID 已换、`git log` 已有该提交；打印 `/api/health` 的 `index_key`，与改 loader 之前**完全一致**。读 `content_key` 的实现：只把 `INDEX_VERSION|CHUNKER_VERSION|TOKENIZER_VERSION` 三个字符串拼起来哈希，从不读知识库内容，所以换知识库、改解析规则都不会让键变化。 |
| 根因 | `kbqa/index.py:23-27`（修复前）`content_key()` 不看内容；叠加 `.cache/index.json` 被提交进仓库、`.gitignore` 没忽略 `.cache/`。 |
| 修复 | 第 6 次提交：键里加入每个文件的相对路径与内容 sha256；同时把 `.cache/index.json` 移出版本控制、`starter/.gitignore` 加 `.cache/`。14/22 → 17/22（77.3%），`kb_chunks` 171 → 186，R03/R04/R05 转绿，检索 15/15 全绿。 |
| 回归测试 | `tests/test_index_cache.py::test_cache_key_follows_file_content`：同样的目录只改一个字节，两次 `content_key` 必须不同。改动前红（两次结果相同）。 |

## 问题 5：多行订单被当成重复行删掉

| 项 | 内容 |
|---|---|
| 现象 | `valid_sales_rows=17839`，契约期望 18168；M01 的 `orders` 少 7 单、`qty` 少 72；清洗台账里 `6_duplicate_row=429`。 |
| 假设 | ①`DD-MM-YYYY` 日在前解析反了 ②去重键错了 ③脏外键把真订单删了。 |
| 验证 | `1_unparseable_date` 只有 8 条，且 `25-07-2026` 能正确解析成 7 月 25 日，排除①；把去重键换成 KB-001 §3.6 的七个字段重算，重复数从 429 降到 100，少掉的 329 行正好等于 `18168-17839`，锁定②。 |
| 根因 | `kbqa/cleaning.py:143-146`（修复前）：`if order_id in seen` / `seen.add(order_id)`。一张订单点两个商品共用 order_id，第二行就被判成重复行。 |
| 修复 | 第 7 次提交，改成七字段元组去重。重建后 `6_duplicate_row` 429 → 100、`kept_rows` 17839 → 18168、`kept_refund_rows` 37 → 82。17/22 → 19/22（86.4%，M03/M06 顺带转绿）。 |
| 回归测试 | `tests/test_cleaning_rules.py::test_multi_line_order_is_kept`（改动前红：`多行订单被当成重复行删掉了`）、`::test_identical_rows_are_deduped`（一直绿，防止改过头）。 |

## 问题 6：指标口径与 KB-001 §4 不一致

| 项 | 内容 |
|---|---|
| 现象 | M01：`net_revenue` 156082 vs 157717、`refund_amount` 0 vs 711、`orders` 4279 vs 4286、`qty` 6500 vs 6572；M02 同类偏差。 |
| 假设 | ①退款要不要计入净营业额 ②订单数按明细行还是按单 ③销量要不要减退款行。 |
| 验证 | 逐条比对 `query_metrics` 的 SQL 与 KB-001 §4，三处独立错误同时存在：`WHERE ... AND is_refund = 0` 把退款行排除了、`refund_amount` 那一列写死成 `0`、`orders` 用了 `COUNT(*)`。`daily_metrics` 反而对全量求和，两个接口自相矛盾，反证 summary 这边错了。 |
| 根因 | `kbqa/tools.py:87-114`（修复前）`query_metrics`；`daily_metrics` 的订单数条件用 `is_refund=0`，而 §4 的「销售行」定义是 `amount > 0`。 |
| 修复 | 第 8 次提交：净营业额对全部行求和、退款金额按退款行汇总取绝对值、有效订单数 `COUNT(DISTINCT order_id) WHERE amount_cents > 0`、销量按销售行减退款行；daily 的订单数条件同步改成 `amount_cents > 0`。19/22 → 21/22（95.5%，指标 6/6）。 |
| 回归测试 | `tests/test_metrics_kb001.py::test_summary_follows_kb001`（改动前红）、`::test_empty_range_returns_zero_and_null_aov`。前者的退款断言还挡住过一个符号错误：SQL 已经取绝对值、输出端又写了一次 `yuan(-refund_cents)`，退款金额变负数，被这条断言打红。 |

## 问题 7：health 的 kb_docs 数的是文件数

| 项 | 内容 |
|---|---|
| 现象 | N01：`kb_docs=36`，期望 35。 |
| 假设 | ①多索引了一份文档 ②把目录说明文件也数进去了。 |
| 验证 | `knowledge_base/` 下共 36 个文件，其中 `README.md` 没有 KB 编号、`load_knowledge_base` 明确跳过；契约 §1 也写明「不数没有编号的目录说明文件」。 |
| 根因 | `kbqa/service.py:70`（修复前）：`sum(1 for path in kb_dir.rglob("*") if path.is_file())`，数文件个数，和索引内容无关。 |
| 修复 | 第 9 次提交，改成 `len(self.index.docs_meta)`。最终 `/api/health`：`kb_docs=35`、`kb_chunks=186`、`valid_sales_rows=18168`。21/22 → 22/22（100%）。 |
| 回归测试 | `tests/test_health_counts.py::test_health_counts_indexed_documents`（改动前红：`assert 36 == 35`）。 |

## 修复轨迹

| 步骤 | 第几次提交 | 分数 | kb_chunks |
|---|---|---|---|
| 基线 | 第 2 次 | 7.00 / 22.00（31.8%） | 25 |
| 分词 | 第 3 次 | 13.00（59.1%） | 32 |
| 索引保留每一块 | 第 4 次 | 14.00（63.6%） | 171 |
| loader 支持 txt/html | 第 5 次 | 14.00（63.6%，被缓存挡住） | 171 |
| 缓存键含内容 | 第 6 次 | 17.00（77.3%） | 186 |
| 清洗去重 | 第 7 次 | 19.00（86.4%） | 186 |
| 指标口径 | 第 8 次 | 21.00（95.5%） | 186 |
| health | 第 9 次 | 22.00 / 22.00（100%） | 186 |

最终分类：指标 6/6、检索 15/15、健康检查 1/1；`pytest tests -q` 31 passed。

## 已知限制

第一轮交付时仍然存在、但**不影响公开评测得分**的问题，如实记录如下。

### `top_k` 大于可用片段数时会少给（契约 §4 偏差）

| 项 | 内容 |
|---|---|
| 现象 | 索引共 186 个片段，但 `POST /api/retrieve {"top_k": 186}` 只返回 167 条；`168 ≤ top_k ≤ 186` 全部卡在 167。`top_k ≤ 167` 时条数、字段、排序都正确。 |
| 根因 | 两处口径不一致：① `retriever.py` 的补齐逻辑只从元数据过滤后的 `allowed` 池里取，而 `allowed` 已经排除了 3 篇已废止文档（KB-002 / KB-010 / KB-012，共 19 个片段）；② `service.py` 的 `wanted = max(1, min(int(top_k or 5), len(self.index.chunks) or 1))` 用的是**索引总片段数**做封顶，凑不满时也没有再放宽。 |
| 与契约的关系 | 契约 §4 写的是「恰好 `top_k` 条；只有当索引里的片段总数不足 `top_k` 时才允许更少」。索引总数是 186，所以 `top_k` 落在 168~186 之间时属于**违反契约**。 |
| 影响面 | 公开题全部用 `top_k=5`，本轮不触发。`eval/run_eval.py` 的 `results_count` 检查一旦用到更大的 `top_k` 就会判红。 |
| 计划 | 第二轮前修：把补齐的候选池从 `allowed` 扩到「`allowed` 用尽后，再从被过滤掉的片段里按分数补」，或把封顶口径统一成 `len(allowed)` 并明确按「总数不足」处理。前者更贴合契约字面。 |

其余在自查中发现、同样不影响本轮得分的问题（别名扩写在查询侧与文档侧不对称、`amount = 0` 的行销量算反、换 `data/` 后清洗表不自愈、后继文档缺 `effective_from` 时废止文档不排除等）不在本轮范围内，计划在第二轮处理。

## AI 用法

**用了什么**：AI 编程助手（读代码、提假设、写用例与补丁）+ Git。分工是：AI 负责把七个根因定位到文件和行、生成补丁与回归用例；我用评测分数、`/api/health` 的三个计数和 SQL 逐条核实，确认每条结论站得住。

**AI 给过错误诊断，以及我是怎么发现的**：

1. AI 第一版建议「先把 `.cache/index.json` 删掉再重建」。这会把「重建无效」的证据一起销毁，真正的问题是缓存键不看内容 —— 删文件只是绕过症状，换一套知识库还会复发。发现方式：问了一句「这样之后换数据能不能自动重建」，答案是「不能」。
2. AI 建议先修指标再修检索（理由是「数字对不上是运营最痛的点」）。但检索占 15 分、指标占 6 分，且检索每改一次都能立刻从 top-5 上看出来；按分数权重应先修检索。顺序反了会晚两步才看到 15 分的涨幅。
3. AI 写的第一版去重用例把 `qty` 传成 `int`，而 `parse_qty` 期待字符串，用例自己抛 `AttributeError` 而不是断言失败，差点被当成代码 bug。发现方式：看异常类型 —— `AttributeError` 说明用例写错，`AssertionError` 才是真红。
4. AI 一度认为「`is_refund` 这列可以删掉，改成看 `amount` 正负」。方向对，但 `payment_mix`、`top_products` 还在用它，直接删列会让两个不在评测范围的接口算错。最后只改 `query_metrics` 和 `daily_metrics`，保留列。

**我自己判断、没有交给 AI 的部分**：口径以 KB-001 v3 为准而不是 v2；退款行按自身日期归属；`amount` 为空不回填；建档价不能反推金额；以及「先写一条会红的用例，再动代码」的顺序 —— 这是上文「改动前确实是红的」这些证据的来源。

**一个具体的教训**：修完 loader 分数纹丝不动时，最省事的做法是再改一遍代码试试。真正有效的动作是打印 `index_key` 并去读 `content_key` 的实现 —— 两个自己写出来的数字一模一样，就是缓存命中的铁证。三次「再试试」不如一次「看它为什么没变」。

---

# 第二轮：进阶题

第三份数据与知识库没有发下来，只有文字描述。所以这一轮的每一步都是「先把描述翻译成一条会红的断言，再造数据复现，再改」。
基础题 34/34 说明第一轮的修复换材料后依然成立；进阶 8 题里过了 1 题，下面三条是没过的三类情形。

## 问题 8：金额为 0 的明细被当成有效行

| 项 | 内容 |
|---|---|
| 现象 | 数据里有几笔 `amount` 写成 `0.00`、`¥0.00`、`0` 的明细，被算进了 `/api/health` 的 `valid_sales_rows`，也被算进了汇总指标的销量与订单数。 |
| 假设 | ①`parse_amount` 认不出 `¥0.00`，把它当成空金额或坏金额 ②解析是对的，但「0 元行算哪一类」这件事在清洗层没有定义 ③汇总 SQL 把所有非正数一律当退款处理。 |
| 验证（怎么构造用例复现） | 先排①：`parse_amount("¥0.00")` 返回 `(0, "ok")`，`parse_amount("0")` 也是 `(0, "ok")` —— 三种写法都能正常解析，说明问题不在解析，②③同时成立。<br>再构造数据：第三份数据没给，就在 `starter/tests/test_zero_amount.py` 的 `_source_db()` 里现建一张最小 `pos.db`（`stores` / `products` / `sales` 三张表，只放 S01、P01、P02），塞 6 行明细，每行都对应报告里的一句话：<br>① `O1 P01 1 38.00` 正常销售；② `O1 P02 2 0.00` 同一单第二个商品、金额 0（验证多行订单不会被连坐删掉）；③ `O2 P01 1 ¥0.00` 整单只有 0 元；④ `O3 P02 3 0` 整单只有 0 元、写成整数；⑤ `O4 P01 1 26.00` 销售；⑥ `O4 P01 1 -26.00` 它的退款。<br>跑 `build_clean_db` 看台账与指标：修复前 `kept_rows=6`、`valid_sales_rows=6`、`qty=-5`（零金额行走 `ELSE -qty` 那一支，被当成退款减掉了），而按 KB-001 §4 应该是 3 行、`qty=1`。 |
| 根因 | ①`cleaning.py` 的 `clean_rows` 只拦 `status != "ok"`，金额 0 解析成功就留了下来；②`tools.py` 的销量表达式 `CASE WHEN amount_cents > 0 THEN qty ELSE -qty END` 把 0 元行当退款行处理；③`payment_mix`、`top_products` 按 `is_refund` 分桶，0 元行带着 `is_refund=0` 以「销售」身份被算进订单数（这两个接口不在评测范围，但口径同样错）。KB-001 §4 只定义了两类行——销售行 `amount > 0`、退款行 `amount < 0`；契约 §1 的 `valid_sales_rows` 又写明只数这两类，所以 0 元行本来就是「哪一类都不是」的行，不该留在清洗表里。 |
| 修复 | 第 13 次提交：清洗阶段新增剔除原因 `2b_zero_amount`，`cents == 0` 直接剔除（写在金额判断之后、`qty` 判断之前，与 KB-001 §3 的剔除顺序一致）；销量改成三支 `CASE`（`>0` 加、`<0` 减、`=0` 记 0）；`valid_sales_rows` 加 `amount_cents <> 0` 兜底，旧 `clean.db` 残留也带不歪。 |
| 影响面 | 第一份数据里没有 0 元行（`SELECT COUNT(*) FROM sales WHERE amount IN ('0','0.00','¥0.00')` 为 0），所以公开题仍 22.00 / 22.00，`valid_sales_rows` 仍是 18168。这条修复只对「有 0 元行」的数据生效。 |
| 回归测试 | `tests/test_zero_amount.py::test_zero_amount_is_dropped_in_cleaning`（改动前红：`assert 4 == 1`）、`::test_zero_amount_does_not_count_as_row_order_or_qty`（改动前红：`assert 6 == 3`）。用例自己造库，不依赖 `data/`，换数据后依然成立。 |

## 问题 9：文件名 KB-074、文件头写着 doc_id: KB-047

| 项 | 内容 |
|---|---|
| 现象 | 知识库里有一份通知，文件名以 `KB-074` 开头，文件头里却写着 `doc_id: KB-047`。检索命中它时，接口返回的 `doc_id` 是 `KB-047`。 |
| 假设 | ①`load_document` 优先信 YAML 头 ②文件名正则没匹配上，走了「用头里的编号补」那条路 ③`docs_meta` / `chunk_id` 另存了一份 id。先排②：`_DOC_ID.match("KB-074_门店空调检修通知.md")` 能匹配（问题出在它排在头后面）；③只是①的传递结果——`chunk_id` 与 `docs_meta` 都是拿 `document.doc_id` 拼的，源头错，下游全错。 |
| 验证（怎么构造用例复现） | 造一个临时知识库目录：<br>① `notices/KB-047_会员积分调整通知.md`，头里 `doc_id: KB-047`，生效 2026-06-01；<br>② `notices/KB-074_门店空调检修通知.md`，头里也写 `doc_id: KB-047`（模拟「复制上一份通知改正文、忘改文件头」），生效 2026-07-10；<br>③ 根目录 `README.md`，带一段 `doc_id: KB-999 / title: 目录说明` 的头。<br>修复前实测：`load_document(KB-074 那份).doc_id == "KB-047"`；`load_knowledge_base` 只返回 1 篇（`{'KB-047'}`），第二篇被当成「doc_id 重复」**直接跳过**——这比返回错编号更严重：这份通知根本没进索引，检索永远命中不了；`load_document(README.md)` 还返回了一个 `doc_id='KB-999'` 的 Document，与契约 §0、目录说明「本文件不编号、不列入文档清单」冲突。 |
| 根因 | `kbqa/loader.py:239-242`（修复前）：`doc_id = str(meta.get("doc_id") or (match.group(1) if match else "")).strip()`。两处方向都反了——YAML 头优先于文件名；文件名没有编号时，反而用头里的编号「补」出一个 doc_id。契约 §0 写的是「`doc_id` 指知识库**文件名开头**的编号」，目录说明第二节第 1 条又写明「编号由运营部统一分配，分配之后不改动、不复用」：编号是归档时定的，可信；文件头是人手写的，复制模板时最容易忘改。 |
| 修复 | 第 14 次提交：`doc_id` 只认文件名开头的编号（`_DOC_ID` 加 `re.I`、结果统一 `upper()`）；文件名里没有编号直接返回 `None`，不管头里写什么；头里的编号与文件名不一致时保留文件名、只追加一条告警（`kb_warnings` 里能看到）；`INDEX_VERSION` 升到 `bm25-5`，因为解析语义变了，旧缓存必须失效。 |
| 影响面 | 现有知识库里 35 份文档的文件头与文件名全部一致，所以重建后仍是 `kb_docs=35`、`kb_chunks=186`，公开题 22.00 / 22.00 不变，`kb_warnings` 里也没有新增告警。这条修复只对「头与文件名打架」的文件生效。 |
| 回归测试 | `tests/test_doc_id_from_filename.py` 四条：`::test_doc_id_comes_from_filename_not_front_matter`（改前红：`assert 'KB-047' == 'KB-074'`）、`::test_mismatched_file_is_not_deduped_away`（改前红：`assert {'KB-047'} == {'KB-047', 'KB-074'}`）、`::test_file_without_number_is_not_a_document`（改前红：README 被当成 KB-999）、`::test_retrieval_returns_filename_id`。 |
| 踩到的坑 | 后两条用例单独跑全绿、放进 `pytest tests` 全量跑却红了一条：`conftest.py` 为了跑得快，把 `Retriever.search` 整个类方法换成了固定返回，我的用例直接调它就会测到替身上。改成不调检索、直接断言 `chunk_id` 与 `Hit.as_result()` 的 `doc_id`（响应里的 doc_id 本来就来自 `chunk.doc_id`）。教训：**「单跑绿」不等于「全量绿」，测试替身会污染同一进程里的其他用例。** |

## 问题 10：问过去某个时间的规定，返回的不是当时有效的那一版

| 项 | 内容 |
|---|---|
| 现象 | 三个例子：①「2026年5月的时候外卖订单的退款期限是多久」前 5 条里应有 KB-012；②「2026年6月的时候充500送多少」应有 KB-010；③若退款政策再出一版、KB-013 改为已废止，「今年7月的时候外卖订单多久内可以退款」应有 KB-013。三句命中率都是 0：当时生效的那一版一条都没进前 5。 |
| 假设 | ①`parse_time` 认不出「X 年 X 月的时候」这种写法 ②时间算出来了，但检索这一层没用它 ③`_eligible` 的版本链过滤把已废止文档硬排除了（这个方向是对的，问题在于判断「按哪天算废止」）。 |
| 验证（怎么构造用例复现） | 先排①：`parse_time` 对三句分别给出 `as_of = 2026-05-31 / 2026-06-30 / 2026-07-31`，`labels` 都是「X 月」——时间解析没问题，问题在后两环。再顺着调用链看：`/api/retrieve` → `Service.retrieve` → `Retriever.search(query, top_k=wanted)`，**没有传 `as_of`**；`search` 里第一行是 `as_of = as_of or self.today`，所以永远按 2026-09-01 判生效；`_eligible` 里 `ends = 2026-06-15 <= 2026-09-01`，KB-012 被当成「自 2026-06-15 起已被 KB-013 取代」直接排除。对照 `/api/chat` 那条链：`Planner` 早在 `plan.as_of = spec.as_of` 里就把这个值算好了，answerer 也把它传给了检索——**只有纯检索接口漏了这一环**。<br>再构造数据：`starter/tests/test_historical_retrieval.py` 现造一个 9 篇文档的知识库，里面放两对版本链（退款 v1 2025-10-01→v2 2026-06-15；储值 v1 2026-01-01→v2 2026-07-01）加 5 篇干扰文档（门店档案、FAQ、周报、排班制度），另有一组 fixture 额外加退款 v3（2026-08-01 生效、v2 改已废止），复现「再出一版」那个场景。<br>修复前实测：5 月那句返回 `['KB-102', 'KB-102', 'KB-122', 'KB-123', 'KB-111']`，6 月那句返回 `['KB-111', 'KB-102', 'KB-111', 'KB-120', 'KB-121']` —— 该出现的旧版全被过滤掉了，现行版和干扰文档在占位。 |
| 根因 | `kbqa/retriever.py:240`（修复前）：`as_of = as_of or self.today`。检索层从不自己判断「这句话问的是哪天」，全靠调用方传；`/api/retrieve` 这一路没有规划器，于是永远按「今天」算。这是典型的「同一份业务判断，两个入口各写一遍，其中一个漏了」。 |
| 修复 | 第 15 次提交：`Retriever._as_of_from_query()`——问句里有明确时间窗且早于今天时，用 `parse_time` 给出的 `as_of`（该窗口最后一天）；没有时间或指向未来，仍按今天。同时给「当时在生效、现在已废止」的那一版加 `PAST_VERSION_BOOST = 1.5`，让它在文档更多的知识库里也不容易掉出前 5；还没生效的文档由既有的 `FUTURE_PENALTY` 压下去，不重复惩罚。 |
| 影响面 | 公开题 22.00 / 22.00 不变（R07「今年 618」的 as_of 落在 2026-06-18，KB-023 恰好当天生效；其余检索题没有过去时间窗）。真实知识库复核：「2026年5月……」→ `KB-012` 第 1（36.3），「2026年6月……」→ `KB-010` 第 2（9.9），不带时间的「外卖订单多久内可以退款」→ 仍是 `KB-013` 第 1。 |
| 回归测试 | `tests/test_historical_retrieval.py` 五条，改动前 3 红 2 绿：红的是 `::test_may_query_returns_the_version_in_force_then`、`::test_june_topup_query_returns_the_version_in_force_then`、`::test_after_new_version_july_query_returns_the_superseded_one`；一直绿的两条是 `::test_query_without_time_still_returns_current_version`、`::test_after_new_version_no_time_query_returns_the_new_one`，用来防止改过头（把已废止的都放进来）。 |



