# SweepMind — Minesweeper AI Solver (V17, frozen) · 扫雷 AI 求解器

**🎮 在线试玩（浏览器直接玩，零安装）：<https://dsm93721.github.io/SweepMind-v17/play/>** · 🌐 [English](https://dsm93721.github.io/SweepMind-v17/play/index_en.html) · 📺 [回放 Demo](https://dsm93721.github.io/SweepMind-v17/demo/) · 🧠 [研究 / 论文](https://github.com/DSM93721/SweepMind-R)

> **English** — SweepMind V17 is a hybrid **Minesweeper** solver built on **exact-probability**
> inference, **constraint** closure, and a Rust **anytime-POMDP** endgame planner, verified against
> **Minesweeper Arbiter 0.52.3** (MIT). It is not a single neural network.

> **研究/论文/证据在 [SweepMind-R](https://github.com/DSM93721/SweepMind-R)** —— 本仓库是**模型代码侧**，
> SweepMind-R 是**研究侧**（决定性同盘对照、论文、可复现证据）。两仓库互补，见文末「两个仓库的分工」。

**关键词 / Keywords**：Minesweeper AI · Minesweeper solver · 扫雷 AI · 扫雷求解器 · 扫雷算法 · exact probability · POMDP · anytime planning · constraint satisfaction · game AI · Minesweeper Arbiter · benchmark

## 🎮 立刻玩 / Play now

| 页面 | 说明 |
|---|---|
| **[🎮 试玩 · 互动游戏引擎](https://dsm93721.github.io/SweepMind-v17/play/)** | 浏览器里直接玩扫雷：自己玩 / SweepMind 提示 / SweepMind 自动通关 / 每格显示**精确踩雷概率**。右侧面板**随局面实时**显示必安全格、必雷格、一致方案数(denom)、pmin、3BV，并配白话解释；支持 **◀ 上一步 / 下一步 ▶ 复盘**（键盘 ← →）与行动记录「第 N 步」步数标记。纯前端、零依赖。 |
| **[📺 回放 · 决策 Demo](https://dsm93721.github.io/SweepMind-v17/demo/)** | V17.1 真实求解器的决策回放（逐步看 pmin / denom / 是否由 planner 决定）。 |
| **[🏠 页面导航](https://dsm93721.github.io/SweepMind-v17/)** | 两个页面的入口。 |

本地直接打开 `docs/play/index.html`（游戏引擎）或 `docs/demo/index.html`（回放）即可，无需服务器。
游戏引擎的核心在 `docs/play/sweepmind.js`（`sweep_solver.logic_state` + `v11_belief.ExactBelief` + pmin 猜测的 JS 移植；
已与 Python `ExactBelief` 逐状态交叉验证到 4e-16，n=200 自动对弈：beginner 98% / interm 84% / expert safe 36% / expert zero 54%）。

🌐 **English version of the play page**：<https://dsm93721.github.io/SweepMind-v17/play/index_en.html>（页头 🌐 中文 / English 可切换；本地为 `docs/play/index_en.html`）。
📄 **Release notes**：[docs/RELEASE_v17.1.md](docs/RELEASE_v17.1.md) · [English](docs/RELEASE_v17.1_en.md)

### ⬇ 下载离线包 / Download the offline package

想直接下载来玩 → **`SweepMind-Play-v17.1.zip`**（约 30 KB，解压即玩）：

- **GitHub Release 附件**：<https://github.com/DSM93721/SweepMind-v17/releases/download/v17.1/SweepMind-Play-v17.1.zip>（[Release v17.1](https://github.com/DSM93721/SweepMind-v17/releases/tag/v17.1) 的 **Assets** 里也能看到）
- **Pages 镜像**：<https://dsm93721.github.io/SweepMind-v17/download/SweepMind-Play-v17.1.zip>（仓库路径 `docs/download/SweepMind-Play-v17.1.zip`）
- **怎么玩**：解压 → 双击 `index.html`（中文）或 `index_en.html`（English）。免安装、免服务器、**断网可玩**。
- **包内**：`index.html` · `index_en.html` · `sweepmind.js` · `README.md` · `LICENSE`（MIT）。
- **隐私**：纯本地运行 —— 不发起任何网络请求、无统计、无 cookie / localStorage；包内不含本地路径 / 用户名 / 邮箱 / token（已扫描：唯一加载的资源是本地 `sweepmind.js`）。

📣 **还想发到更多平台？** 见 [docs/DISTRIBUTION.md](docs/DISTRIBUTION.md)：免费渠道清单（itch.io / Netlify / Cloudflare Pages / Vercel / HF Spaces / 社区…）× 我能自动化到哪一步 × 现成文案（itch.io / Show HN / Reddit / V2EX / 小众软件 / X）。


## Results（成绩，含决定性同盘对照）

**内置固定语料**（bench/corpus/，各 1000 盘，可离线复现）：

| | expert_zero | expert_safe |
|---|---:|---:|
| V17 | 51.0% (510) | 35.6% (356) |

Beginner ~97.5%，intermediate ~88.1%，no-guess 题集 100%。

**官方 BoardHunter 语料**（expert_rand_*，已内置到 bench/corpus/）—— 逐盘配对 McNemar（见 SweepMind-R）：

| | expert_rand_zero | expert_rand_safe |
|---|---:|---:|
| V17+C | 51.1% (511) | 36.0% (360) |
| asciibits | 49.3% (493) | 34.0% (340) |
| DavidNHill | 52.2% (522) | 38.3% (383) |

**决定性结论（2026-12 更新）**：对 DavidNHill **原生 Java 求解器**做逐盘配对（4000 盘 safe）后：

- **expert_rand_zero：SweepMind 与 DavidNHill 真打平**（McNemar p=0.50）。
- **expert_rand_safe：DavidNHill 领先 +2.17pp（p=0.008，显著）**；这 2.17pp 是「框架级差异」，
  8 条假说（V18–V22）证伪后确认为不可移植的单机制，不是点估计噪声。

> 之前的 README 只报「点估计差距」，容易误读。准确说法见
> [SweepMind-R/docs/REPORT_zh.md](https://github.com/DSM93721/SweepMind-R/blob/main/docs/REPORT_zh.md)。

## Reproduce / 快速运行

```powershell
$py = "<python3.12 with numpy/pillow>"
Set-Location <本目录>

# 离线固定棋盘基准（自包含，可迁移）
& $py bench\bench.py --corpus expert_rand_safe --boards 1000 --workers 4 --mode nf
& $py bench\bench.py --corpus expert_rand_zero --boards 1000 --workers 4 --mode nf

# 无头虚拟评测
& $py v17_eval.py --config cfg_v17_nf_expert.json --seeds 230000 230200 --workers 8 --out out.json

# 实机 Arbiter 播放（需本机运行 Minesweeper Arbiter 0.52.3，窗口类 TMain）
& $py v17_player.py --run-dir live_out --config cfg_v17_nf_expert.json --plan "expert:20"

# 先检查 Rust anytime 规划器 DLL 是否真的可用
& $py bench\verify_v17_runtime.py
```

> **复现前置条件**：快照必须包含 `native/target/release/sweep_core.dll`（SHA-256 见 FREEZE_v17.json）。
> 缺 DLL 时 `bench.py` 会报错退出（可加 `--allow-fallback-without-planner` 做显式消融）。

## Architecture / 架构

`sweep_solver`（逻辑）→ `v11_belief`（精确后验概率）→ `v14/v15`（anytime POMDP，Rust `sweep_core.dll`）
→ `v12_3_calibrator` + `sweepnet_v3`（兜底）。详见 `ARCHITECTURE.md`。

## 能力边界（诚实声明）

- 仅支持标准 8 邻域矩形扫雷（≤512 格）。
- `>8192 world` 的状态不做精确规划，退回贪心 pmin + 校准 MLP；专家盘约 79% 猜点在此范围。
- 专家级大 denom 猜点仍是**胜率**瓶颈（天花板 ≈38–40%）；深度 ≥2 精确值在本机算力下不可行。
- **效率**：NF 模式已 ≈3BV 高效；`cfg_v17_f_expert.json` 的「全插旗+全 chord」是**负优化（+21% 点击）**；
  研究侧的「选择性 chord」可再省 ~4% 点击（见 SweepMind-R/docs）。

## 两个仓库的分工（互通）

| | 本仓库 SweepMind-v17 | [SweepMind-R](https://github.com/DSM93721/SweepMind-R) |
|---|---|---|
| 定位 | **模型代码 / 可运行求解器** | **研究 / 论文 / 证据** |
| 内容 | 求解器源码、bench、配置、Arbiter 实机驱动 | 报告、论文、逐盘配对数据、实验脚本、复现指南 |
| 谁看 | 想跑起来、改代码、做基准 | 想了解「为什么、结论、怎么复现」 |

**一句话结论**：zero 约定 SweepMind 与 DavidNHill 并列第一；safe 约定 DavidNHill 领先 +2.17pp（显著）；
胜率主线已到信息论天花板，效率方向「选择性 chord」可再省 ~4%。详见
[SweepMind-R](https://github.com/DSM93721/SweepMind-R)。

## FAQ / 常见问题

- **What is SweepMind? / 这是什么？** A hybrid **Minesweeper solver**: exact-probability inference + constraint closure + a Rust **anytime-POMDP** endgame planner, with a calibrated MLP fallback. 扫雷 AI 求解器：精确概率 + 约束闭包 + anytime-POMDP 残局规划。
- **How strong is it? / 多强？** expert_zero **51.0%** (510/1000); expert_safe **35.6%** (356/1000); beginner ≈97.5%, intermediate ≈88.1%, no-guess 100%.
- **Is it a neural network? / 是神经网络吗？** No — not a single model. The core is exact inference + search; small MLPs are only a calibrated fallback. 不是单一神经网络，核心是精确推理 + 搜索。
- **How do I reproduce? / 怎么复现？** `python bench\bench.py --corpus expert_rand_safe --boards 1000 --workers 4 --mode nf`；or open the [live replay demo](docs/demo/index.html) / [play interactively](docs/play/index.html).
- **Where is the research / paper? / 论文与证据在哪？** [SweepMind-R](https://github.com/DSM93721/SweepMind-R)（中英报告 + PAPER + 配对数据）。

