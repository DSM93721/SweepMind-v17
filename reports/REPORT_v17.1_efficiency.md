# SweepMind v17.1 效率优化 — 开发与结论报告

日期：2026-12-20 ｜ 范围：只动确定性动作层，不碰胜率主线（胜率严格不变，已验证）

## 总结

把 DavidNHill/JSMinesweeper 的 `EfficiencyHelper` 里两个思路（flag-then-chord 省点击 + zero-first 的 NF 点击顺序）移植进 SweepMind v17.1，做成可选的 `efficiency_mode`（默认关闭，不动冻结版）。
**每盘鼠标动作数比现在的 NF 少约 15%、比现在的 F 少约 37%，胜率一点不变（结构上等价，确定性重跑 0 分歧）。**
但**实际耗时没有变快**——自动化玩家的真正瓶颈是求解器算力（ExactBelief/planner），点击次数在总时长里占比很小，而且 flag+chord 会多出动作轮（每轮要等一次画面稳定）。

## 1. 借了什么（来源已保留）

- 参考源码放在 `efficiency_work/ref_davidnhill/`：`EfficiencyHelper.java`、`PlayStyle.java`、`RecursiveSafetyEvaluator.java`、`ChordLocation.java`（MIT，DavidNHill/JSMinesweeper）。
- 只借两个**确定性**思路（不碰 DavidNHill 里会影响胜率的 50/50、secondary-safety、probable-mine 那些机制）：
  1. **flag-then-chord**（`EfficiencyHelper.process`）：某个数字的雷都确定了，就先把雷插旗、再用 chord 一次翻开它周围所有安全格；当能翻开的 safe 格 ≥2 时才划算，否则直接左键更省。
  2. **zero-first NF 点击顺序**（`processImprovedNF` 的简化）：先点「肯定是零」的格子，让它连锁翻开周围，做到精确 3BV 的点击数。

## 2. 为什么胜率严格不变

确定性阶段只碰「能确定安全」的格（`safe`）和「能确定是雷」的格（`proven`），这两类都由 `logic_state` 从盘面唯一推出来，跟你怎么下（左键点 / 插旗 + chord）没关系。
所以每次猜点前的盘面完全一样 → 猜点完全一样 → 胜率完全一样。
**验证**：60 盘固定枚举上限、不设时间上限的确定性重放，nf = f = f_eff = 24/60，两两分歧 0 盘。
（之前 200 盘里 nf 74 vs f 73 的那 1 盘差异，确认是 ExactBelief 用「时间上限」带来的计时抖动，不是 bug。）

## 3. 数据

### 3.1 200 盘 expert_rand_safe（同语料，带时间上限的风险策略）

| 模式 | 总动作/盘 | 相对 nf | 胜率 |
|---|---:|---:|---:|
| nf（现在的 NF） | 129.4 | — | 74/200 (37.0%) |
| nf_3bv（零区优先 NF） | 128.4 | −0.8% | 74/200 |
| f（对照：现在全插旗 + 全 chord） | 170.8 | +32% | 73/200 (36.5%) |
| **f_eff（效率版）** | **107.8** | **−16.7%** | 73/200 (36.5%) |

注：3BV/盘 = 172.7。f_eff 的 107.8 比 3BV 还低，因为 chord 一次能翻多格，总动作数可以低于纯左键的 3BV 下限。

### 3.2 100 盘确定性（动作 + 动作轮数，固定枚举上限、不设时间上限）

| 模式 | 动作/盘 | 动作轮/盘 | 胜率 |
|---|---:|---:|---:|
| nf | 123.1 | 38.7 | 37/100 |
| f_eff（贪心 chord） | 104.1 | 81.7 | 37/100 |
| f_eff_batched（批量 chord） | 108.7 | 63.2 | 37/100 |

### 3.3 端到端 worker 验证（5 盘，走 bench.py 同款模拟器）

f_eff 走完整条链路，正常产出 `flag_wave / chord_wave / logic_wave / exact_safe_wave / guess`，输赢都对（2 负 3 胜）。

## 4. 适配 SweepMind 的动作轮协议（f_eff_batched）

DavidNHill 的 `process()` 一次只 chord 一个数字（贪心），对 SweepMind「每个动作轮要等一次画面稳定」的玩家不利。
新增 `f_eff_batched`：把互不重叠、且划算的 chord 合并成一轮「插旗 + chord」一起发，
动作轮从 81.7 降到 63.2（−23%），动作数只从 104.1 微涨到 108.7（+4%），仍比 nf 少 11.7%。

## 5. 适用范围与注意点

1. **效率（动作/点击数）是实打实的提升**：f_eff −15%、f_eff_batched −12%（相对 NF），现在的 F 反而 +32%，是个反面例子。
2. **胜率零风险**：结构上等价，确定性重跑 0 分歧。
3. **但「竞速 = 实际耗时」没有被证明更快**：自动化玩家的耗时主要由（a）求解器算力（每次猜 0.3–8s）、（b）动作轮 × 稳定等待（0.09s）、（c）鼠标动作（约 0.01s/次）构成。本优化只动了 (c)，而且 flag+chord 会让动作轮变多，所以实际耗时是变快还是变慢，得真机 Arbiter 实测才知道，目前看是中性到略慢。
4. 如果你说的「竞速」是**手速/3BV 效率**（少点击 = 高 3BV/s），那 f_eff 明显更好；如果是**程序跑完的实际耗时**，那不算。

## 6. 文件清单

- `v17_efficiency.py` — 新增：确定性效率规划器（order_safe_3bv / chord_candidates / best_chord / plan_deterministic / plan_f_eff_batched）。
- `v17_web_worker.py` — 加了可选 `efficiency_mode` 分支（默认关闭，原行为不变）。
- `v17_player.py` — 同上，实机玩家也支持 `efficiency_mode`。
- `cfg_v17_f_eff_expert.json` — f_eff 配置。
- `efficiency_work/v17_eff_eval.py`、`compare_batched.py`、`e2e_test.py` — 离线评测脚本。
- `efficiency_work/ref_davidnhill/` — 保留的 DavidNHill 参考源码。

## 7. 处置建议

**保留**（作为可选 `efficiency_mode`，默认关）。改动干净、隔离、零胜率风险，又给出了可量化的动作数/3BV 效率提升；唯一没兑现的是「实际耗时提速」，原因是求解器算力才是瓶颈，这点上面已经说明。要提速，真正的方向还是「求解器算力 / 猜点质量」（前面的 V18–V22 已经否掉了多数路线，还能再挖的上限约 +1.4pp），跟这个效率层无关。

## 8. 真机 Arbiter 小样本试跑（2026-12-20）

在真机 Minesweeper Arbiter 0.52.3（窗口类 TMain）上，`v17_player.py` 各跑 5 盘 Expert（只测 nf 和 f_eff，没测 F 对照）：

| 模式 | 盘面 | 每盘时长(s) | 动作轮数 | 猜点 |
|---|---|---|---|---|
| nf | 0 胜 / 5 负 | 1.65, 1.02, 17.83, 17.86, 13.63 | 6, 4, 41, 40, 37 | 5, 3, 3, 1, 3 |
| f_eff | 4 胜 / 1 负 | 27.16, 28.99, 30.95, 28.75, 28.30 | 112, 110, 117, 114, 112 | 0, 6, 1, 4, 1 |

结论：
1. f_eff 真机能用：正常靠 flag+chord 打完一整局并胜 4 盘，没异常、没卡死。
2. 动作轮数坐实了：深局 f_eff 约 110–117 轮，nf 约 37–41 轮——和离线 100 盘（f_eff 81.7 / nf 38.7）方向一致，f_eff 大约 2–3 倍的轮数。
3. 实际耗时没证明更快，大概率中性到略慢：小样本被「随机盘面 + 输赢不同」搅得很厉害（nf 全负、f_eff 大多是胜，没法直接比时长）。耗时主要由求解器算力（每次猜 0.3–8s）和每轮 0.09s 的稳定等待构成；f_eff 只是省了点击（占比很小），反而把轮数从约 39 加到约 82（batched 63），多出约 2–4s 等待，把省下来的那点点击时间又还回去了。

最终判定：效率（点击/3BV）是明确提升；竞速（实际耗时）不是。真正的耗时瓶颈是猜点质量的算力，跟这个效率层无关。
