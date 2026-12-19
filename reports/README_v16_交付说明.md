# SweepMind v16：V15 求解器的终局确认修复与真实 Arbiter 180 局复测

日期：2026-12-18（Asia/Shanghai）。基线：`deliverables/Minesweep_AI_v15`（未修改）。

## 0. 一句话结论

**V16 从 V15 直接派生，不采用此前 v15.1 的鼠标/输入批处理/录制方向，也没有修改 V15 的求解器、策略参数或神经网络。** 唯一改动是给真实 Arbiter 玩家加一个“终局确认器”：遇到 `opened >= target_safe` 的瞬态帧时，不立即记胜；等待并检查全盘红色爆炸像素，只有稳定在 `opened == target_safe` 且无红爆时才记胜。

真实 Minesweeper Arbiter 0.52.3，NF 与 F 各三档 × 30 局，共 **180 局**：

- **124 胜 / 56 负 = 68.89%**，Wilson 95% **[61.79%, 75.20%]**；0 error / 0 fatal。
- NF：初 26/30、中 18/30、高 18/30 → **62/90 = 68.89%** [58.72, 77.51]。
- F（证明雷右旗 + chord）：初 23/30、中 26/30、高 13/30 → **62/90 = 68.89%** [58.72, 77.51]。
- 180 张终局 PNG 独立像素审计 **0 mismatch**；**终局确认器在 180 局中拦下 3 个原本会被 V15 快路径记为“胜”的红爆负局**（NF 中级 #2、#19，F 初级 #25）。
- V16 的新增收益是**结果正确性/可审计性**，不是胜率。200 个新虚拟种子的候选消融没有超过 V15 基线，所以没有采用任何“扩大预算换胜率”的改动；V15 求解器保持原样。

> 此目录不含也不依赖 v15.1；v15.1 的输入层思路已按要求放弃。V16 的终局确认是从 V15 既有误判事实出发、独立实现的观察层修复（见 §2）。

## 1. 为什么需要 V16：V15 的已知问题

V15 的 300 局真实样本（50 局/档/模式）原始 status 记了 204 胜，但独立红爆像素审计纠正为 **199/300 = 66.33%**（NF 102/150=68.0%，F 97/150=64.67%）：被记为“胜”的 5 张截图实际是红爆负局。

原因不是求解器算错，而是视觉终局竞态：`v15_player.wait_change` 一旦首次分类 `opened >= target_safe` 就立刻返回；在踩雷后的第一帧，红色爆炸背景尚未绘出，但分类器可能暂时读出足够的 opened 格，于是玩家在 `opened2 >= target_safe: result='win'` 分支记胜。随后保存的截图才显示红爆。

V15 的架构评价也说明它的问题所在（详版见 `PRIOR_V15_ANALYSIS.md`，来自用户指定会话 `<session>`）：

- 强项：精确约束闭包 + `ExactBelief` + Rust 位运算 anytime belief-space POMDP（≤8192 一致世界）+ 小 MLP 兜底；122/122 小状态精度与审计可比；结果诚实、证据链完整。
- 边界：200 个 Expert probe 中只有 148/772（19.2%）猜点 denom≤8192；79.1% 的 denom>65536，精确 POMDP 只有约五分之一猜点可达。V15 相对 V14 的 400 独立种子虚拟提升只是 +1.5pp（168 对 162，McNemar p=.451），不显著。
- 因此 V16 没有在“把墙钟预算翻倍/扩大 cap”上硬凑胜率，而是先把 live 证据的错误计分修复。

## 2. V16 改了什么

### 2.1 新增 `v16_terminal.py`

- `red_metrics(arr, rows, cols)`：对 20px 格逐格统计红色爆炸像素（R>150,G<100,B<100），向量化实现约 4ms；判据沿用 V15 独立审计的 **某格红像素≥150 => loss**。
- `TerminalConfirmer.confirm(arr, g)`：
  - 每 ~6ms 抓一帧，仅做轻量红爆检查，不每帧重分类（分类器约 75–95ms/次，避免拖慢）；
  - 等满 `terminal_settle_s=0.25` s 才重新 `classify_board`；若 `opened==target_safe` 且全盘无红爆 => `win`；
  - 若任一帧某格红像素≥150 => `loss`；
  - 若 0.25s 后 `opened<target_safe` => `continue`（误触发的瞬态，回到正常流程）；
  - 若超时（默认 `terminal_timeout_s=1.2`）仍 `opened>target_safe` 且无红爆 => `unresolved` error，不冒险记胜。
- `v16_player.py` 在原先所有 `opened>=target_safe` 胜分支（循环顶、猜点后、重试后）调用确认器，并用 `terminal_confirm` 事件写入 `redmax/red_total/elapsed_s/polls/opened/cause`；每局记录 `terminal_confirms` 与 `terminal_wait_s`。

### 2.2 没有改什么

- 求解器、`anytime_worlds_cap=8192`、`anytime_time=0.5`、`anytime_nodes=100000`、`anytime_commit_budget_incumbent=true`、首击位置、tie 规则、网络权重、`flag_mode/chord_enabled` 全部与 V15 配置相同。
- 输入仍是 V15 的 Win32 逐格点击/右旗/中键 chord；**没有** v15.1 的 SendInput、路径排序、窗口消息、录制或改鼠标吞吐。
- 没有重新训练网络；没有改 Arbiter 规则或读内存。
- 没有修改 `deliverables/Minesweep_AI_v15`。
- 新增 `v16_policy.py` 只是 V15 的别名封装；`v16_engine.py`/`v16_eval.py` 是无头评测兼容入口（用于复现消融），不参与 live 求解差异。

### 2.3 终局判据的离线验证

- 对 V15 的 300 张终局截图重新跑 V16 的 `red_metrics`：真实胜局的最大单格红像素 **111**，全部负局最小 **205**，V15 的 5 个误记胜局为 **207–213**；阈值 150 有清楚的间隔。
- `_work/test_v16_terminal.py`：用真实 V15 胜局/误记胜局裁图构造“先无红 fully-open 帧、后红爆帧”的序列，确认返回 `loss`；稳定真胜局经 0.25s 返回 `win`；opened 降到 target 以下返回 `continue`。

## 3. 虚拟候选：尝试过，但未采用

200 个全新 Expert 种子（250000–250199，未用于 V15 选参），V15 默认 anytime 为基线；V16 的终局确认器不参与虚拟引擎：

| 候选 | 胜 /200 | 胜率 | vs V15 | 配对 +/- | McNemar p |
|---|---:|---:|---:|---:|---:|
| V15 anytime 基线 | 80 | 40.0% | — | — | — |
| 关掉 anytime_dp（对照） | 72 | 36.0% | -8 | 16 / 8 | .152 |
| anytime_time=1.0、nodes=200k | 77 | 38.5% | -3 | 3 / 0 | .25 |
| 只提交 exact（拒绝 budget incumbent） | 79 | 39.5% | -1 | 3 / 2 | 1.0 |
| cap=16384 且 time=1.0、nodes=200k | 79 | 39.5% | -1 | 2 / 1 | 1.0 |

- “关 anytime”的对照 72<80 支持保留 V15 的 anytime 规划器；但三个候选改动 77–79 都没有超过基线，**不纳入 V16**。
- 这些 arm 都是 wall-clock 预算搜索，在 8 并发加载下个别决策可能翻转；200 局也不能检验 1–2pp 的微小差异。此表是筛选/排除依据，不是胜率结论。
- 原始结果与候选配置在 `_work/virtual_ablation/`，摘要 `report_assets/v16_virtual_ablation.json`。

## 4. 真实 Arbiter 实验（正式 180 局）

- 程序：本机 `<DESKTOP>\arbiter\ms_arbiter.exe`，FileVersion **0.52.3**；桌面未锁，运行前重新启动 Arbiter。
- 时间：16:09:06–16:34:34（Asia/Shanghai）。
- 顺序：NF 初/中/高各 30 → F 初/中/高各 30。全部使用 `v16_player.py`；`cfg_v16_nf_*.json`（无旗）与 `cfg_v16_f_*.json`（`flag_mode=true/chord_enabled=true`）。
- 每档 30 局；所有 run 的 `status.json` 都是 `state=finished` 且有 30 个 result；没有 error/fatal。
- smoke：`_work/smoke_v16_nf_beginner_b`、`_c` 各 1 局（非正式，不计入 180）；另有 1 次开发中 smoke 因 telemetry 关键字冲突中止，不在正式结果。

### 4.1 结果表（独立截图审计后）

| 模式 | 档位 | 局数 | 胜-负 | 胜率 | Wilson 95% | 胜局均值s | 最快s | DP动作(局) | 终局确认判负 |
|---|---|---:|---:|---:|---|---:|---:|---:|---:|
| NF | 初级 | 30 | 26-4 | 86.67% | [70.32,94.69] | 1.852 | 1.326 | 9 (7) | 0 |
| NF | 中级 | 30 | 18-12 | 60.00% | [42.32,75.41] | 6.487 | 5.409 | 9 (7) | 2 |
| NF | 高级 | 30 | 18-12 | 60.00% | [42.32,75.41] | 20.088 | 13.077 | 16 (10) | 0 |
| **NF 合计** | | **90** | **62-28** | **68.89%** | **[58.72,77.51]** | | | | **2** |
| F | 初级 | 30 | 23-7 | 76.67% | [59.07,88.21] | 1.942 | 1.182 | 10 (8) | 1 |
| F | 中级 | 30 | 26-4 | 86.67% | [70.32,94.69] | 6.429 | 4.966 | 8 (6) | 0 |
| F | 高级 | 30 | 13-17 | 43.33% | [27.38,60.80] | 22.584 | 17.905 | 22 (13) | 0 |
| **F 合计** | | **90** | **62-28** | **68.89%** | **[58.72,77.51]** | | | | **1** |
| **全部** | | **180** | **124-56** | **68.89%** | **[61.79,75.20]** | | | **74 (51)** | **3** |

- 终局确认共 127 次：124 次 `win`（每个胜局恰一次）+ 3 次 `loss`（原本会误记胜）；无 `continue`/`unresolved`/error。
- 3 个被拦下的“假胜”帧：NF 中级 #2（redmax 213，确认 0.049s）、NF 中级 #19（redmax 213，0.042s）、F 初级 #25（redmax 213，0.026s）；全盘审计的最终截图分别判为红爆 loss（见 `report_assets/v16_live_metrics.json`）。
- 由于门控，**记录胜率=审计胜率**：124/180，false_win_records=0；这与 V15 的 5/300（1.67%）误判率量级一致，说明修复是真问题而不是理论担忧。

### 4.2 与 V15 的描述性对照（不同随机盘，不是配对/因果比较）

| 模式/等级 | V15（更正后，50局/档） | V16（30局/档） | 差 pp（描述性） |
|---|---:|---:|---:|
| NF 初 | 41/50 = 82.0% | 26/30 = 86.67% | +4.67 |
| NF 中 | 40/50 = 80.0% | 18/30 = 60.00% | -20.00 |
| NF 高 | 21/50 = 42.0% | 18/30 = 60.00% | +18.00 |
| **NF 总** | **102/150 = 68.0%** | **62/90 = 68.89%** | **+0.89** |
| F 初 | 44/50 = 88.0% | 23/30 = 76.67% | -11.33 |
| F 中 | 36/50 = 72.0% | 26/30 = 86.67% | +14.67 |
| F 高 | 17/50 = 34.0% | 13/30 = 43.33% | +9.33 |
| **F 总** | **97/150 = 64.67%** | **62/90 = 68.89%** | **+4.22** |
| **全部** | **199/300 = 66.33%** | **124/180 = 68.89%** | **+2.56** |

**解释边界：**

- V15 与 V16 的求解器/参数相同（V16 只加结果确认），所以不把这里的点差当成模型胜率提升；各档 30 局的 Wilson 区间很宽且与 V15 重叠，不同随机盘不能做配对显著性结论。
- 例如 NF 中级 60% 与 V15 80% 看起来差很多，但 30 局的标准误很大，两者 CI 仍重叠（[42.32,75.41] 与 [66.96,88.76]）；NF 高级的 +18pp 同理不能宣称“变强”。总体 NF 68.89% 与 68.0% 基本同带；F 总体 68.89% vs 64.67% 也只做描述。
- 真实样本只说明“V16 的 live 管道在 180 局上正确工作，且修掉了误判”；没有证明 V16 提高了胜率。V16 是一个**正确性/可复现性版本**，不是一个新 solver。

### 4.3 动作与遥测

- 动作总数 4,514；risky 406；guess 405；DP used 动作 74，覆盖 51 局；DP 主动选 pchosen>pmin 共 4 次（NF 初 1、NF 高 1、F 初 1、F 高 1）；latent_intuition 1 次（F 高）。
- F：右旗 3,326 次，chord 5,404 次动作、9,677 个目标格；均为逻辑证明雷/已满足数字。
- 终局确认额外等待合计约 32.93s（127 次），每胜局平均约 0.26s；`duration_first_target_s` 仍记录最早达标时间，`duration_s` 包含确认等待，故不要拿二者混比。
- 0 error/0 fatal/0 unresolved；全部 180 张 PNG 可打开、分类与结果一致。

### 4.4 本机 High Score 变化（辅助证据）

运行前 81 个 `HI-SCORE*.avf`，运行后 83 个，新增 2 个、无删除：
- `HI-SCORE Exp_11.66_3BV=109_3BVs=9.34_Anonymous.avf`：时间戳对应 **NF 高级 #7**（玩家时长 13.077s，first_target 11.989s），成为该安装的新最快高级时间（此前最快 11.90s）。
- `HI-SCORE Exp_22.22_3BV=216_3BVs=9.72_Anonymous.avf`：对应 **F 高级 #3**（玩家时长 23.667s，first_target 22.642s）。
- 初级最快 0.16s、中级最快 2.90s 未被刷新。High Score 文件是 Arbiter 自己写入的，未手改；这是本机自动玩家的记录，不是世界纪录。

## 5. 文件索引

- 代码：`v16_terminal.py`（终局确认），`v16_player.py`（live 玩家，V15 + 确认门），`v16_policy.py`、`v16_engine.py`、`v16_eval.py`（无头兼容）。
- 配置：`cfg_v16_nf_{beginner,intermediate,expert}.json`，`cfg_v16_f_{beginner,intermediate,expert}.json`。
- 正式证据：`official_v16_{nf,f}_{beginner,intermediate,expert}/` 下 `status.json`、`events.jsonl`、`games/*.png`。
- 审计：`analyze_v16_live.py`、`report_assets/v16_live_metrics.json`、`report_assets/v16_live_audit.txt`。
- 虚拟消融：`_work/virtual_ablation/`、`summarize_v16_virtual.py`、`report_assets/v16_virtual_ablation.json`。
- 旧 V15：`PRIOR_V15_ANALYSIS.md`（原会话回答抄本）、`PRIOR_SESSION_PROVENANCE.md`。
- 本文件：`README_v16_交付说明.md`；叙事报告：`REPORT_v16_live_arbiter.md`；校验：`verify_v16.py`；哈希：`FREEZE_v16.json`（`make_freeze_v16.py` 生成）。

## 6. 复现

```powershell
$py='<DSH>\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe'
Set-Location deliverables\Minesweep_AI_v16
# 终局确认单元测试
& $py ..\..\v16_work\test_v16_terminal.py
# 真实复跑（每次需要 Arbiter 在前台、桌面未锁；不要并发鼠标）
& $py -u v16_player.py --run-dir official_v16_nf_beginner --config cfg_v16_nf_beginner.json --plan beginner:30
& $py -u v16_player.py --run-dir official_v16_nf_intermediate --config cfg_v16_nf_intermediate.json --plan intermediate:30
& $py -u v16_player.py --run-dir official_v16_nf_expert --config cfg_v16_nf_expert.json --plan expert:30
& $py -u v16_player.py --run-dir official_v16_f_beginner --config cfg_v16_f_beginner.json --plan beginner:30
& $py -u v16_player.py --run-dir official_v16_f_intermediate --config cfg_v16_f_intermediate.json --plan intermediate:30
& $py -u v16_player.py --run-dir official_v16_f_expert --config cfg_v16_f_expert.json --plan expert:30
& $py analyze_v16_live.py
& $py summarize_v16_virtual.py
& $py make_freeze_v16.py   # 最终文件改动后重建清单
& $py verify_v16.py        # 冻结哈希 + live 审计不变量，必须 PASS
```

## 7. 限制 / 不要误读

1. **V16≈V15 的 solver**。没有新的网络、更大的 cap、更高的预算或 tie 策略进入 V16；因此不要引用“V16 提升 2.56pp”作为模型能力提升。V16 的贡献是阻止“踩雷帧被记为胜”。
2. 180 局是三档 × 两模式 × 30 的新随机盘，不是 V15 的配对盘；V15 是 50 局/档的历史样本。都是本机自动运行，不能外推为世界纪录或与其他求解器严格同口径比较。
3. 终局确认只防红爆误判；它不解决原有 V15 结构上的胜率瓶颈（大 denom 的近似回退、预算/tie 质量、跨界面视觉适配）。要提升胜率仍需大样本、同种子的严格消融或新的算法臂。
4. 虚拟消融的 wall-clock 预算受并发影响，个别胜负可翻转；200 局只用于筛掉明显无收益的候选，不足以断言 1–2pp 的效果。
5. 运行历史包含 v15.1 的旧记录与 High Score 文件（先前会话已保留）；V16 没有回滚它们，也没有把 v15.1 的任何测试计入本轮。