# 附录：V15 分析评价（来自本机会话 <session>… 的最终回答）

> 来源：`<DSH>\sessions\...\<session>\session.v4.jsonl.zstd`，解压后取 `assistant/message` 文本。该会话对 V15 做了代码审计和网络对比；以下是原文保留，未改写。

# SweepMind v15 深度分析：架构、水平、改进空间与网页版 harness 可行性

> 我读了 `deliverables/Minesweep_AI_v15/` 的 README、FREEZE、live 报告、v15 全部核心代码、Rust 源码（`native/src/lib.rs`）、v11/v14 的 belief 与策略代码，并跑了一次 `v15_native` 的 1×2 小棋盘冒烟测试（`exact=1, value=0.5`，DLL 正常）。以下数字都来自本机证据文件或文末公开来源。

---

## 1. v15 到底是什么

**一句话：它不是“一个神经网络模型”，而是一个“精确约束推理 + 精确后验 + Rust 位运算 anytime POMDP 残局规划器 + 极小神经网络兜底”的混合求解系统。** v15 是 v14 的探索性延伸（没有重训网络、没有改 Arbiter 规则、不替代冻结的 v14 交付）。

### 1.1 架构分层

```
[感知层]  Arbiter 窗口 BitBlt → classify_board → np.int8 grid（-2=隐藏, 0..8=数字）
              │   （固定 20px 格子、固定调色板、固定 X0=20/Y0=126）
[逻辑层]  sweep_solver.logic_state
              │   单点规则 + 子集消去（subset difference）+ 全局雷数闭包
              │   产出：safe 集合 / proven 雷 / 约束列表
              ▼
[信念层]  v11_belief.ExactBelief
              │   约束按连通分量分解 → 每个分量做传播+DFS 枚举（limit 400k）
              │   分量雷数直方图 × 自由格超几何分布 卷积 → 一致世界数 denom
              │   得到每个候选格的精确边际雷概率 probs
              ▼
[决策层]  v15_policy.choose_guess_v15
              ├─ denom ≤ 8192 且 pmin>0 → v15_planner → Rust sweep_core.solve()
              │      状态 = (一致世界子集 S, 隐藏格掩码 H)
              │      位压缩世界（8×u64=512格）；eval_action 按观测分组：
              │      0 洪泛按 (新 hidden mask + 新线索字节) 分组；非0按 clue 1..8
              │      记忆化 expectimax + 分支定界（P(safe) ≤ incumbent 即剪枝）
              │      安全闭包宏：全 S 世界都安全的格 → 一次宏转移
              │      精确对称商：D4（正方形）/ 4 种（矩形），随机盘实测触发 0 次
              │      anytime：每完成一个根动作给出可证下界；超时/超节点返回 incumbent
              ├─ 否则 → v13/v14 tie 规则（tie_zexact、zdeg 等）+ 一轮 lookahead
              ├─ 枚举失败 → SweepNet v3（73→256→128→1 的小 MLP）+ v12.3 校准器兜底
              └─ denom>8192 且开启 rollout → 精确后验采样 128 世界 → 同一 Rust solver
                       （200 开发种子上是负结果，默认关闭）
              ▼
[动作层]  Win32 鼠标：左键 / 右键旗 / 中键 chord；wait_change 等稳定帧 → 新 grid → 循环
```

### 1.2 v15 相比 v14 的新增点

| 改动 | 内容 |
|---|---|
| 搜索核心 | v14 的 256-world Python DFS → Rust cdylib，状态压缩为 `(S, H)`，位并行、memo、分支定界、安全闭包宏 |
| 触发条件 | v14 只在 pmin 平局时进 DP；v15 对**每个** denom≤cap 的风险状态都尝试，可主动选 `pchosen > pmin`（实盘 4 次） |
| cap | 256 → **8192**（可配 16384），0.5s / 100k 节点 |
| rollout | 精确后验采样 + 粒子 belief 求解（负结果，默认关） |
| 验证 | 122 个 ≤256-world 状态：v15 全部精确；与 v14 共同完成的 92 个值一致到 1.1e-16 |
| 实盘 | NF 与 F（右旗+chord）各 3 档 × 50 局，共 300 局 |

### 1.3 “模型”的真实体量

- 历史神经网络总共有 6 个权重文件，都很小：SweepNet v1 39KB（49→96→48→1）、v2/v2a 77KB（49→128→96→1）、v3 210KB（73→256→128→1）；两个校准器 8KB/14KB（29→32/64→16→1）。
- 在 200 个 Expert 种子的 788 个猜点状态里，**只有 16 个（2.0%）用到神经网络回退**；其余 772 个都是 ExactBelief 精确后验。v15 没有训练新网络。
- 所以讨论“模型能力”，主要是在讨论**精确推理 + 搜索**，而非学习模型。

---

## 2. 实测成绩与能力边界

### 2.1 本机证据数字

| 项目 | 结果 |
|---|---|
| 小世界精确性（122 个 ≤256-world 状态） | v15 **122/122 exact**；v14 92/122、超时 30；共同 92 个值最大差 1.1e-16 |
| 257–8192 world 压力测试（26 个） | v15：**2 个证明最优 + 24 个预算内 incumbent**；v14：0 完成 / 26 超时 |
| 9968–15304 world（7 个，cap16384） | v15：0 exact / 7 budget incumbent |
| 200 开发种子（Expert） | v14 DP256 83/200；v15 anytime 82/200；commit-exact-only 80；rollout 75（负结果） |
| **400 独立 holdout（230000–230399）** | v14 **162/400=40.5%**；v15 **168/400=42.0%**，McNemar p=0.451（不显著） |
| **真实 Arbiter NF（3×50，截图审计更正后）** | 初 41/50=82%、中 40/50=80%、高 21/50=42%；**合计 102/150=68.0%** |
| **真实 Arbiter F（3×50，更正后）** | 初 44/50=88%、中 36/50=72%、高 17/50=34%；**合计 97/150=64.67%** |
| 合并 live | **199/300=66.33%**，Wilson [60.81, 71.44] |
| 审计纠正 | 原始记 204 胜；5 局“胜”实为红爆负局（玩家 `wait_change` 在爆炸动画首帧误判）；v15 求解器本身无错 |

### 2.2 一个关键的新发现：exact 规划器的覆盖面其实很小

我从 v14 probe（200 个 Expert 种子、788 个猜点）里统计了 `denom`：

- 有精确后验的 772 个猜点中：**≤8192 world 的只有 148 个（19.2%）**（其中 ≤256 的 122 个）
- 257–8192：26 个；8193–16384：7 个；16385–65536：6 个
- **>65536：611 个（79.1%）**，中位数 denom ≈ 1.9×10⁸⁶
- 这些巨大 denom 主要来自**自由格的组合数爆炸**（例：第一猜后 476 个自由格、仅 3 个约束变量）
- 772 个猜点中 612 个（79.3%）存在 pmin 平局

**含义：v15 的精确 POMDP 是“残局精密仪器”，不是全局武器**——大约 80% 的猜点还在用贪心 pmin + tie 规则 + 小网络兜底决定。它的 +1.5pp 不显著，与这个覆盖比例一致。

### 2.3 能力边界

**能做**：标准 8 邻域矩形扫雷（≤512 格，8×8/16×16/16×30 及自定义小盘）的精确闭包、精确后验、≤8192 world 的精确/anytime POMDP、NF 与 F 两种动作模式、无头同种子评测与实盘播放、完整遥测/截图审计。

**不能做（目前）**：>512 格盘面；>8192 world 的精确最优；真正 POMCP 树（当前采样层只是 sample-average，已证伪）；F 模式下 chord/flag 进入 planner（只在动作层）；速度/3BV/s 目标优化；开局优化（first 固定）；跨皮肤/跨平台感知；任意版本自动识别。

---

## 3. 网络检索：相关求解器对比

> ⚠️ 这些公开数字的**首击规则、棋盘尺寸、是否 no-guess、超时是否算负**都不同，不能严格同口径；仅用于定位水平带。

| 系统 / 工作 | 方法 | 公开 Expert 胜率 | 备注 |
|---|---:|---:|---|
| **SweepMind v15（本机）** | 精确闭包 + ExactBelief + Rust anytime POMDP（≤8192 worlds） + 小 MLP 兜底 | 虚拟 42.0%（168/400，classic safe-only 首击）；live NF 42%（21/50） | 精确残局层是差异化点，但覆盖小、增益 NS |
| DavidNHill Java / [JSMinesweeper](https://github.com/DavidNHill/JSMinesweeper) | 概率引擎 + progress% + secondary safety + 50/50 检测 + **≤750 world 的 brute-force 完美搜索** | Classic **41%**；Modern（首击开 3×3）**54.3%** | 与本机架构最相似：也有小世界完美搜索；hint“平均 3.3 猜” |
| [nabenabe0928/mine-sweeper-solver](https://github.com/nabenabe0928/mine-sweeper-solver) | CSP + DFS 剪枝 + 全局雷数组合加权精确后验 | Easy 96% / Med 87% / Hard **46%**（16×30/100） | 纯单步 pmin，无 POMDP；超 1h 算负 |
| [gamescomputersplay/minesweeper-solver](https://deepwiki.com/gamescomputersplay/minesweeper-solver/2.1-solving-methods) | CSP 分组枚举 + 局部规则 | ~**38.6%** expert | progressive/heuristic |
| [henrlly/minesweeper-solver](https://github.com/henrlly/minesweeper-solver) | CSP（coupled subsets） | **38.0%** expert | 确定性规则 |
| [PAFG 论文](https://minesweepergame.com/math/a-solver-of-single-agent-stochastic-puzzle.pdf) | 模式/概率启发 | 96.4 / 86.3 / **45.6%** | 表格数据 |
| [Exploring Efficient Strategies (AAAI-W 2017)](https://minesweepergame.com/math/exploring-efficient-strategies-for-minesweeper-2017.pdf) | 启发 + 准最优 | 81.6 / 78.1 / 39.6%；quasi-optimal 40.1% | 首击规则不同 |
| [A Minesweeper Solver Using Logic Inference, CSP and Sampling](https://ar5iv.labs.arxiv.org/html/1810.03151) | 逻辑推理 + CSP + 采样 | — | 综述了 Nakov & Wei 2003 的 POMDP→MDP（仅 4×4 可解） |
| [TRIMS 2025](https://link.springer.com/chapter/10.1007/978-3-032-18477-1_2) | 三阶段混合（约束传播、概率、信息价值） | 宣称 SOTA（未核到具体数） | 说明 CSP+信息启发仍是主线 |
| POMDP 综述/幻灯（[LRI](https://www.lri.fr/~sebag/Slides/RL_MAB_2018.pdf)） | CSP-PGMS、SPS 等 | 80 / 45 / 34% | 早期状态；CSP-PGMS 是强基线 |
| [SlopSweeper](https://github.com/mrybok/SlopSweeper)（浏览器） | 精确概率 + ≤1000 layouts 时穷举所有后续 line of play | — | 说明“浏览器 + 小世界精确搜索”可行 |

**解读：**

- v15 的 42%（classic 首击只保一格安全）处在公开开源 CSP 求解器的同一水平带（38–46%），与 JSMinesweeper 的 classic 41% 基本持平，但没超过公开最好（46% / 45.6%）；modern 3×3 开局可到 ~54%，规则不同不能直接比。
- 纯 CSP + 精确概率是当前主流强解；**把“小世界 POMDP 精确搜索”做进位并行、8192 worlds/0.5s 的 Rust 引擎是 v15 的独特工程贡献**（JSMinesweeper 的 brute-force 门槛是 750，v14 是 256）。
- 端到端 RL/DQN/LLM 模型在 PopGym 之类的小盘上有研究，但全尺寸 Expert 上没有公开结果能超过 CSP 系；所以 v15 走符号推理路线是对的。
- 速度方面：v15 胜局均值 Expert NF 21.6s / F 20.8s（玩家墙钟），本地 Arbiter 最快纪录仍是 v14 的 11.90s；v15 没破最快纪录，强在胜率而非 3BV/s。人类纪录仅作背景（[Kamil Murański Expert 31.133s](https://speeddemosarchive.com/Minesweeper.html)，全三档 [32.88s，2026](https://en.wikipedia.org/wiki/Minesweeper_(video_game))），计时口径完全不同，不可直接比较。

---

## 4. 对 v15 的水平评价

**主观评级（如果让我打分）**

| 维度 | 评价 |
|---|---|
| 推理正确性 / 可验证性 | ★★★★★（122/122 精确、1e-16 等价、审计可复核） |
| 工程完成度与诚实度 | ★★★★★（freeze 哈希、telemetry、截图审计、主动纠正 5 个误判胜局）；扣分项：终局识别竞态、wall-clock 非确定 |
| Expert 绝对胜率 | ★★★★☆（42% 与开源第一梯队同带，但未领先） |
| 技术新颖性 | ★★★★☆（位并行 anytime belief-space POMDP 是 unusual；概念上 JSMinesweeper 已做过小世界穷举） |
| 实测增益（相对 v14） | ★★☆☆☆（+1.5pp，p=.451，不显著；“探索版”定位诚实） |
| 速度 / 3BV/s | ★★★☆☆（Expert 21s 级；没有 3BV 目标、chord 不进 planner） |
| 神经网络/学习成分 | ★☆☆☆☆（仅 2% 猜点兜底） |
| 跨版本泛化 | ★★☆☆☆（Arbiter 专用硬编码） |

**总评：** 这是**“顶级开源 CSP 扫雷求解器 + 一个真正精确、可审计的残局 POMDP 层”**。它的价值不在于把胜率刷高（证据说没有），而在于把“最优值”变成可计算、可验证的东西；架构和证据链比大多数开源扫雷项目严格得多。科学增量是探索性的，不能称“全面刷新”。

---

## 5. 独特的改进可能性（按优先级）

| 优先级 | 方向 | 为什么值得做 / 独特性 | 预期/成本 |
|---|---|---|---|
| **P0** | **修 live 终局判定竞态**：`opened>=target_safe` 立刻判胜 → 改为二次确认（稳定帧 + 无红爆/无弹窗）；把独立截图审计内联到玩家 | 300 局里 5 局误记胜，直接影响所有结论可信度；求解器无错 | 收益=数据正确性；成本极低 |
| **P0** | **开局/首击策略优化**：按真实首击规则（只保安全 / 保证开零区 / 无保证）计算/搜索最佳首击与开局 | 文献显示“classic 41% vs modern open start 54.3%”是最大单一因素；当前 `first` 是写死的 | 可能 **+几到十几 pp**；成本低 |
| **P1** | **打破自由格组合爆炸**：free cell 是 denom 爆炸主因（611/772 >65536）；做“frontier-only + 自由格超几何汇聚”的因子化 belief、惰性世界展开、或 free 池抽象 | 把 exact planner 从 19% 覆盖推向更大范围——这是 v15 架构独有的资产 | 若成，可能大；研究级，成本高 |
| **P1** | **把精确 planner 当 teacher 蒸馏价值/策略网络**：≤8192 worlds 上它有最优值，可生成 (state→action value) 标签；训练 GNN/Transformer 泛化到 >cap 的 80% 猜点；也可做分支定界动作排序/上界 | 目前小网络只是“枚举失败兜底”，完全没用上 planner 的“正确答案” | 潜在中高；需数据/训练 |
| **P2** | **局部对称/等价动作 + 50/50、pseudo-50/50、dead tile 检测**：全局 D4 在随机盘 0 次触发，但分量级自动同构、2 格 50/50 检测会经常出现（JSMinesweeper 同类） | 精确剪枝 + tie 质量；同样是“合法且可证明” | 中；成本中 |
| **P2** | **把 progress% / secondary safety 做进“大 denom”的 near-tie 选择**：v14 的 look1/look2 全负，但那不是 JSMinesweeper 的 blended 版本 | 直接作用于 80% 未被 planner 覆盖的猜点 | 中；成本低中 |
| **P2** | **chord/flag 进 POMDP，加 3BV/s 目标**：F 模式现在只有动作层；planner 不感知 chord 宏；v12.4 pace 实盘触发 0 次 | 速度/点击效率，不影响胜率本质 | 中；成本中 |
| **P3** | **确定性预算 + memo 跨根/跨局复用 + 自适应 0.5s 分配**：wall-clock 让同种子个别胜负可变 | 研究可复现性 + 更充分用预算 | 低中 |
| **P3** | **网页多版本 harness 适配**（见下节）：把感知/动作层抽象出 adapter；动态尺寸；>512 格 | 扩展能力，不改 solver | 中 |

**“最独特”的一条**：把 exact POMDP 当成**价值 oracle（价值神谕）**——它可以告诉你某个残局的最优胜率、以及当前贪心策略的“regret”。用它来训练/校准大世界策略，是别的 CSP 求解器（没有精确多步 planner）做不到的。

---

## 6. 能不能通过 harness 识别/适配网页上不同版本的扫雷？

**短答：能，但不是“模型去识别”，而是“harness 适配”。** 决策核只吃 `(rows, cols, mines)` + `int8 grid`，与界面完全解耦；v15 现有的 `v15_engine.play_one` 就是无头 harness（直接吃 numpy grid，不依赖 Arbiter）。**真正需要重写的是感知层和动作层**，而且 `v15_player.py` 目前是 Arbiter 硬编码。

### 6.1 现状：哪些是版本无关的，哪些是 Arbiter 专用

| 层 | 现状 | 换网页版要做什么 |
|---|---|---|
| 求解核心 `sweep_solver` / `ExactBelief` / `v15_policy` / Rust DLL | `ss.set_spec(rows, cols, mines)` 可配；只读 grid | **基本不改**；>512 格需改 `MAX_CELLS=512 / CW=8 / CELL_WORDS=8`（C ABI 也要跟着改） |
| 状态提取 | `find_arbiter()` 找窗口类 `TMain` | 改成 DOM 解析或截图；rows/cols/mines 来自页面/配置 |
| 视觉 `v6_vision.classify_board` | `X0=20,Y0=126,PITCH=20`、固定调色板/BG、20px 格 | 重写或重标定：缩放、DPI、皮肤、暗色主题、动画帧都会破坏它 |
| 动作 `ArbiterIO` | Win32 鼠标、F2/数字键切档、20px 格中心 | 用 CDP `Input.dispatchMouseEvent` 或页面 JS 点击；右键/中键规则按站点；新局/切档选择器 |
| 时序/终局 | `wait_change` 稳定帧 + `exploded_board` 红像素 | 等 DOM/动画结束；用站点 game-over 状态；**先修那个 5/300 的误判竞态** |
| 首击 | 配置写死 `first`、`opening:"arbiter"` | 每个网页版首击规则不同：只保安全 / 保证开零区 / 无保证，要做规则映射 |

### 6.2 两条可行路线

**A. DOM / CDP 路线（推荐，最稳）**  
工作区已有 `cdp.mjs`、`cdp_shot.mjs` 这类 CDP 脚手架（连 `127.0.0.1:9222`）：
1. `Runtime.evaluate` 读页面状态：找格子元素，把 class/属性/文本映射成 hidden/flag/question/0..8 → 构造 grid；拿 rows/cols/mines；若页面是 canvas 则读不到 DOM，只能走 B。
2. 调 `ss.set_spec`，按 `v15_engine` 的逻辑循环调用 `logic_state` → `ExactBelief` → `choose_guess_v15`。
3. `Input.dispatchMouseEvent`（trusted 事件）点格子中心；chord 用左右同按/中键，依站点规则。
4. 等 DOM 变化稳定 → 重读 → `logic_state` 一致性校验（不通过就重读，类似 `recover_contradiction`）；终局用页面 overlay/“win”文案确认。
5. 首击按站点规则单独算；`no-guess` 模式逻辑上应接近必胜，适合先做冒烟验证。

**B. 截图 + 模板视觉路线（更通用，更难）**  
页面是 canvas 或无稳定 DOM 时：`Page.captureScreenshot` → 检测棋盘 bbox 与格子 pitch（投影/自相关）→ 每格模板匹配（hidden/flag/数字）→ 用 `logic_state` 做一致性校验。需要按皮肤/缩放标定；当前 v15 的像素常量完全不能直接用。

### 6.3 关键注意点

- **尺寸**：经典 8×8、16×16、16×30 没问题是 ≤480 格；网页的 custom 大盘（如 30×30=900）会触发 `MAX_CELLS=512` 上限，需要改 Rust 固定数组和 Python 的 `CELL_WORDS=8`；`ExactBelief` 的 `limit=400000` 和 18 个自由变量位枚举上限也可能先失败 → 走 NN 兜底（但它是按 Expert 训练的，其他尺寸未验证）。
- **规则差异**：首击保证（只保一格 / 开 3×3 零区 / 无保证）对胜率影响很大；`no-guess` 模式改变了先验（v15 假设“一致世界均匀”，不是“保证可解”的先验），但所有逻辑安全步仍正确，只是概率排序略偏。
- **自动识别版本**：在 URL/DOM 签名上做 adapter 路由是可行的（比如 detects 站点→选 adapter）；完全自动的“通用视觉识别”是另一项大工程。
- **公平/合规**：线上排行榜/“有反作弊”的站点通常禁止自动化；本机 Arbiter 是本地离线测试，不受此影响；做网页版前先确认站点规则。
- **工作量估计**：给一个具体站点写 DOM adapter 大约 1–2 天（取决于 DOM 复杂度和 chord 细节）；通用视觉 adapter 是周级。求解器本身无需重训。
- **验证**：先用 `v15_engine` 的同种子虚拟对照（可复现），再用网页版跑 50 局/档的 live 样本（95% CI 约 ±10pp，和 Arbiter 那轮一样）。

---

## 7. 证据文件与来源

**本机证据**（均在 `deliverables/Minesweep_AI_v15/`）：
- `README_v15_交付说明.md`、`FREEZE_v15.json`、`REPORT_v15_live_arbiter.md`
- `report_assets/v15_metrics.json`、`v15_equivalence.json`、`v15_verify.txt`、`v15_live_metrics.json`
- `native/src/lib.rs`（Rust 核心）、`v15_planner.py` / `v15_native.py` / `v15_policy.py` / `v15_rollout.py` / `v15_engine.py` / `v15_player.py` / `v15_eval.py`
- `v11_belief.py`（ExactBelief）、`v14_policy.py`、`v14_endgame.py`、`v13_policy.py`、`sweep_solver.py`、`v6_vision.py`
- 我统计的 denom 分布来源：`deliverables/Minesweep_AI_v14/_work/probe_expert_v14_denom_220000_220200.json`

**公开来源**（2026-12 检索；外部内容仅作数据引用）：[JSMinesweeper](https://github.com/DavidNHill/JSMinesweeper) · [nabenabe0928](https://github.com/nabenabe0928/mine-sweeper-solver) · [gamescomputersplay](https://deepwiki.com/gamescomputersplay/minesweeper-solver/2.1-solving-methods) · [henrlly](https://github.com/henrlly/minesweeper-solver) · [PAFG](https://minesweepergame.com/math/a-solver-of-single-agent-stochastic-puzzle.pdf) · [AAAI-W 2017](https://minesweepergame.com/math/exploring-efficient-strategies-for-minesweeper-2017.pdf) · [Tang et al. 1810.03151](https://ar5iv.labs.arxiv.org/html/1810.03151) · [TRIMS](https://link.springer.com/chapter/10.1007/978-3-032-18477-1_2) · [LRI slides](https://www.lri.fr/~sebag/Slides/RL_MAB_2018.pdf) · [SlopSweeper](https://github.com/mrybok/SlopSweeper) · [Wikipedia](https://en.wikipedia.org/wiki/Minesweeper_(video_game)) · [SDA](https://speeddemosarchive.com/Minesweeper.html)

如果你要，下一步我可以直接给出一个 **网页版 DOM/CDP harness 的最小原型设计**（比如选一个站点：读盘面 → 调 `v15_policy` → 点击 → 终局确认），或者把“开局优化 / free-cell 因子化”写成可跑的实验计划。