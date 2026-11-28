# TestWeaverSmallWork

复现 **[ICSE 2026] TestWeaver: Execution-aware, Feedback-driven Regression Testing Generation with Large Language Models**
（[arXiv 2508.01255](https://arxiv.org/abs/2508.01255)），并在此基础上做改进实验 **A1**。

> 课程项目（2026-09 起，约 6 周）。本组工作聚焦 A1：**用语义相似度替代行号距离来选择 closest test**。

---

## 上游出处与声明

本仓库基于 [FSoft-AI4Code/TestWeaver](https://github.com/FSoft-AI4Code/TestWeaver) 复现。

- 上游 commit：`8770952`
- 许可证：**Apache-2.0**，`LICENSE` 原样保留
- **原始代码版权归原作者所有。** 本仓库中 `scripts/`、`config/`、`codamosa/` 等绝大部分内容来自上游，未经改动
- 本组自己的改动见下方「本组改动」，完整清单可随时用 `git diff upstream/main` 导出

`upstream` 远端指向原始仓库，便于拉取更新和对比：

```bash
git fetch upstream
git diff upstream/main --stat          # 看我们改了什么
git diff upstream/main -- scripts/     # 只看 scripts/
```

---

## 本组改动：A1 —— 语义相似度 closest-test 检索

**动机。** TestWeaver 的核心机制之一是 *closest test retrieval*：为每个未覆盖的目标行，从既有测试中挑出一个"最接近"的测试，作为上下文喂给 LLM。原实现依据**条件行（conditional lines）的行号先后**来挑选——它只利用了程序结构上的近邻关系，完全忽略了代码**语义**。A1 探索改用**语义相似度**来排序，预期能把语义上更相关的测试提供给 LLM，从而生成更有针对性的测试、缓解 coverage plateau。

**切入点：**

| 位置 | 作用 |
|---|---|
| `scripts/semantic_retrieval.py` | **A1 主改动**：语义 closest-test 检索（embedding + cosine + hash 缓存） |
| `scripts/data_utils.py` → `find_closest_test()` | 上游排序逻辑，保留作为策略 1；新增严格行号距离 `find_closest_test_distance()`（策略 5） |
| `scripts/get_conditional_line.py` | 候选池筛选，即 Cond(l_t) |
| `scripts/ablate_choose_test.py` → `--strategy 4` | A1 实验入口（1=upstream / 2=Random / 3=Random(5) / 4=语义 / 5=行号距离） |
| embedding 模型 | `all-MiniLM-L6-v2`，CPU 本地跑（见 [environment.md](environment.md) 第 8 节） |

> ⚠️ 上游 `find_closest_test()` 的实际行为是「最内层控制行优先 + 测试文件顺序」，**不是**论文公式 `min|c-l_t|`。为了能准确复现论文基线，另实现了策略 5。报告里需要说明这一差异。

**复现调整（不属于 A1，但同样算本组改动）：** 上游代码把模型名**硬编码**为 `deepseek-v3-0324`，该模型已下线。本组已在四个驱动脚本中统一替换为 `deepseek-chat`（现指向 `deepseek-v4-flash`）：`testweaver.py` / `ablate.py` / `ablate_choose_test.py` / `proposed.py`。

⚠️ 这是**模型替换**而不是方法改进，论文用的是 `deepseek-v3-0324`。报告中必须作为 *threat to validity* 写明，因此本仓库只做**实验内自比**，不与论文数字直接对比。

**状态：** 🚧 进行中。

---

## 环境与运行

完整的搭建步骤、依赖坑、代理配置见 **[environment.md](environment.md)**。这里只放最短路径：

```bash
cd scripts/
export PYTHONPATH=$(pwd)

python testweaver.py --test-index 21 --dry-run   # 零成本自检，不调 LLM
python testweaver.py --test-index 21             # 真实运行，会消耗 API 额度
python ablate.py     --test-index 18             # 消融实验
```

**关于 `--test-index`：** 它是 **0 基**、索引**整个被测项目**（不是单个测试函数），顺序等于 `test-apps/cm_modules.csv` 中首次出现的顺序。默认 `--suite cm` 共 **24 个**项目，常用的几个：

`0` PySnooper · `4` codetiming · `8` flutes · `18` sty（最小，19 行） · `20` tornado · `21` tqdm · `23` youtube-dl

> 建议总是先跑小项目（`--test-index 18`）验证改动，再放量。

**A1 实验矩阵**（3 项目 × 3 条件，会真实花钱）：

```bash
source ~/venvs/testweaver/bin/activate
cd scripts
bash run_a1_matrix.sh                 # 默认 PROJECTS="17 20 22" STRATEGIES="1 2 4"
PROJECTS="17" STRATEGIES="1 4" bash run_a1_matrix.sh   # 先用单个项目验证管线
```

结果分别落在 `scripts/output/cm.s<strategy>/<package>/`，日志在 `logs/`。策略含义见 [environment.md](environment.md) 第 8 节。

---

## 数据集

被测项目来自 CodaMosa (CM) 套件，**以 git 子模块方式引入**，不是单独 clone：

```bash
git submodule update --init codamosa
```

代码中硬编码了路径 `test_apps = Path("../codamosa/replication/test-apps")`，因此**必须从 `scripts/` 目录下运行**。

`test-apps/` 下实际有 **34 个**项目（上游 README 写的是 35 个）。

---

## 当前进度

- [x] 环境搭建、仓库建立
- [x] 跑通 `--dry-run` 自检
- [x] 流程跑通：pytutils 12 个文件完整走完 phase 1/2/3（strategy 4）
- [ ] 复现基线 s1 / Random(1) 对照（单轮约 ¥4.7，余额不足，未跑）
- [x] A1 语义相似度改动：pytutils 真实运行完成，整体覆盖率 69.35%，见 [`results/a1_pytutils_20261103.md`](results/a1_pytutils_20261103.md)
- [x] 排查 phase 2 零增益：围栏代码未提取 + `test_None` 命名，已修复并用旧输出零成本重放验证（未重新烧钱运行）
- [ ] 消融实验与结果分析（受预算限制，见上文结果记录的「未完成事项」）
- [ ] 结题报告

---

## 注意事项

- ⚠️ 上游 README 里 baseline 用的 `OPENAI_BASE_URL=https://llm-prof-tien.thaiminhpv.id.vn/` 是**原作者自用的第三方中转服务**，本组一律不使用，统一走 DeepSeek 官方 `https://api.deepseek.com/v1`。
- ⚠️ 上游代码中模型名硬编码为 `deepseek-v3-0324`，**该模型已下线**。本仓库已在四个驱动脚本中统一改为 `deepseek-chat`，详见「本组改动」与 environment.md 第 6 节。
- 论文实验使用的 `deepseek-v3-0324` 与当前的 `deepseek-chat`（现指向 `deepseek-v4-flash`）**并非同一模型**。因此本仓库只做**实验内自比**，不与论文数字直接对比。
- `cache/` 下的覆盖率数据、以及 `scripts/baselines/*/docker-images/` 下的镜像归档都是**上游自带的大文件**（仓库总计约 223MB），本组主流程不使用，保留它们是为了让与上游的 diff 保持干净。
- `find_closest_test()` 的兜底分支使用 `np.random.randint` 随机挑选测试。**做 A1 消融对比前必须固定随机种子**，否则结果不可复现。
- 本仓库修了七个上游 harness bug，会改变复现数字，报告需写明：① `eval_overall.py` 里所有「通过」的测试原本都用**最后一个** testcase 测覆盖率，导致每个测试的 `executed_lines` 都是错的、closest-test 检索失效；② 组合文件（源码 + 测试）的行号未减去偏移量，导致 `missing_lines` 错位；③ phase 1 结束后若剩余缺失行都不是可切片的块首行（被 `re_format_line` 折叠），phase 2 循环一次都不执行，`missing_line_phase2` 未定义，整轮以 `UnboundLocalError` 终止（已在 `ablate_choose_test.py` 的 phase 2 前用 phase 1 的缺失集合初始化）；④ `reform_code_lines_fixed` 统计括号时把字符串字面量里的括号也算进去，`cur = line.replace('(', '')` 这类行会被误判为未闭合，续行缓冲吞掉后续整个函数、产出非法 Python，pytutils/lazy/lazy_import.py 因此崩溃（已改用忽略字符串内容的 `_net_bracket_count`）；⑤ 覆盖率测量用 `t.runctx` 在**进程内**执行生成的测试，测试里的 `sys.exit()` 抛出 `SystemExit` 不属于 `Exception`，会让整个实验静默退出（无 traceback、exit code 0），已改为捕获 `BaseException` 并记为失败测试；⑥ 四个生成函数把 LLM 原始回复（含 ` ```python ` 围栏）直接写进 jsonl，`run_evolution123` 直接 `compile()` 必然 `SyntaxError`——phase 2 的 1080 个测试原始可编译数为 0（94% 带围栏），phase 1 也有 123/360 被整批丢弃，已统一用 `extract_generated_code()`（有围栏取代码块、无围栏保留原文）；⑦ phase 2/3 对模块级函数用 `class_name=None` 生成并调用 `test_None`，phase 3 找「最接近测试」时 `extract_test_func(..., None)` 匹配不到 phase 1 的 `test_<函数名>`，已统一改用 `unit_name = class_name or function_name or 文件名`。修复前后的零成本重放数据见 [`results/a1_pytutils_20261103.md`](results/a1_pytutils_20261103.md) 的「phase 2 零增益」一节。
- DeepSeek 偶发返回空响应体：SDK 不抛异常、直接给出 `None`，上游代码在 `response.choices` 处崩溃并终止整轮实验（2026-11-03 实测一次）。`ablate_choose_test.py` 已用 `chat_create()` 统一包装四处 `chat.completions.create`（失败重试 3 次、空响应视为失败、最终失败返回 `None` 并跳过该轮），客户端另设 `max_retries=3`；错误修复轮另有 try/except，不会因单个文件失败终止整个项目。
- 上游曾用 `print('api_key', ...)` 把 API key 明文打进日志，本仓库已移除该行；`.env` 也已被 gitignore。

---

## 上游原版 README

上游 README 中还包含 CoverUp / CodaMosa 基线的完整运行说明（本组未使用）。需要时用：

```bash
git show upstream/main:README.md
```
