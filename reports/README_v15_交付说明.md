# SweepMind v15（探索版）：Rust 位运算 anytime belief-space planner

日期：2026-12-18（Asia/Shanghai）。基线是 v14 的虚拟离线代码与证据；本目录是 v14 的 **探索性延伸**，不替代已冻结的 v14 交付。没有重新训练神经网络，也没有改动 Arbiter 规则或提交排行榜。

> **后续更新（2026-12-18 14:05–14:49 live）**：已完成真实 Arbiter 的 v15 NF 与 F 各 3 档 × 50 局（共 300 局）。独立红爆像素审计把 5 个被记录为“胜”的爆炸负局纠正为负；更正后 NF 102/150=68.0%、F 97/150=64.67%，合计 199/300=66.33%。详见 `REPORT_v15_live_arbiter.md` 与 `report_assets/v15_live_metrics.json`。下文旧句“未做 live 复测”仅指 live 测试前。

## 0. 结论摘要

- 把 v14 的 256-world、Python 逐世界 DFS 写成了 Rust cdylib（rustc 1.100.1）的 anytime belief-space 搜索。世界是位压缩的，状态压缩为 **(一致世界子集 S, hidden-cell mask H)**；reveal/洪泛转移、观察分组、memo、分支定界、安全闭包宏动作都在 Rust 里。
- 触发条件变了：v14 的 DP 只在 **存在 pmin 平局**时进入；v15 对每个 denom ≤ cap 的“精确后验 + 非零风险”状态尝试规划器（即使 pmin 唯一）。cap 默认从 256 提到 **8192**，可配置到 16384。denom>cap 默认落回 v14 策略；可选 rollout 见下。
- **正确性**：122 个 ≤256-world 的 v14 probe 状态，v15 全部求得精确值；v14 在 0.5 s/50k 节点下只有 92 个完成，这 92 个的值与 v15 全部一致（最大绝对差 1.1e-16）；v15 多解决了 30 个。动作可在等值最优时不同（47 个状态）。
- **规模**：26 个 257–8192-world 的状态，v14 在 0.5 s 下 0 个完成、26 个超时；v15 在 0.5 s 下有 2 个证明最优，24 个 anytime 停在上界/下界 incumbent。**这不是“几千上万世界都能精确解”，而是“能安全地进入并按时返回一个 incumbent”。**
- **胜率没有显著提升**：400 个旧 v14 虚拟 Expert holdout 种子（230000–230399，未用于调 v15）上，v14 的 DP256 为 162/400=40.5%，v15 为 **168/400=42.0%**（+1.5 pp，Wilson [37.26, 46.89]，McNemar 双侧 p=0.451）。是小的正向点估计，不显著，不能称全面刷新。
- **rollout 负结果**：在 200 个开发种子（220000–220199）上，用精确后验采样 128 个世界、再求解该粒子 belief 的采样层只拿到 75/200，低于 v14 的 83/200 和 v15-anytime 的 82/200。该层保留为可选消融并**默认关闭**。
- 后续已完成真实 Arbiter 的 NF/F 各 150 局（见 2.6 节与独立 live 报告）；未做 F/chord 搜索宏动作（仍只在 NF 虚拟引擎里做安全闭包宏）；未重训网络。

## 1. 相对 v14 新增的实现

### 1.1 Rust 核心（native/src/lib.rs → native/target/release/sweep_core.dll）

- 世界用 480-bit（最大 512 格，8 个 u64）位集表示；所有候选世界再转置成“每格在哪些世界里是雷”的 bitset，用它一次 popcount 得到每个动作的 P(safe)，避免逐世界 Python 循环。
- **状态** = (S, H)：S 是一致世界索引的 bitset；H 是尚未翻开的格 bitset。**线索数值不重复进状态 key**：S 已经编码了所有观察历史；生成子状态时，非零 clue 按 clue 值分组，0 洪泛按“新 hidden mask + 新揭开格上的 clue 字节向量”分组，所以不会把不同观察错并。等价的 (S,H) 由 HashMap memo 共享。
- 洪泛 reveal 完全在位集上做队列 BFS，不调用 Python、也不复制 grid。
- 根上按 P(safe) 从大到小尝试动作；上界就是 P(safe)，一旦不可能超过当前最好值即剪枝。value/eval_action 的 memo 是精确的（不缓存被中止的状态）。
- **安全闭包宏**：若某些 hidden 格在所有 S 世界中都安全（P(mine)=0），把当次全部此类格作为一个宏应用；按世界的最终 hidden mask 和新线索字节分组后递归。v14 是逐安全格、逐世界地走；v15 宏把“本轮必然安全点击”压成一次转移。不是 chord 宏。
- **对称性商**：仅当 hidden 掩码和世界集合都被某个网格对称（D4 的 7 个非恒等变换；矩形用 4 个中的非恒等）保持时，才跳过轨道中非最小索引的动作。对称性检查失败时不做任何启发式动作去重。实现是精确的，带 Rust 单测；**在 122 个随机 Expert probe 上 symmetry_pruned=0**，所以不宣称它带来了可测加速。
- **anytime**：
  - 每个**完整评估**的 root 动作值是一个可认证的“如果选它并继续最优玩”的胜率下界；预算内每完成一个动作就更新 incumbent。
  - 若在某个动作中途用完预算，已经算完的观察分支的加权和也是下界（未完成分支贡献 ≥0）；返回值用 value_is_lb 标记。部分早期中止的下界可能是 0。
  - 根动作顺序优先 P(safe) 高、同概率按 hidden 邻格度、再按行序；若预算在第一个分支就断，返回的最高安全动作相当于即时 p 的保守兜底。
  - status：0=搜索完成（exact=1，证明 root 最优），1=预算/节点中止并返回 incumbent，2/3/4=输入错误/无动作。aborted=1 表示中止。

### 1.2 新的 v15_policy 接入

- cfg_v15_*.json 默认：anytime_dp=true, anytime_worlds_cap=8192, anytime_time=0.5, anytime_nodes=100000, anytime_rollout=false, anytime_commit_budget_incumbent=true。
- v14 的 endgame_dp 关闭（不与旧 Python 重复跑）；v15 用 anytime_dp。v15 的 _run_anytime 只在 denom<=cap 时调用；如果 Rust 抛异常或没返回动作，choose_guess_v15 透明调用 v14 的完整 tie/lookahead 策略。
- anytime_commit_budget_incumbent=false 时，非 exact 的调用不提交，直接回退 v14 策略（这是保守消融）。默认 true，即真正的 anytime incumbent 提交。
- telemetry：planner_calls/exact/budget/time/rollout_* 已写入 v15_engine/v15_eval 结果，dp_used 仍沿用 v14 的字段含义。

### 1.3 精确后验采样 rollout（可选，默认关）

v15_rollout.py 从 ExactBelief 的精确后验按总雷数分量的卷积权重抽 K 个完整一致世界。原 sample_worlds 每样本调用 rng.choice(..., replace=False)，128 样本约需 0.1–0.7 s；实现了 fast_sample_worlds（按剩余雷数对分量计数分组、向量化 unpackbits 散布、free 格用随机 key+argpartition）把时间降到约 0.02–0.04 s / 128，并验证每样本总雷数=99、边际抽样误差合理。

把这 K 个采样世界作为粒子 belief 交给同一个 Rust 求解器，得到采样有限 POMDP 的动作与值。**这不是 UCT POMCP 树**，是“精确后验采样 + 粒子 belief 求解”的 sample-average rollout/one-step value estimate。为保证不因采样误差冒更高真实风险，默认只接受 belief.probs[a] <= pmin + rollout_risk_tol (0.0) 的动作；否则落回 v14。200 个开发种子、K=128、0.2 s、30k 节点：见下表的负结果。启用方式：cfg_v15_expert_rollout.json。

## 2. 验证与基准

### 2.1 小世界值等价（validate_v15.py → report_assets/v15_equivalence.json）

从 v14 probe 的 788 个 guess states 中取 0<denom<=256，重新构造 ExactBelief，在同一状态上跑 v14 EndgameSolver（0.5 s/50k nodes）和 v15（5 s/300k nodes，仅验证预算）。

| 项目 | 数值 |
|---|---:|
| 状态数 | 122 |
| v14 精确完成 | 92 |
| v14 超时 | 30 |
| v15 精确完成 | **122 / 122** |
| 共同完成的状态里值误差为 0 | **92 / 92**（最大绝对差 1.1e-16） |
| 等值但动作不同（value tie） | 47 |
| 安全闭包宏总数 | 66,473 |
| 对称性剪枝总数 | 0（随机盘面没有全局对称） |

Rust 单测 2 个也通过（1×2/1×3 的精确值；1×3 对称 world set 能识别镜像轨道）。

### 2.2 257–8192 世界状态压力测试（_work/bench_v14_v15_den257_8192.json）

从 220000–220199 probe 的 26 个状态（denom 280–6600），时间上限 0.5 s；v14 节点 50k，v15 节点 100k。完全相同的原始状态、原始 v14 Python 入口、v15 Rust 入口。

| | v14 Python DP | v15 Rust |
|---|---:|---:|
| 证明 root 最优 | 0 | **2**（den 280、294） |
| 预算内返回 incumbent | 0 | **24** |
| 超时（无返回） | 26 | 0 |
| 原生搜索时间中位数 | — | 500 ms（预算耗尽） |
| 含世界枚举/打包的总实际耗时中位数 | 0.52 s | 0.516 s（原生之外中位 15.5 ms） |

世界枚举仍复用 v14 的 component enumerator（在 4k–8k 状态约 6–17 ms）；原来的逐 mask Python 位循环打包已改为 to_bytes + unpackbits + packbits 向量化，打包从 0.4–0.8 s 降到 0.02–0.04 s。另有 7 个 9968–15304-world 状态在 cap=16384、0.5 s 下测试：**0 个精确、7 个预算内返回 incumbent**，总实际耗时中位 0.627 s（_work/bench_v15_den8192_16384.json）。这再次说明“进入几千上万世界”与“在 0.5 s 内精确解完”是两件事。

### 2.3 200 个开发种子的消融（Expert，220000–220199；这些样本用于选默认臂，不是最终 holdout）

| 臂 | 胜 /200 | 胜率 | 备注 |
|---|---:|---:|---|
| v14 DP256（官方虚拟配置） | 83 | 41.5% | 基线 |
| v15 anytime（commit budget incumbent；无 rollout） | 82 | 41.0% | 默认；116 calls，exact 90，budget 26 |
| v15 commit-exact-only（非 exact 时回退 v14） | 80 | 40.0% | 93 次 exact accepted；拒绝 budget incumbent |
| v15 anytime + rollout K=128 | 75 | 37.5% | 566 calls（461 rollout，409 sampled exact，52 sampled budget） |

后两行和 rollout 是负结果，未用来替换默认。

### 2.4 400 个旧 v14 虚拟 Expert holdout（230000–230399；v15 未用于调参）

v15 运行：cfg_v15_expert_anytime.json（无 rollout、commit budget incumbent、cap8192、0.5s、100k nodes），最终 clean 运行结果 _work/eval15_anytime_exp_230000_230400_clean.json；v14 基线为 ../Minesweep_AI_v14/_work/eval_expert_dp256_230000_230400.json。

| | v14 DP256 | v15 anytime |
|---|---:|---:|
| 胜 /400 | 162 | **168** |
| 胜率 | 40.5% | **42.0%** |
| Wilson 95% | [35.80%, 45.38%] | [37.26%, 46.89%] |
| 规划器调用 | — | 255（exact 201，budget 54） |
| 规划器原生耗时 / 400 局 | — | 34.23 s |
| fallback 次数 | — | 31 |
| 配对 | 共同胜 143，v15-only 25，v14-only 19 | McNemar 双侧 **p=0.451** |

**结论：+6 胜（+1.5pp）是描述性小正向，不显著。** 这些种子是 v14 时期就存在的虚拟 holdout，不是新的 live 随机盘；所以也不做跨代/临床式宣称。

### 2.5 其他 smoke

最终 beginner/intermediate 配置各只跑了 10 局（240000–240009、242000–242009）：初级 7/10、中级 8/10，无 error；这些局没有满足 cap 的规划器调用，只是接入/配置冒烟，不用于性能结论（_work/smoke15_beg_*、_work/smoke15_int_*）。

### 2.6 后续真实 Arbiter 复测（NF/F 各 150 局）

真实 Minesweeper Arbiter、v15 默认 anytime 配置（cap8192、0.5 s、100k nodes、rollout=false、commit budget incumbent），NF 与 F（flag_mode+chord_enabled）各 3 档 × 50 局。

| 模式 | 初级 | 中级 | 高级 | 合计 |
|---|---:|---:|---:|---:|
| NF（更正后） | 41/50 82.0% | 40/50 80.0% | 21/50 42.0% | **102/150 68.0%** |
| F 旗+chord（更正后） | 44/50 88.0% | 36/50 72.0% | 17/50 34.0% | **97/150 64.67%** |
| NF+F | — | — | — | **199/300 66.33%** (Wilson [60.81, 71.44]) |

玩家事件把其中 5 局（NF 中级 13、30；NF 高级 34、39；F 高级 39）记录为胜，但独立截图逐格红爆检测（redmax 207–213，且 opened=255/479/381 等）证实是踩雷后动画帧误判。更正后全部 0 error、0 fatal、0 transient，300 张 PNG 有效；完整审计见 REPORT_v15_live_arbiter.md。该 live 结果与 v14 旧样本（不同随机盘）只可描述性比较，无显著提升结论，也没有刷新最快 High Score。

## 3. 已知限制 / 没有做什么

1. **不是完整 POMCP**：采样层是粒子 belief 上解一个有限 POMDP（sample-average approximation），没有 UCT 树、粒子退化处理或信念树重采样。200 个种子上是负结果，默认关闭。
2. **对称性实现正确但实战没触发**：random Expert 盘面很少同时保持 hidden 与 world set 的全局对称；没有把局部对称/等价动作做启发式合并，以免破坏精确性。
3. **世界枚举仍是 Python**；位打包和搜索在 Rust。cap=8192 时还要先由 v14 的 exact enumerator 生成世界，denom>8192 走 v14 回退（或可选 rollout）。
4. **宏动作只做了安全闭包**。F 模式的 chord 宏没有实现：v14_engine 是无旗 NF 虚拟引擎，未模拟 flag/chord 动作层。
5. **live 证据（后续补充）**：NF 102/150=68.0%、F 97/150=64.67%，合计 199/300；是不同随机盘上的新样本，不能与 v14 旧样本作因果比较。独立截图审计纠正了 5 个被记录为胜的红爆负局。没有刷新最快 High Score。
6. 时间上限是实际耗时约束，会在慢机器/并发时产生不同的节点展开和中止 incumbent；两次同种子 400 局均为 168 胜，但个别胜负可因实际耗时预算改变。
7. 数值稳定性：f64，比较 epsilon 1e-12；递归深度受最多格数（512）限制。

## 4. 主要文件

- native/src/lib.rs、native/Cargo.toml — Rust solver 核心；native/target/release/sweep_core.dll — 已构建的 cdylib；native/Cargo.lock 已写入。
- v15_native.py — ctypes 桥（结构字段与 Rust 对齐，版本 15001）。
- v15_planner.py — 世界枚举/向量化打包、AnytimeEndgamePlanner、solve_exact。
- v15_rollout.py — fast_sample_worlds、posterior_sample_solve。
- v15_policy.py — choose_guess_v15 + v14 transparent fallback。
- v15_engine.py / v15_eval.py / v15_player.py — v15 离线评测与 telemetry 接入。
- cfg_v15_{beginner,intermediate,expert}.json — 默认配置；cfg_v15_expert_anytime.json、cfg_v15_expert_commit_exact.json、cfg_v15_expert_rollout.json — 消融臂。
- validate_v15.py、verify_v15.py、build_v15_metrics.py — 验证/汇总脚本。
- report_assets/v15_metrics.json、v15_equivalence.json、v15_verify.txt — 汇总证据。
- _work/eval15_*、_work/bench_* — 原始结果 JSON。

## 5. 复现

    # 工作目录 = 工作区根；Rust 用本机下载到 .toolchains 的便携工具链
    $env:RUSTUP_HOME = (Join-Path $PWD '.toolchains/rustup')
    $env:CARGO_HOME = (Join-Path $PWD '.toolchains/cargo')
    $env:PATH = (Join-Path $env:CARGO_HOME 'bin') + ';' + $env:PATH
    Set-Location deliverables/Minesweep_AI_v15/native
    cargo test --release
    cargo build --release
    Set-Location ..
    python validate_v15.py
    python verify_v15.py
    python build_v15_metrics.py
    # 400-seed holdout（约 2.7 分钟，8 并发）
    python v15_eval.py --seeds 230000 230400 --config cfg_v15_expert_anytime.json --workers 8 --out _work/repro_v15_400.json
    # 200-seed 开发消融例（rollout）
    python v15_eval.py --seeds 220000 220200 --config cfg_v15_expert_rollout.json --workers 8 --out _work/repro_v15_rollout_200.json

Rust 工具链是本轮从 https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe 下载的 rustup 1.100.1（SHA-256 0DC87B...876B），用 --default-host x86_64-pc-windows-gnu --profile minimal 安装到工作区的 .toolchains/；rustc 1.100.1 / cargo 1.100.1 / LLVM 23.1.5。最终 sweep_core.dll SHA-256 在 report_assets/v15_metrics.json → toolchain 中。

## 6. 下一步优先级

1. 把世界枚举/打包完全移进 Rust，省掉 v14 Python 的 first-phase（当前 16 ms 中位，但 cap 大时仍线性）；
2. 有效的等价动作压缩应来自局部对称/等价生成，而非随机盘的全局 D4；
3. 把安全闭包宏扩展到 F/chord 宏，并在 live F 模式复测；
4. rollout 要么做真正的 POMCP + 粒子滤波/重采样 + 置信上界，要么保留为负结果；不要把当前采样平均近似吹成 POMCP；
5. 更大的独立虚拟/真实样本，验证 v15 的 +6 是否可复制。