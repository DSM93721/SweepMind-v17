# Release v17.1 — frozen V17 + reproducibility fix + docs/CI refresh

> 🎮 **在线试玩 / Play in browser**：<https://dsm93721.github.io/SweepMind-v17/play/>（🌐 English：<https://dsm93721.github.io/SweepMind-v17/play/index_en.html>）· 📺 **回放 demo**：<https://dsm93721.github.io/SweepMind-v17/demo/> · 🏠 **入口页**：<https://dsm93721.github.io/SweepMind-v17/>
>
> 🌐 **English version of this release note**: [RELEASE_v17.1_en.md](RELEASE_v17.1_en.md)
>
> 中文说明在文末。

## What changed since v17.0

- Bundled the external official BoardHunter corpus (expert_rand_zero / expert_rand_safe, 1,000 boards each) so the comparison table is reproducible offline.
- Added QUICKSTART.md and requirements.txt.
- Added a static GitHub Pages replay demo (docs/demo/).
- Added a Windows CI smoke workflow (.github/workflows/smoke.yml) that verifies the planner DLL and runs a benchmark smoke.
- Corrected the comparison tables: bundled corpus vs external official corpus are now separated; fixed 511/1000 = 51.1% rounding.

## Reproduce

    python bench\verify_v17_runtime.py   # must print "Rust planner ready"
    python bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf
    python bench\bench.py --corpus expert_safe --boards 1000 --workers 4 --mode nf

Full manual: QUICKSTART.md

## Results

Bundled corpus (bench/corpus/, 1,000 boards each): expert_zero 51.0% (510), expert_safe 35.6% (356).

External official corpus (expert_rand_*, now bundled): V17+C 51.1% (511) / 36.0% (360),
asciibits 49.3% (493) / 34.0% (340), DavidNHill 52.2% (522) / 38.3% (383).
Plain V17 on the official corpus is reproducible via bench.py --corpus expert_rand_*;
the V17+C variant baseline is referenced by compare_v18.py / counterfactual_analysis.py.

Fresh held-out validation (10,000 boards per set, planner restored): expert_safe 36.29%
(95% Wilson 35.35–37.24), expert_zero 50.45% (49.47–51.43); 0 errors.

## 中文说明

- **V17 干什么的**：靠精确概率 + anytime-POMDP 残局搜索 + 校准兜底来自动下标准扫雷。
- **修了一个隐蔽问题**：公开快照缺 `sweep_core.dll` 时，规划器会悄悄退回低配路径，成绩就不准了。现在 `bench.py` 开跑就检查，缺 DLL 直接报错。
- **两套题集分开看**：仓库自带题集和官方 BoardHunter 题集不能混着比（文档已分开写）；顺带修正了 511/1000 = 51.1% 的舍入。
- **新增**：QUICKSTART.md、requirements.txt、纯静态 GitHub Pages 回放 demo（docs/demo/）、Windows CI 冒烟流程。
- **成绩**：仓库自带题集 expert_zero 51.0%（510）、expert_safe 35.6%（356）；新抽 10,000 盘留出集 expert_safe 36.29%、expert_zero 50.45%，0 报错。

---

## 2026-12-20 更新：效率模式 + NF 1000 盘复跑 + 回放 demo 重做

### NF 同语料 1000 盘复跑（4 个 expert 语料 × 1000 盘，0 报错）

| 语料 | 这次复跑 | 已发布 |
|---|---:|---:|
| expert_zero | 514/1000 (51.4%) | 510 (51.0%) |
| expert_safe | 356/1000 (35.6%) | 356 (35.6%) |
| expert_rand_zero | 511/1000 (51.1%) | 511 (51.1%) |
| expert_rand_safe | 358/1000 (35.8%) | 360 (36.0%) |

和已发布记录对得上：差的那几盘是 ExactBelief 用「时间上限」当截止条件带来的抖动，都在 Wilson 区间内。基线复现，胜率没有变化。

### 新增可选的 efficiency_mode（默认关闭，不影响胜率）

- `v17_efficiency.py`：只动「能 100% 确定」阶段的效率策略，思路来自 DavidNHill 的 EfficiencyHelper（先插旗再 chord，再加「先点零区」的点击顺序）。
- `v17_web_worker.py` / `v17_player.py`：加 `efficiency_mode` 开关（`f_eff` / `nf_3bv`），默认关。
- `cfg_v17_f_eff_expert.json`：f_eff 配置。
- 离线跑 200 盘 expert_rand_safe：总动作数 129.4 → 107.8（−16.7%/盘），胜率不变（结构等价，确定性重跑 0 分歧）；但实际耗时没变快（求解器算力是大头，动作轮数还变多了）。
- 报告：`reports/REPORT_v17.1_efficiency.md`、`reports/REPORT_v17.1_nf_1000.md`、`reports/RECORDS_v17.1_benchmark.md`、`FREEZE_v17.1_efficiency.json`

### 回放 demo 重做

- `docs/demo`：8 条 trace（7 胜 1 负），用 v17.1 worker 重录，标题也换成 v17.1：https://dsm93721.github.io/SweepMind-v17/demo/

---

## 2026-12-21 更新：可玩的扫雷引擎（`docs/play/`）—— 实时数值 + 白话解释 + 上一步/下一步复盘

**在线（GitHub Pages，零安装）：<https://dsm93721.github.io/SweepMind-v17/play/>** · 🌐 英文版：<https://dsm93721.github.io/SweepMind-v17/play/index_en.html>（页头有 中文 / English 切换）
本地直接打开 `docs/play/index.html` 即可（核心在 `docs/play/sweepmind.js`，纯前端、零依赖、无后端）。
**⬇ 离线包**：`SweepMind-Play-v17.1.zip` — [Release 附件](https://github.com/DSM93721/SweepMind-v17/releases/download/v17.1/SweepMind-Play-v17.1.zip) · [Pages 镜像](https://dsm93721.github.io/SweepMind-v17/download/SweepMind-Play-v17.1.zip) —— 解压后双击 `index.html` 即可，离线可玩；纯本地、无网络请求（已做隐私扫描：无本地路径 / 用户名 / 邮箱 / token）。

### 是什么

一个**浏览器里开箱即用的完整扫雷游戏引擎 + SweepMind 核心求解器**：

- 🎮 **自己玩**：左键翻开 / 右键插旗 / 中键或点数字 chord；三档难度（初级 9×9·10 雷、中级 16×16·40 雷、高级 30×16·99 雷）；首击「3×3 安全区」或「仅首格安全」可切换。
- 💡 **提示**：高亮 SweepMind 的最优步（有必安全格 → 全部翻开；否则 pmin 最小格）。
- 🤖 **SweepMind 自动**：一步步自己通关，速度可调，带行动日志。
- 🧮 **揭示每格精确踩雷概率**：开启「显示概率 %」后，每个隐藏格直接标出百分比（绿→红热度色）；悬停显示「第 r 行 第 c 列 · 踩雷概率 8.3%（在 2.3×10¹² 种一致方案里）」。
- 📊 **随局面实时更新的数值面板 + 白话解释**：已翻开/目标、剩余雷数、必安全格、必雷格、一致方案数 denom、最优格踩雷概率 pmin、3BV、决策类型、推理用时(ms) —— **每一项都配一句人话**（例：「一致方案数 = 和当前所有已翻开数字都吻合的布雷方式总数；越大越不确定」；「pmin = 当前最安全格子的踩雷概率，0% = 必安全，100% = 必雷」）。
- 🧠 **「SweepMind 这一步」白话解读** + 术语表：如「逻辑推理 → 找到 3 个必安全格」「没有必安全格 → 猜 (4, 12)：踩雷概率 8.3%，在所有 2.3×10¹² 种一致方案里有 8.3% 这一格是雷」。
- ↩️ **复盘（上一步 / 下一步）**：每个动作都存快照，`◀ 上一步` / `下一步 ▶` / `⏭ 最新`（键盘 ← →）逐帧回看；行动记录每一步带「第 N 步」标签；**复盘时计时器冻结在该步**，回到最新后再从快照时间续走（复盘耗时不计入游戏用时）。
- 🏠 **入口页**：<https://dsm93721.github.io/SweepMind-v17/> 现为「🎮 试玩 / 📺 回放」双入口落地页；`docs/demo/` 回放页也加了白话术语解释与试玩入口。

### 求解器范围（诚实边界）

`docs/play/sweepmind.js` 是 v17 核心的 **JS 移植**：`sweep_solver.logic_state`（单点 + 子集消去 + 全局雷数）+ `v11_belief.ExactBelief`（约束连通分量枚举 + 自由格组合数卷积 → 每格精确边际概率）+ pmin 最小概率猜测。
**不含** Rust anytime-POMDP 规划器与校准 MLP 兜底（那是完整 v17 求解器的加分项）—— 所以它是一个「可玩、可解释、概率精确」的核心演示，而不是完整 v17 的替代品。

### 验证

- **逐状态交叉验证**：JS `ExactBelief` vs Python `v11_belief.ExactBelief`，25 个猜测状态（denom 最大 ~1e104）每格概率最大绝对误差 **4.16e-16**。
- **自动对弈 n=200 盘**（随机首击、NF、无 efficiency 模式）：beginner zero **98.0%**、intermediate zero **84.0%**、expert safe **36.0%**、expert zero **54.0%**；fallback 约 0 次/盘。
- 脚本：`tools/test_play_solver.js`、`tools/crosscheck_js_py.py`。

