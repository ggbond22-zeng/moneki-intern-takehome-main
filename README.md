# 经营看板 + 问答服务

给连锁餐饮运营用的问答服务：一条线查 POS 销售数据库，一条线查公司知识库，最后拼成一段中文回答。
本仓库是 Moneki.ai 全栈开发实习生作业的实现，评测范围是 `docs/API_CONTRACT.md` 里的四个接口。

## 运行环境

- Python **3.12**
- 依赖：`fastapi` / `uvicorn` / `httpx`，测试用 `pytest`（见 `starter/requirements.txt`）
- 不需要大模型 Key：四个评测接口全程不调用模型。配了 `LLM_*` 才会走模型回答，否则走本地模板

## 快速开始

以下命令在仓库根目录开始。Windows 用 `.venv/Scripts/python.exe`，macOS/Linux 用 `.venv/bin/python`，下文用 `<PY>` 代指。

### 1. 建虚拟环境并装依赖

```bash
cd starter
python3.12 -m venv .venv
<PY> -m pip install -r requirements.txt
```

装了 [uv](https://docs.astral.sh/uv/) 的话，`make setup` 等价于：

```bash
uv venv --python 3.12
uv pip install --python <PY> -r requirements.txt
```

### 2. 重建清洗表与检索索引（必须执行）

```bash
make rebuild
```

没有 `make`（例如 Windows 默认环境）时：

```bash
cd starter && <PY> -m kbqa.rebuild
```

产物：

| 产物 | 说明 |
|---|---|
| `starter/var/clean.db` | 按 KB-001 口径清洗后的销售明细，指标都查这张表 |
| `starter/.cache/index.json` | BM25 检索索引缓存，不入库，可随时重建 |

> **Windows 注意**：服务运行时持有 `var/clean.db`，此时重建会因文件占用失败。先停服务再 `rebuild`。

### 3. 起服务

```bash
make run
# 或
cd starter && <PY> -m uvicorn kbqa.server:app --host 127.0.0.1 --port 8000
```

默认地址 `http://127.0.0.1:8000`，换端口用 `PORT=8080 make run`。

### 4. 跑测试与评测

```bash
make test          # 或 cd starter && <PY> -m pytest tests -q

# 评测（脚本只依赖标准库，用哪个解释器都行）
python3 eval/run_eval.py --base-url http://127.0.0.1:8000 \
  --questions eval/public_questions.jsonl                     # macOS/Linux
starter/.venv/Scripts/python.exe eval/run_eval.py --base-url http://127.0.0.1:8000 \
  --questions eval/public_questions.jsonl                     # Windows
```

报告写到当前目录的 `report.json` / `report.md`，可用 `--out <dir>` 指定别的目录。

## 换一套数据或知识库

```bash
make rebuild DATA_DIR=/path/to/data KB_DIR=/path/to/knowledge_base
# 没有 make 时
cd starter && DATA_DIR=/path/to/data KB_DIR=/path/to/knowledge_base <PY> -m kbqa.rebuild
```

三个路径变量也可以直接作为环境变量传给 `make run`。

| 变量 | 默认 | 说明 |
|---|---|---|
| `DATA_DIR` | 仓库根 `data/` | 放 `pos.db`（SQLite） |
| `KB_DIR` | 仓库根 `knowledge_base/` | 放 KB 编号文档（md / txt / html） |
| `VAR_DIR` | `starter/var/` | 清洗表输出目录 |
| `TODAY` | `2026-09-01` | 系统的“今天”，只给测试留口子，默认就是契约值 |
| `LLM_BASE_URL` / `LLM_API_KEY` / `LLM_MODEL` | 空 | 三个都配才走模型，否则 mock 模式 |
| `LLM_TIMEOUT` / `CHAT_BUDGET` | `120` / `150` | 单次模型调用与整轮对话的时间上限（秒） |

## 接口

评测只覆盖前四个，字段与类型见 `docs/API_CONTRACT.md`。

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 服务状态、进索引的文档数与片段数、清洗后有效行数 |
| GET | `/api/metrics/summary` | 区间汇总：净营业额、退款、有效订单数、客单价、销量 |
| GET | `/api/metrics/daily` | 区间内逐日指标，无营业额的日子补 0 |
| POST | `/api/retrieve` | 纯检索，返回恰好 `top_k` 条片段，不调用模型 |
| POST | `/api/chat` | 完整问答（不在评测范围） |
| GET | `/api/trace/{trace_id}` | 单次问答的链路记录（不在评测范围） |
| GET | `/api/data_quality` | 清洗台账：剔除了多少行、各因为什么（不在评测范围） |

## 数据与口径

- 销售数据：`data/pos.db`（SQLite），`data/*.csv` 是同内容的导出，便于直接查看
- 指标口径：`knowledge_base/handbook/KB-001_指标口径手册_v3.md`，要点是
  净营业额含退款行（金额本身为负）、有效订单数按 `order_id` 去重、销量要减退款行、
  `amount` 为空的行直接剔除不回填
- 系统的“今天”固定 `2026-09-01`，所有“现在/最近”以这一天为准（`starter/kbqa/config.py`）
- `knowledge_base/` 里没有 `KB-xxx` 编号的文件（如目录说明 `README.md`）不算文档，不进索引

## 目录结构

| 路径 | 内容 |
|---|---|
| `data/` | POS 导出的 SQLite 与同内容 CSV |
| `knowledge_base/` | 公司文档：口径手册、制度、通知、门店档案、周报、参考表 |
| `starter/kbqa/` | 服务实现 |
| `starter/tests/` | 测试（接口冒烟 + 各根因的回归用例） |
| `eval/` | 公开题库与评测脚本 |
| `docs/API_CONTRACT.md` | 必须遵守的接口契约 |
| `DEBUG_LOG.md` | 第一轮排查记录：七个根因的现象、验证、修复与回归测试 |

服务内部按两条线组织：`cleaning.py → tools.py` 负责数字，`loader.py → chunker.py → tokenizer.py → index.py → retriever.py` 负责文档，`service.py` 把两者接到 HTTP 层。

## 已知限制

- `requirements.txt` 没有锁版本，重装可能拿到更新的 fastapi（交付环境 0.165.2，验证环境 0.166.0，四个接口行为一致）
- Windows 上重建需先停服务（见上文）；`Makefile` 里的解释器路径是 POSIX 布局，Windows 请直接用命令而非 `make`
- `/api/chat`、`planner`、`answerer` 那一半不在评测范围，只有接口冒烟测试，没有针对回答质量的断言
