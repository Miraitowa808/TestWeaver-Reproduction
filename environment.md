# 环境搭建

本文档记录在本机复现 TestWeaver 的完整步骤，**包含实测踩过的坑**。照这个走可以少走弯路。

---

## 1. 基础环境

- **必须用 Python 3.10。** `requirements.txt` 钉死了 `numpy==1.23.0`、`pandas==1.3.5`、`matplotlib==3.5.1`，这三个版本**都没有 cp311 及以上的 wheel**，用 Python 3.11+ 会装不上。
- 不需要 conda，venv 就够。
- 建议目录布局：仓库放 `~/projects/TestWeaver`，虚拟环境放 `~/venvs/testweaver`。

```bash
python3.10 -m venv ~/venvs/testweaver
source ~/venvs/testweaver/bin/activate
```

---

## 2. 安装依赖

`requirements.txt` 里有**两个装不上的包**，直接 `pip install -r requirements.txt` 会失败：

| 包 | 问题 |
|---|---|
| `litellm==1.50.1` | 已从 PyPI 下架（1.15 ~ 1.53 整段被 yank） |
| `coverup==0.6.0` | 各镜像源都取不到 |

**这两个包只服务于 CoverUp 基线，主流程（`testweaver.py` / `ablate.py`）完全不 import**，直接过滤掉：

```bash
grep -v -e '^litellm' -e '^coverup' requirements.txt > /tmp/req.txt
pip install -r /tmp/req.txt --timeout 300 --retries 8
```

**还要补一个 `requirements.txt` 里漏掉的依赖：**

```bash
pip install python-dotenv
```

`scripts/` 下的脚本在 **import 阶段**就执行 `from dotenv import load_dotenv`，没有它直接 `ModuleNotFoundError: No module named 'dotenv'`。

> **关于镜像源：** 清华源在部分网络环境下会返回 403 或空数据，实测不可用。走 `pypi.org` 直连 + 加大超时（`--timeout 300 --retries 8`）更稳。

---

## 3. 网络与代理

如果 git / pip 访问 GitHub / PyPI 失败，典型报错是：

```
fatal: unable to access '...': GnuTLS recv error (-110): The TLS connection was non-properly terminated.
```

同时 WSL 会提示"检测到 localhost 代理配置，但 NAT 模式下的 WSL 不支持 localhost 代理"。原因是 WSL 默认的 NAT 模式访问不到宿主机上的代理。修法：

1. Windows 侧 `C:\Users\<用户名>\.wslconfig`，在 `[wsl2]` 段加：

   ```ini
   [wsl2]
   networkingMode=mirrored
   ```

2. WSL 内设置 git 代理（假设宿主机代理在 7890）：

   ```bash
   git config --global http.proxy http://127.0.0.1:7890
   git config --global https.proxy http://127.0.0.1:7890
   ```

3. 执行 `wsl --shutdown` 后重新进入 WSL 生效。

镜像网络还附带一个好处：**WSL 里可以直接用 `localhost` 访问 Windows 上跑的服务**（例如宿主机上跑的 HTTP 服务）。

> 注意：SSH 协议**不走** `http.proxy`。实测镜像网络下 `github.com:22` 和 `ssh.github.com:443` 都能直连，所以用 SSH 推送不需要额外配置。

---

## 4. API 配置

```bash
cp .env.example .env    # 然后填入自己的 key
```

`.env` 已被 `.gitignore` 忽略，**不要提交**（`.env.example` 是模板，不含真实密钥，可以提交）。

```
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.deepseek.com/v1
```

- 使用 **DeepSeek 官方**接口。
- ⚠️ **不要**使用上游 README 里的 `https://llm-prof-tien.thaiminhpv.id.vn/`，那是原作者自用的第三方中转服务。

---

## 5. 数据集

被测项目就在 TestWeaver 仓库内部，**以 git 子模块方式引入，不要单独 clone**：

```bash
git submodule update --init codamosa
```

代码里硬编码了 `test_apps = Path("../codamosa/replication/test-apps")`，所以**必须从 `scripts/` 目录下运行**，否则找不到数据集。

`test-apps/` 下实际有 **34 个**项目（上游 README 声称 35 个）。

---

## 6. 模型名（本仓库已改好）

上游代码把模型名**硬编码**为 `deepseek-v3-0324`，**该模型已下线**，不改会直接返回 400。

**本仓库已经统一替换为 `deepseek-chat`（现指向 `deepseek-v4-flash`）**，改动位置：

| 文件 | 行号 |
|---|---|
| `scripts/testweaver.py` | 223, 260, 300, 342 |
| `scripts/ablate.py` | 215, 244, 273, 308 |
| `scripts/ablate_choose_test.py` | 229, 266, 306, 348 |
| `scripts/proposed.py` | 221, 250, 279, 314 |

> ⚠️ 其中 **`ablate_choose_test.py` 是 closest-test 消融的专用驱动脚本，也就是 A1 实验的入口**，最不能漏。
> `scripts/baselines/` 下还有几处 `deepseek-v3-0324`，属于 CoverUp / CodaMosa 基线的配置，本组不跑基线，未改动。

> 论文实验用的是 `deepseek-v3-0324`，与现在的 `deepseek-chat` 不是同一个模型。因此本仓库**只做实验内自比，不与论文数字直接对比**。

---

## 7. 跑起来

> ⚠️ **长实验开始前设置 pip 约束。** 驱动发现生成测试缺少依赖时会自动 `pip install`，可能顺手把 numpy 升到 2.x，之后 matplotlib 3.5.1 直接 import 失败（`_ARRAY_API not found`）。建议：
>
> ```bash
> echo 'numpy==1.23.0' > ~/constraints.txt
> export PIP_CONSTRAINT=~/constraints.txt
> ```

> ⚠️ **必须先 `source` 激活 venv 再跑**，不要用 `~/venvs/testweaver/bin/python` 绝对路径启动。
> 生成测试的执行路径原来写死裸 `python`，而未激活的 Ubuntu-22.04 只有 `python3`，
> 会让所有生成的测试静默判失败（`result_execute` 为空、覆盖率是假数字）。
> 该问题已在 `eval_overall.py` 改为 `sys.executable` 修复，但统一用激活方式启动仍是标准做法。

```bash
source ~/venvs/testweaver/bin/activate
cd scripts/
export PYTHONPATH=$(pwd)

# 1) 零成本自检：只解析包、打印计划，不调用 LLM
python testweaver.py --test-index 17 --dry-run

# 2) 最小项目真实运行（pytutils，未覆盖行最少、成本最低）
python testweaver.py --test-index 17

# 3) 消融实验
python ablate.py --test-index 17
```

**`--test-index` 的语义：** 0 基，索引**整个被测项目**（不是单个测试函数）。顺序 = `{suite}_modules.csv` 中首次出现的顺序，默认 `--suite cm` 共 24 个项目：

```
0 PySnooper   1 ansible    2 apimd      3 black      4 codetiming  5 cookiecutter
6 dataclasses-json         7 docstring_parser        8 flutes     9 flutils
10 httpie     11 isort     12 py-backwards            13 pyMonet   14 pypara
15 python-semantic-release 16 python-string-utils     17 pytutils  18 sty
19 thonny     20 tornado   21 tqdm      22 typesystem 23 youtube-dl
```

结果输出到 `scripts/output/cm/<package>/`。

**是否需要 Docker？** 主流程**不需要**。`--install-missing-modules` 默认开启，会用 pip 安装被测项目的依赖。Docker 只在跑 CoverUp / CodaMosa **基线**时才需要（本组不跑基线）。

---

## 8. A1：语义 closest-test 检索

A1 保持论文的候选池 `Cond(l_t) ∩ Exec(T)` 不变，只把**排序**从「控制行邻近度」换成语义相似度。

**在 WSL 内本地跑 `sentence-transformers`，不要依赖 Windows 侧的跨 WSL 服务**——少一层网络依赖，实验更可复现，也不用保证外部服务一直开着。

```bash
source ~/venvs/testweaver/bin/activate
pip install --timeout 300 --retries 8 --index-url https://download.pytorch.org/whl/cpu torch
pip install --timeout 300 --retries 8 "numpy==1.23.0" "transformers==4.49.0" "sentence-transformers==4.1.0"
```

- torch **走 CPU 源**，避免 PyPI 默认拉 CUDA 版（约 2GB）。
- `numpy==1.23.0` 必须钉死，否则会升到 2.x，破坏 requirements 里 2022 年的 pandas/matplotlib。
- **`transformers` 也必须钉 4.49.0，不能只写 `<5.0`**：4.57 里 `np.ndarray[tuple[int, int]]` 这类 numpy 2.x 的 typing 语法在 numpy 1.23 下 import 就报 `TypeError: Too few arguments for numpy.ndarray`。`sentence-transformers` 同理钉 4.1.0。

⚠️ **版本约束：** 安装时不要让它把 `transformers` 升过 **5.0**。本机其他项目在用 `jina-embeddings-v2`，而 5.x 移除了 `transformers.onnx.OnnxConfig`，会导致那边报错。

⚠️ **huggingface.co 在本机不可达**，下载模型前设置镜像：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

**实现位置** `scripts/semantic_retrieval.py`：

| 项 | 取值 |
|---|---|
| 模型 | `sentence-transformers/all-MiniLM-L6-v2`（384 维，CPU） |
| 目标文本 | 目标行 + 其控制依赖行（`Cond(l_t)`）的源码 |
| 候选文本 | 候选测试的源码 |
| 排序 | cosine 相似度取最大 |
| 缓存 | `scripts/.embedding_cache/embeddings.npz`，key = `sha256(模型名 + 文本)`，已 gitignore |

> 说明：计划里写的是「用执行态内联注释做 embedding」。但 harness 目前**没有按测试落盘执行态变量快照**（`result_execute` 只存 test 源码和 executed_lines），所以 A1 第一版用测试源码做候选文本。若要忠实实现执行态版本，需要在 `eval_overall.py` 里为每个通过的测试额外跑一次 `ExecutionTracer`，作为后续变体。

环境变量：

| 变量 | 默认 | 用途 |
|---|---|---|
| `TESTWEAVER_EMBED_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | 换模型 |
| `TESTWEAVER_EMBED_CACHE` | `scripts/.embedding_cache` | 换缓存目录 |
| `TESTWEAVER_EMBED_DEBUG` | 未设置 | 设为 `1` 打印每个候选的相似度 |
| `HF_ENDPOINT` | 未设置 | 国内设成 `https://hf-mirror.com` |

**实验入口**（`scripts/ablate_choose_test.py` 的 `--strategy`）：

| 值 | 条件 |
|---|---|
| 1 | 复现论文：upstream `find_closest_test`（默认） |
| 2 | Random(1) 下界 |
| 3 | Random(5) |
| 4 | **A1 语义排序** |
| 5 | 论文公式的严格行号距离 `min|c - l_t|` |

> ⚠️ upstream 的 `find_closest_test` 实际是「最内层控制行优先 + 测试文件顺序」，**不是**论文写的 `min|c-l_t|`；因此额外提供策略 5，报告里要说明这一点。

> WSL 内不一定配好了 CUDA 直通。这个量级 **CPU 就够**，不必折腾 GPU。

---

## 已知坑速查表

| 现象 | 原因 / 解决 |
|---|---|
| `ModuleNotFoundError: No module named 'dotenv'` | 漏装 python-dotenv，见第 2 节 |
| 装依赖时 `litellm` / `coverup` 找不到 | 正常，直接过滤，见第 2 节 |
| `GnuTLS recv error (-110)` | WSL 访问不到宿主机代理，见第 3 节 |
| `400` / model not found | 模型名还是 `deepseek-v3-0324`，见第 6 节 |
| numpy / pandas 装不上 | Python 版本不是 3.10，见第 1 节 |
| 找不到 `test-apps` 数据集 | 没在 `scripts/` 下运行，见第 5 节 |
| 刚加完 SSH key 仍报 `Permission denied (publickey)` | GitHub 密钥生效有几秒~几十秒延迟，稍等重试 |
| `PASS_TESTS 0` / `result_execute` 为空 / 覆盖率像假的 | 未激活 venv，子进程找不到 `python`；先 `source ~/venvs/testweaver/bin/activate`（代码已改用 `sys.executable`） |
| phase 2/3 报 `UnboundLocalError: missing_line_phase2` / `missing_line_phase3` | 没有任何行进入该阶段。phase 2 的成因之一是剩余未覆盖行都不是**可切片的块首行**（被 `re_format_line` 折叠掉）；本仓库已在 phase 2 前用 phase 1 的缺失集合初始化 |
| 不同测试的 `executed_lines` 完全相同 | 上游用最后一个 testcase 给所有「通过」的测试测覆盖率；本仓库已在 `eval_overall.py` 改为逐测试配对 |
| 下载模型卡在 huggingface.co | 国内不可达，`export HF_ENDPOINT=https://hf-mirror.com` |
| torch 安装要下 2GB+ | 默认 PyPI 是 CUDA 版；加 `--index-url https://download.pytorch.org/whl/cpu` |
| `TypeError: Too few arguments for numpy.ndarray` | transformers 太新（4.57）与 numpy 1.23 不兼容；钉 `transformers==4.49.0` |
| `AttributeError: 'NoneType' object has no attribute 'choices'` | DeepSeek 偶发返回空响应体（SDK 不报错）；`ablate_choose_test.py` 已用 `chat_create()` 重试并跳过该轮，重跑即可 |
| `ValueError: Invalid Python code: invalid syntax` 出现在 `re_format_line` | 上游 `reform_code_lines_fixed` 把字符串里的括号当成真括号，续行合并后代码非法；本仓库已改用忽略字符串内容的 `_net_bracket_count` |
| 重跑时报 `AttributeError: _ARRAY_API not found` / `numpy.core.multiarray failed to import` | 上一轮生成的测试触发了驱动内部的 `pip install <module>`，把 numpy 悄悄升到 2.x，matplotlib 3.5.1 随即 import 失败。先 `pip install numpy==1.23.0`，再设 `PIP_CONSTRAINT`（内容 `numpy==1.23.0`）后重跑 |
| 实验进程**无声退出**：日志最后停在 `PASS_TESTS`/tqdm，没有 traceback，exit code 0 | 生成测试里有 `sys.exit()`，而覆盖率测量在进程内 `runctx`，`SystemExit` 不会被 `except Exception` 捕获。本仓库已改为捕获 `BaseException` |
| phase 2 的 `PASS_TESTS` 全是 0，jsonl 里的测试以 ` ```python ` 开头 | LLM 回复带 Markdown 围栏，驱动原样入库，`run_evolution123` 的 `compile()` 直接语法错误。本仓库已统一用 `extract_generated_code()`：有围栏取代码块，无围栏保留原文（phase 1 的回复多数没有围栏，不能只按围栏处理） |
| prompt 里出现 `class 'None'`，生成/调用 `test_None`，phase 3 找不到 phase 1 的测试 | `find_enclosing_def_class` 对模块级函数返回 `class_name=None`。本仓库已统一 `unit_name = class_name or function_name or 文件名`，prompt、runner、`extract_test_func` 三处一致 |
