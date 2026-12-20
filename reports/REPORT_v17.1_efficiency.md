# SweepMind v17.1 效率/竞速优化 — 开发与结论报告

日期：2026-12-20 ｜ 范围：只动确定性动作层，不碰胜率主线（胜率严格不变，已验证）

## 0. 总结

把 DavidNHill/JSMinesweeper 的 `EfficiencyHelper` 两个思想（flag-then-chord 效率 + zero-first NF 排序）移植进 SweepMind v17.1，做成**可选** `efficiency_mode`（默认关闭，不动冻结版）。
**每盘总鼠标动作数比当前 NF 少约 15%、比当前 F 少约 37%，胜率严格不变（结构等价 + 确定性 0 分歧验证）。**
但**实际耗时速度未被证明提升**——自动化玩家真正的瓶颈是求解器算力（ExactBelief/planner），点击/动作数在实际耗时里占比极小，且 flag+chord 会多出 wave（每 wave 付一次稳定等待）。

## 1. 借了什么（来源已保留）

- 参考源码已拉取到 `efficiency_work/ref_davidnhill/`：`EfficiencyHelper.java`、`PlayStyle.java`、`RecursiveSafetyEvaluator.java`、`ChordLocation.java`（MIT，DavidNHill/JSMinesweeper）。
- 只借了两个**确定性**思想（不碰 DavidNHill 的 50/50、secondary-safety、probable-mine 等会动胜率的机制）：
  1. **flag-then-chord**（`EfficiencyHelper.process`）：一个数字若已证全其雷，chord 能一次翻开所有安全邻格；当它翻开的 safe 格 ≥2 时值得 chord，否则直接左键更省。
  2. **zero-first NF 排序**（`processImprovedNF` 的简化）：先点「确定的零」让其洪泛免费翻开邻格，达到精确 3BV 点击数。

## 2. 为什么胜率严格不变（关键正确性）

确定性阶段只碰「可证安全」格（`safe`）和「可证雷」（`proven`），二者由 `logic_state` 从盘面唯一决定，与动作编码（click / flag+chord）无关。
所以每次猜点前的盘面完全相同 → 猜点完全相同 → 胜率完全相同。
**验证**：60 盘固定 limit、无实际耗时 deadline 的确定性重放，nf = f = f_eff = 24/60，两两分歧 0 盘。
（此前 200 盘里 nf 74 vs f 73 的 1 盘差异，确认是 ExactBelief 实际耗时 deadline 的计时抖动，不是 bug。）

## 3. 数据

### 3.1 200 盘 expert_rand_safe（同语料，实际耗时 deadline 风险策略）

| 模式 | 总动作/盘 | 相对 nf | 胜率 |
|---|---:|---:|---:|
| nf（主基线：当前 NF） | 129.4 | — | 74/200 (37.0%) |
| nf_3bv（零区优先 NF） | 128.4 | −0.8% | 74/200 |
| f（对照：当前全插旗+全 chord） | 170.8 | +32% | 73/200 (36.5%) |
| **f_eff（效率移植）** | **107.8** | **−16.7%** | 73/200 (36.5%) |

注：3BV/盘 = 172.7。f_eff 107.8 < 3BV，因为 chord 一次翻多格，总动作数可低于纯左键的 3BV 下界。

### 3.2 100 盘确定性（动作 + wave 数，固定 limit 无实际耗时）

| 模式 | 动作/盘 | wave/盘 | 胜率 |
|---|---:|---:|---:|
| nf（主基线） | 123.1 | 38.7 | 37/100 |
| f_eff（贪心 chord） | 104.1 | 81.7 | 37/100 |
| f_eff_batched（批量 chord） | 108.7 | 63.2 | 37/100 |

### 3.3 端到端 worker 验证（5 盘，走 bench.py 同款模拟器）

f_eff 通过完整管线正常产出 `flag_wave / chord_wave / logic_wave / exact_safe_wave / guess`，胜负正确（2 负 3 胜）。

## 4. 自我优化：适配 SweepMind 的 wave 协议（f_eff_batched）

DavidNHill 的 `process()` 每次只 chord 一个数字（贪心），对 SweepMind 的「每 wave 付一次 quiet-settle」玩家不利。
新增 `f_eff_batched`：把互不重叠的有益 chord 合并成一次 flag_wave + 一次 chord_wave，
wave 从 81.7 降到 63.2（−23%），动作数仅从 104.1 微增到 108.7（+4%），仍比 nf 少 11.7%。

## 5. 适用范围与注意点

1. **效率（动作/点击数）是实打实的改善**：f_eff −15%、f_eff_batched −12%（相对 NF），当前 F 是 −32% 的反面教材。
2. **胜率零风险**：结构等价 + 确定性 0 分歧。
3. **但「竞速 = 实际耗时时间」未被证明更快**：自动化玩家的实际耗时由（a）求解器算力（ExactBelief/planner，每次猜 0.3–8s）主导，
   （b）wave×稳定等待（0.09s）次之，（c）鼠标动作（~0.01s/次）几乎可忽略。本优化只动 (c)，且 flag+chord 会让 wave 增多，
   所以实际耗时净效果需真机 Arbiter 实测才能下结论，预计中性到略负。
4. 若你的「竞速」指标是**人肉/3BV 效率**（少点击 = 高 3BV/s），则 f_eff 是明确赢家；若是**自动化实际耗时**，则不成立。

## 6. 文件清单

- `sweepmind_clone_v171b/v17_efficiency.py` — 新增：确定性效率规划器（order_safe_3bv / chord_candidates / best_chord / plan_deterministic / plan_f_eff_batched）。
- `sweepmind_clone_v171b/v17_web_worker.py` — 加了可选 `efficiency_mode` 分支（默认关闭，冻结行为不变）。
- `sweepmind_clone_v171b/cfg_v17_f_eff_expert.json` — f_eff 配置。
- `efficiency_work/v17_eff_eval.py` — 无头动作数评测。
- `efficiency_work/compare_batched.py` — 动作+wave 对比。
- `efficiency_work/e2e_test.py` — worker 端到端验证。
- `efficiency_work/ref_davidnhill/` — 保留的 DavidNHill 参考源码。

## 7. 处置建议

**保留**（作为可选 `efficiency_mode`，默认关）。理由：改动干净、隔离、零胜率风险，且给出可量化的动作数/3BV 效率改善；
唯一的「实际耗时提速」诉求因求解器算力瓶颈而未被证明，这点已在上面如实说明。若你的目标是实际耗时提速，
真正的杠杆仍在「求解器算力/猜点质量」（前面 V18–V22 已证伪多数路线，可提升空间 仅 ~+1.4pp），与本效率层无关。
## 8. 真机 Arbiter 小样本试跑（2026-12-20）

在真机 Minesweeper Arbiter 0.52.3（窗口类 TMain）上，`v17_player.py` 各跑 5 盘 Expert（只测 nf 与 f_eff，未测 F 对照）：

| 模式 | 盘面 | 每盘时长(s) | 动作(wave)数 | risky(猜点) |
|---|---|---|---|---|
| nf（基线） | 0 胜 / 5 负 | 1.65, 1.02, 17.83, 17.86, 13.63 | 6, 4, 41, 40, 37 | 5, 3, 3, 1, 3 |
| f_eff（效率） | 4 胜 / 1 负 | 27.16, 28.99, 30.95, 28.75, 28.30 | 112, 110, 117, 114, 112 | 0, 6, 1, 4, 1 |

结论：
1. f_eff 真机可用：正确通过 flag+chord 打完整局并胜 4 盘，无异常/无卡死。
2. wave 数实锤：深局 f_eff 约 110-117 个 wave，nf 约 37-41 个——与无头 100 盘（f_eff 81.7 / nf 38.7）同向，f_eff 约 2-3 倍 wave。
3. 实际耗时未被证明更快，大概率中性到略慢：小样本被随机盘面+胜负不同严重混淆（nf 全负、f_eff 多为胜，不可直接比时长）。实际耗时主要由求解器算力（每次猜 0.3-8s）与每 wave 0.09s 稳定等待构成；f_eff 只减少鼠标点击（占比极小），反而把 wave 从约 39 加到约 82（batched 63），多出约 2-4s 稳定等待，抵消并反超点击节省。

最终判定：效率（点击/3BV）是明确改善；竞速（实际耗时）不是。真正的实际耗时瓶颈是猜点质量的算力，与本效率层无关。
