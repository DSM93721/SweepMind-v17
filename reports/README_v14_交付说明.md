# SweepMind v14：F/NF 双模式、精确残局规划与 Arbiter 三档复测

日期：2026-12-18（Asia/Shanghai）。工作目录：`deliverables/Minesweep_AI_v14`。
评测程序：Minesweeper Arbiter 0.52.3，桌面 live 安装 `<DESKTOP>\arbiter`（未修改规则、内存或作弊开关）。

## 0. 结论摘要

v14 = **继承 v13 的精确后验主路 + 新增小世界精确 POMDP 残局规划（`v14_endgame.py`）+ 新增合法 F（右旗/中键 chord）与 NF（无旗）双模式动作层**。没有重训旧神经网络，也没有更改 Arbiter 规则。

- **真实 NF 官方复测**（冻结配置，全新三档各 100 局）：初级 81/100、中级 86/100、高级 31/100，合计 **198/300 = 66.0%**（Wilson 95% [60.47, 71.13]），0 error。
- **真实 F 模式官方验证**（全新各 20 局；右旗 + chord）：初级 16/20、中级 15/20、高级 8/20，合计 **39/60 = 65.0%**（Wilson 95% [52.36, 75.83]），0 error。F 模式的 39 个官方胜局（加上 v14 开发期 3 个 smoke 胜局）对应桌面上 42 个互不重名的 `*_FL_*.avf` 回放（v14 前为 0 个）；共右击 1,789 次、中键 chord 2,813 次、覆盖 4,967 个目标格。
- **刷新了什么**：① 中级新 100 局点估计 **86.0%** 是 v12.3(82%)/v13(78%) 同口径 100 局中的新高；② Arbiter 本机最高记录里，高级最快时间 **12.90 → 11.90 s**（3BV148/3BVs12.43，官方高级第 98 局，玩家实际耗时 12.866 s）；③ 首次给出可复现的真实 **F/NF 双模式**评测。
- **没有刷新什么**：v14 的初级 81%（v13 84%）和高级 31%（v13 40%）低于上一代不同随机盘的 100 局点估计，三档合计 66.0% 低于 v13 的 67.33%；所以**不能声称三档全线刷新胜率**。初级/中级最快时间、三档最高 3BV/s 的本地记录未破。Wilson 区间全部重叠，历史/本轮是不同随机盘，不作跨轮因果推断。
- **新残局规划的净效应很小**：在 2,400 个未见虚拟种子上，三档合计 1,729→1,735 胜（+0.25pp，McNemar 双侧 p=0.286）；不是“大突破”。它的价值是提供了一个理论上在可枚举残局内最优、可审计的多步决策层；是否带来临床上稳健的小增益仍需更大样本。
- **审计**：`verify_v14.py` **PASS**。360 局（300 NF + 60 F）结构/平局不变量/像素终局分类全过；hash 匹配 22 个冻结文件；0 error/fatal/transient；非 DP 精确猜点 **678/678** `pchosen==pmin`；77 次 DP 决策中 3 次主动选了 `pchosen>pmin`（由精确终局胜率最优化决定）。

## 1. 本版新模型

### 1.1 继承底（未修改）

`v14_player.py` 以 `v13_player.py` 为底，仍用像素读屏、解逻辑闭包 `logic_state`、`ExactBelief` 按约束连通分量完全枚举 + 总雷数卷积的精确边际、v13 的角点首击与 tie 规则、1 s 快解 → 校准直觉/升级路径、Win32 左键。三档 config 的 `first` 仍是初 `(7,7)`、中 `(15,15)`、高 `(0,29)`；policy 仍是初 `tie_zexact`、中/高 `baseline`；未改神经网络权重。

### 1.2 新增：小世界精确 POMDP 残局规划（`v14_endgame.py`）

- **触发**：在本来要猜的精确状态，若 `ExactBelief.denom ≤ 256`（一致雷图世界 ≤256 个），先尝试残局 DP；预算 `time_limit=0.5 s`, `node_limit=50000`，超时/异常/超节点即**透明回退** v13 的 exactly-pmin 路径，所以不会比原路径更脆弱。
- **世界**：`enumerate_world_masks` 从 `ExactBelief` 各分量的赋值 + 自由格组合枚举完整一致雷图；`proven` 雷写入每个世界（沿用 v12.1 的 proven 修正），并校验世界数等于 `denom`。
- **Bellman 递推**：状态是（一致世界集合 S，已见像素盘面 g）。对每个候选隐藏格 a 点击，若世界在该格有雷则贡献 0（负）；安全世界按点击后观测分组：非零线索只把 a 写成数字，零线索用 `reveal` 模拟实际洪泛开格；`V(S,g)=max_a (1/|S|)·Σ_{观测 o} |S_o|·V(S_o,g_o)`。若全安全格已开则 V=1。记忆化 + 节点/时间上限。
- **输出**：`solve()` 返回最优首格 action 与最优胜率 `dp_value`；`v14_policy.choose_guess_v14` 用它替换当前猜测，随后照常点击并重读屏幕。决策只依赖可见盘面和精确后验采样得到的“可能世界”，不读实际雷图。
- 在真实事件里每次 DP 决策记录 `dp_used, dp_value, dp_nodes`；官方 360 局中 `dp_used=77`（NF 64 + FL 13），`dp_games=65`。

### 1.3 新增：合法 F（Flag + Chord）动作层（`v14_player.py`）

- `flag_mode=true` 时，每次 `logic_state` 得到 `proven` 雷集合后，对尚为未知的 proven 雷发真实 **Win32 右键**，记 `flag_wave`；同一格只旗一次。F 模式绝不对未证明的格插旗。
- 当某个已翻开数字 `v>0` 的隐藏邻格中有 `v` 个已旗雷（全部 proven 真雷）时，该数字满足 chord 条件；对所有这些数字发 **中键 chord**（Arbiter 文档定义的合法双击/和弦操作），记 `chord_wave`。剩余安全格仍可走原有的 `exact_safe_wave` 左键。
- 不把旗反写进 `logic_state` 的输入；`proven` 仍由同一盘面约束推导。旗在屏幕分类器里仍为 hidden，所以原有决策/读屏路径完全不变。F 只改变动作层，不改概率模型。
- NF 模式不右击/chord：官方 NF 的 `right_clicks=0, chord_clicks=0`。F 官方 39 个胜局都落过旗（38/39 用过 chord），并生成 `*_FL_*.avf`；其中 12 局（均为败局）在证明出第一个雷前就结束，因而未落旗。

### 1.4 被否定、未进入 final 的平局/前瞻研究（同一 200 个 Expert 种子 220000–220199）

基线 v13 路径 83/200。完成并保存的 9 个 tie/lookahead 候选全部比基线差且不显著：`free_zexact` 82、`frontier_zexact` 82、`free_lowdeg` 81、`free_highdeg` 81、`frontier_lowdeg` 80、`frontier_highdeg` 78、`frontier_entropy` 77、`look2(zero=1)` 77、`look2(zero=0)` 77。v13 的原始 tie 路由保留。所有原始 JSON 在 `_work/eval_expert_*_220000_220200.json`，汇总在 `report_assets/v14_metrics.json → virtual_holdouts.negative_tie_ablations_expert_220k`。

## 2. 独立种子虚拟验证（离线、同规则、仅选最优动作做 paired 对照）

| 档位 / 种子 | 局数 | baseline | +残局 DP | Δ | McNemar 双侧 p |
|---|---:|---:|---:|---:|---:|
| 初级 240000–240999 | 1000 | 785 (78.5%) | 784 (78.4%) | −0.10pp | 1.000 |
| 中级 242000–242999 | 1000 | 784 (78.4%) | 789 (78.9%) | +0.50pp | 0.227 |
| 高级 230000–230399 | 400 | 160 (40.0%) | 162 (40.5%) | +0.50pp | 0.688 |
| **合计（描述性）** | **2400** | **1729 (72.04%)** | **1735 (72.29%)** | **+0.25pp** | **0.286** |

这是三个独立难度臂的合并描述，不是显著因果；同难度内 pair。`report_assets/v14_metrics.json → virtual_holdouts` 有每臂 plus/minus 与 Wilson 等。可见新 DP 是**小而正向**，远非大跃升，也不能用来事后挑档。

## 3. 真实 Arbiter 官方 NF 结果（2026-12-18 12:18–12:48，各 100 局全新盘面）

| 档位 | 胜/负/error | 胜率 | Wilson 95% | 胜局均值 s | 最快胜局 s | DP 次数 | 直觉/回退 | risky |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 初级 8×8/10 | 81/19/0 | **81.0%** | [72.22, 87.49] | 1.733 | 0.742 | 13 | 0 | 145 |
| 中级 16×16/40 | 86/14/0 | **86.0%** | [77.86, 91.47] | 6.318 | 4.322 | 21 | 1 | 168 |
| 高级 16×30/99 | 31/69/0 | **31.0%** | [22.78, 40.63] | 18.802 | 12.866 | 30 | 0 | 314 |
| **合计** | **198/102/0** | **66.0%** | **[60.47, 71.13]** | — | — | **64** | **1** | **627** |

- 共 5,057 动作、22,907 次左键；0 error/fatal/transient；626 次精确猜点，其中 64 次由 DP 决策，非 DP 精确猜点 562 次全部 exact `pchosen==pmin`。DP 中 2 次选了即时风险略高于 pmin 的格（初级局1、高级局23）；其余 62 次取 pmin。
- 中级 86.0% 高于 v12.3/v13 的同口径 100 局点估计，但属**本次新样本**（不是相同盘面对照），Wilson 区间与旧值重叠，不能作显著因果宣称；初级 81.0%、高级 31.0% 没有刷新历史点估计。
- 这轮 NF 的 1 次 `latent_intuition`（校准直觉）发生在中级第59局并最终胜；没有发生结构 error。旧神经网络只在精确求解没在预算内完成时被调用，不是本次胜率的主体。

### 3.1 Arbiter 本地 High Score（真实游戏计时，不是玩家实际耗时或世界纪录）

| 档位 | 最快 前→后 | 最高 3BV/s 前→后 |
|---|---:|---:|
| 初级 | 0.16 → 0.16 s | 25.30 → 25.30 |
| 中级 | 2.90 → 2.90 s | 17.34 → 17.34 |
| 高级 | **12.90 → 11.90 s** | 13.36 → 13.36（未破） |

`HI-SCORE Exp_11.90_3BV=148_3BVs=12.43_Anonymous.avf` 来自 `official_v14_nf_expert` 第 98 局（玩家实际耗时 12.866 s，`official_v14_nf_expert/games/expert_98_win.png`）。v14 共新增 25 个 HI-SCORE 条目，无删除；完整文件名→时间/对局映射在 `report_assets/v14_record_changes.json`。快照：`_arbiter_before_v14/`（v13 期末后）→ `_arbiter_after_v14/`。0.16/2.90 的旧记录和最高 3BV/s 未破。

## 4. 真实 Arbiter 官方 F 模式验证（2026-12-18 12:49–12:56，各 20 局全新盘面）

| 档位 | 胜/负/error | 胜率 | Wilson 95% | 胜局均值 s | 最快胜局 s | Flags (右键) | Chords (中键) / targets | DP |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 初级 | 16/4/0 | **80.0%** | [58.40, 91.93] | 1.860 | 1.036 | 157 | 263 / 425 | 4 |
| 中级 | 15/5/0 | **75.0%** | [53.13, 88.81] | 5.796 | 4.671 | 623 | 1,120 / 1,981 | 3 |
| 高级 | 8/12/0 | **40.0%** | [21.88, 61.34] | 23.517 | 16.925 | 1,009 | 1,430 / 2,561 | 6 |
| **合计** | **39/21/0** | **65.0%** | **[52.36, 75.83]** | — | — | **1,789** | **2,813 / 4,967** | **13** |

- 60 局均无 error；actions=1,563，其中 `flag_wave` 590 次、`chord_wave` 608 次、`guess` 129 次、`exact_safe_wave` 174 次、`opening` 60 次、`latent_intuition` 2 次；`intuition_actions=2`（均在高级，1 局内2次，最终负；小样本）。
- 实际 F 动作是“先证雷→右键插旗→对已满足数字中键 chord”；39/39 官方胜局都落过旗（少量败局在证明雷之前就踩死，未插旗）。F 的 60 局另有 13 次 DP 决策，1 次选 pchosen>pmin。
- 这是 F/NF 的**首次独立真实可行性验证**；F 的 20 局/档样本很小，不能把 80/75/40 当作稳定胜率，也不宣称 F 比 NF 更快（F 多了右键/chord 的开销，均值没有低于 NF；没有同盘配对）。

## 5. “刷新”边界（请不要误读）

1. **刷新/新增**：中级 100 局点估计 86% 新高（相较 v12.3 82、v13 78 的同类样本，非显著）；高级真实最快本地记录 12.90→11.90 s；首次真实 F/NF 双模式；更多独立种子的 DP 对照。
2. **没有刷新**：初级 81<84、高级31<40、三档总66<67.33（v13 历史点估计）；初级/中级最快时间和三档最高 3BV/s 本地记录未变；DP 虚拟净增益 +6/2400 不显著。
3. **所以 v14 不宣称“整体刷新全部胜率”。** 它交付的是一个新残局规划层、可复现的 F/NF 双模式工程、以及 360 局新真实证据；部分点估计下降与不同的随机盘一致，不能证明模型退步，也不能证明全面进步。

## 6. 复现

以下在 `deliverables/Minesweep_AI_v14` 下运行；Python 用 DSH 自带（见 `_work` 日志）：

```powershell
$py='<DSH>\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
# 同种子虚拟对照（新种子；baseline vs +DP）
& $py v14_eval.py --seeds 240000 241000 --config cfg_v14_beginner.json --workers 8 --out _work/recheck_beg_base.json
& $py v14_eval.py --seeds 240000 241000 --config cfg_v14_dp_beginner.json --workers 8 --out _work/recheck_beg_dp.json
& $py v14_eval.py --seeds 242000 243000 --config cfg_v14_intermediate.json --workers 8 --out _work/recheck_int_base.json
& $py v14_eval.py --seeds 242000 243000 --config cfg_v14_dp_intermediate.json --workers 8 --out _work/recheck_int_dp.json
& $py v14_eval.py --seeds 230000 230400 --config cfg_v14_expert.json --workers 8 --out _work/recheck_exp_base.json
& $py v14_eval.py --seeds 230000 230400 --config cfg_v14_expert_dp256.json --workers 8 --out _work/recheck_exp_dp.json
# 真实 Arbiter：需要窗口在前台/桌面未锁；每次都是新随机盘，不能复现相同胜负
& $py -u v14_player.py --run-dir official_v14_nf_beginner --config cfg_v14_official_beginner.json --plan beginner:100
& $py -u v14_player.py --run-dir official_v14_nf_intermediate --config cfg_v14_official_intermediate.json --plan intermediate:100
& $py -u v14_player.py --run-dir official_v14_nf_expert --config cfg_v14_official_expert.json --plan expert:100
& $py -u v14_player.py --run-dir official_v14_flag_beginner --config cfg_v14_official_flag_beginner.json --plan beginner:20
& $py -u v14_player.py --run-dir official_v14_flag_intermediate --config cfg_v14_official_flag_intermediate.json --plan intermediate:20
& $py -u v14_player.py --run-dir official_v14_flag_expert --config cfg_v14_official_flag_expert.json --plan expert:20
& $py finalize_v14_records.py; & $py build_v14_metrics.py; & $py verify_v14.py
```

说明：复现真实 run 的 `--run-dir` 若已存在会追加 events，不会覆盖旧目录；要重做请用新目录。执行真实 run 前请确保没有别的后台鼠标动作。`FREEZE_v14.json` 是本次交付文件 SHA-256 清单——**它是在官方 NF run 已启动后汇总的，不是独立时间戳预注册**；配置文件 mtime 早于 run start，`verify_v14.py` 另核对 `status.params == config` 与 22 个 hash。

## 7. 文件、口径与限制

- 模型代码：`v14_player.py`（F/NF 玩家与 telemetry）、`v14_policy.py`（DP 接入口 + tie 候选）、`v14_endgame.py`（POMDP）、`v14_engine.py` / `v14_eval.py`（离线验证）。
- 冻结配置：`cfg_v14_official_{beginner,intermediate,expert}.json`（NF）、`cfg_v14_official_flag_*.json`（F）。`cfg_v14_expert_dp256.json` / `cfg_v14_dp_*.json` 是虚拟消融配置；历史 `cfg_v13_*.json` 原样保留。
- 官方原始证据：`official_v14_{nf,flag}_{beginner,intermediate,expert}/`（events.jsonl / status.json / games/*.png）。`_work/smoke_v14_*`、`pilot_*` 均不是官方成绩。
- 汇总：`report_assets/v14_metrics.json`、`report_assets/verify_v14.txt`、`report_assets/v14_record_changes.json`；历史资料：`HISTORY_INVENTORY_v14.md`、`report_assets/history_model_inventory.json`、`report_assets/whole_user_search*.{csv,json}`。
- 计算口径：真实 win rate = wins/(wins+losses)；Wilson 95% 区间；玩家实际耗时含读屏/等待，不等于 Arbiter 内部计时；High Score 由 Arbiter 自写、评测仅读快照。所有本地记录是自动玩家的本机记录，不是世界纪录，未提交任何排行榜。
- 360 个官方局、237 张胜局图的像素审计：234 张用原分类器直接通过，1 张用已记录的 auto-flag normalisation 通过，2 张用下面的放宽调色板后通过。FL 初级第6、8局终局 PNG 的绿/红数字因 FL 终局渲染的轻微色偏被原阈值读错，只对这两张用同算法放宽 palette 距离至 8000 重读，opened 仍=54 且 logic_state 一致。`verify_v14.py` 单独报告 `plus relaxed_palette 2`，没有掩盖。
- 局限：真实局数有限（NF 100/档；F 20/档）、跨代不是同盘；DP 只在 ≤256 world 的有效残局触发且受 0.5s/50k nodes 预算，无 DP 时沿用 v13；没有重训神经网络；F/NF 动作层没有同盘优劣比较。下一步：更大独立真实样本、把残局 DP 用到更多可枚举状态/优化枚举、并用同盘 A/B 验证 F/NF 的点击效率。

## 8. 历史盘点一句话

本机之前所有扫雷开发资料在工作区 `deliverables/Minesweep_AI_project`、`Minesweep_AI_v3`…`v13`；去重后只有 6 个训练模型（SweepNet v1/v2/v2a/v3 + 2 个 IntuitionCalibrator），v11 之后核心是解析精确后验；所有历史和 live Arbiter 评测记录均已登记，未发现工作区外其他扫雷模型。详见 `HISTORY_INVENTORY_v14.md`。
