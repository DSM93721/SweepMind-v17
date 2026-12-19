# SweepMind v15 真实 Arbiter 复测报告（NF + F）

日期：2026-12-18（Asia/Shanghai）。测试窗口：14:05:15–14:48:53。  
对象：v15 默认 anytime 配置；真实 Minesweeper Arbiter，非虚拟引擎。

## 1. 一句话结论

**按独立截图审计更正后，v15 共 300 局实际胜 199 局：NF 102/150 = 68.0%，F（右旗+chord）97/150 = 64.67%。**

测试过程没有结构性 error/fatal/transient，但玩家事件把 **5 个爆炸负局误记为胜**（NF 4 局、F 1 局）。本报告一律采用截图逐格红爆审计后的更正计数；原始 status 的 204 个“胜”不是真实成绩。v15 与 v14 旧样本是不同随机盘，不能据此宣称 v15 显著强于 v14。

## 2. 测试设置

- 模式：NF（不插旗、不 chord）与 F（只对证明雷右旗、满足数字中键 chord）。
- 每个模式、每个等级各 50 局：初级 8×8/10、中级 16×16/40、高级 16×30/99。
- 配置：
  - NF：cfg_v15_beginner.json / cfg_v15_intermediate.json / cfg_v15_expert.json
  - F：cfg_v15_flag_beginner.json / cfg_v15_flag_intermediate.json / cfg_v15_flag_expert.json
  - 两者均 anytime_dp=true、cap=8192、anytime_time=0.5、anytime_nodes=100000、anytime_rollout=false、anytime_commit_budget_incumbent=true。
  - F 额外 flag_mode=true、chord_enabled=true、flag_settle_s=0.012。
- 正式运行前有一个 beginner 单局 smoke（_work/smoke_v15_live_beg），记为胜；**不计入本报告的 300 局**。
- 运行进程：v15_player.py，8 个顺序实机 level run；日志在 _work/live_v15_*.log；证据目录 official_v15_{nf,flag}_{beginner,intermediate,expert}/。

## 3. 最终结果（截图审计更正后）

### 3.1 NF

| 等级 | 局数 | 实际胜-负 | 胜率 | Wilson 95% | 胜局平均时长 s |
|---|---:|---:|---:|---|---:|
| 初级 | 50 | 41-9 | 82.0% | [69.20, 90.23] | 1.426 |
| 中级 | 50 | 40-10 | 80.0% | [66.96, 88.76] | 6.154 |
| 高级 | 50 | 21-29 | 42.0% | [29.38, 55.77] | 21.557 |
| **NF 合计** | **150** | **102-48** | **68.0%** | **[60.17, 74.94]** | — |

### 3.2 F（证明雷右旗 + chord）

| 等级 | 局数 | 实际胜-负 | 胜率 | Wilson 95% | 胜局平均时长 s |
|---|---:|---:|---:|---|---:|
| 初级 | 50 | 44-6 | 88.0% | [76.20, 94.38] | 1.704 |
| 中级 | 50 | 36-14 | 72.0% | [58.33, 82.53] | 6.436 |
| 高级 | 50 | 17-33 | 34.0% | [22.44, 47.85] | 20.817 |
| **F 合计** | **150** | **97-53** | **64.67%** | **[56.74, 71.86]** | — |

### 3.3 合并

- 300 局：**199 胜 / 101 负 = 66.33%**，Wilson 95% **[60.81, 71.44]**。
- 无结构性 error、无 fatal event、无 transient recovery event；8 个 status.json 均为 finished，每个 50 条结果，共 300 张有效 PNG。

## 4. 重要的审计纠正：5 个“记录胜局”其实是爆炸负局

原始玩家 status/事件把 5 个终局记为 win，数量为 106+98=204。独立检查所有截图后，以下 5 局存在**爆炸红底**（逐格红像素红底阈值与 v6_vision.exploded_board 相同，redmax≥150），且分类器判定为雷盘终局，应计为负：

| 模式 | 等级 | 局号 | 截图 | 记录 | 审计 | 最大单格红像素 |
|---|---|---|---:|---|---|---:|
| NF | 中级 | 13 | intermediate_13_win.png | win | loss | 207 |
| NF | 中级 | 30 | intermediate_30_win.png | win | loss | 208 |
| NF | 高级 | 34 | expert_34_win.png | win | loss | 213 |
| NF | 高级 | 39 | expert_39_win.png | win | loss | 208 |
| F | 高级 | 39 | expert_39_win.png | win | loss | 208 |

补充证据：
- 同时，全部记录为 loss 的 105 张截图都检测到红爆（没有发现漏记的胜局）。
- 除这 5 局外，记录为 win 的其余 199 张截图没有红爆，并通过逐格分类：NF 全为直接通过；F 除 1 张用同算法的放宽调色板（8000）外均直接通过。
- 这 5 局的最后一次猜测都是正好 0.5 的终局猜点；玩家 wait_s 只有约 0.035–0.055 s，随后截图却是爆炸盘面。最可能的解释是：wait_change 在 opened≥target_safe 的首帧提前返回，当时红色爆炸背景尚未绘出，exploded_board=False，随后走到了 opened>=target_safe 的 win 分支。**因此这是 v15_player（继承 v14）的终局识别竞态，不是求解器把雷算成安全；应以独立截图审计为准。**
- 所以：
  - NF：记录 41/42/23 → 更正 41/40/21，合计 106→102；
  - F：记录 44/36/18 → 更正 44/36/17，合计 98→97；
  - 总：记录 204/300 → 更正 199/300。

## 5. 规划器与动作统计

| 指标 | NF 150 局 | F 150 局 |
|---|---:|---:|
| 动作总数 | 2,640 | 3,789 |
| risky 动作 | 262 | 331 |
| 精确猜点（guess）动作 | 256 | 331 |
| latent_intuition / fallback 动作 | 6 | 0 |
| DP used 动作 | 58 | 34 |
| 有 DP used 的局 | 36 | 24 |
| DP 选到 pchosen>pmin 的动作 | 3 | 1 |
| 右旗次数 flags | 0 | 4,411 |
| chord 动作 / 目标格 | 0 | 7,273 / 13,015 |

- DP used 共 92 个动作、60 个对局。v15 的 exact/anytime 规划器确实参与了真实对局；其中 4 个动作选了比 exact pmin 略高的即时风险（3 个 NF 高级、1 个 F 中级）。这些是求解器的 value-aware 选择，但不能从这 4 个点单独证明它们提高了胜率。
- F 模式有 1,455 次 flag_wave、1,544 次 chord_wave；右旗只落在逻辑证明雷上，chord 只发生在已满足数字上（动作层继承 v14）。
- NF 的 6 次 intuition 全在高级；其余精确猜点都走了 exact pmin 或 v15 planner。

## 6. 与 v14 旧真实样本的描述性对照（不是配对、不是同盘）

v14 的官方 NF 是每档 100 局（不是本轮同盘），F 是每档 20 局。v15 每档 50 局。仅作背景：

| | v15 更正后 | v14 旧官方 NF | 差（pp，描述性） |
|---|---:|---:|---:|
| NF 初级 | 82.0% (41/50) | 81.0% (81/100) | +1.0 |
| NF 中级 | 80.0% (40/50) | 86.0% (86/100) | -6.0 |
| NF 高级 | 42.0% (21/50) | 31.0% (31/100) | +11.0 |
| **NF 合计** | **68.0% (102/150)** | **66.0% (198/300)** | **+2.0** |

| | v15 更正后 | v14 旧官方 F | 差（pp，描述性） |
|---|---:|---:|---:|
| F 初级 | 88.0% (44/50) | 80.0% (16/20) | +8.0 |
| F 中级 | 72.0% (36/50) | 75.0% (15/20) | -3.0 |
| F 高级 | 34.0% (17/50) | 40.0% (8/20) | -6.0 |
| **F 合计** | **64.67% (97/150)** | **65.0% (39/60)** | **-0.33** |

结论：NF 的 +2pp、F 的 -0.33pp 都在抽样噪声级别；各等级 50 局的 Wilson 区间很宽且与 v14 旧区间重叠。**不能声称 v15 刷新三档胜率，也不能声称优于 v14。** 高级 NF 的 42% 点估计较高，但只有 50 局，必须谨慎。

## 7. High Score 记录

- 测试前（_arbiter_before_v15）有 67 个 HI-SCORE*.avf；NF 阶段新增 1 个，F 阶段新增 12 个，共 13 个新条目，无删除。
- NF 新增：HI-SCORE Int_4.18_3BV=73_3BVs=17.46_Anonymous.avf（与中级第 20 局墙钟 4.341 s 对应，非 Arbiter 内部 4.18）。
- F 阶段新增 12 个 Beg/Int/Exp 条目（如 Beg_0.89、Exp_17.59）。
- 各档历史最快时间仍是 初级 0.16 s、中级 2.90 s、高级 11.90 s，**未被本轮刷新**。High Score 只是新增上榜条目，不是最快记录。快照：_arbiter_before_v15 / _arbiter_after_v15 / _arbiter_before_flag_v15 / _arbiter_after_flag_v15。

## 8. 解释与限制

1. 这是真实 Arbiter 的读屏 + Win32 输入测试，不是内存/作弊；但截图审计表明玩家终局识别存在竞态，已用更保守的真值更正。  
2. 300 局不是 300 个独立配对点：来自 8 个顺序 run，每个档 50 局；初级/中级/高级是不同难度的描述性分层。  
3. v14 的 360 个旧真实局（NF 300 + F 60）随机盘不同、每档局数不同，不能做因果 or 显著性结论。  
4. F 模式的 4,411 次旗和 13,015 个 chord 目标格仅说明动作层正常执行，不能单独归因于 v15 planner。  
5. 本轮没有在 F 里改 planner 的搜索宏；安全闭包宏仅在精确搜索内部生效，F 的 chord 仍是动作层。  
6. v15 的 live 结果与此前 400 seed 虚拟 holdout（168/400 vs162，p=.451）方向弱一致，但没有显著提升证据。

## 9. 文件与复验

- 指标 JSON：report_assets/v15_live_metrics.json（含每个 mismatch、每个 level 的统计）。
- 分析脚本：analyze_v15_live.py（本报告数字由它生成）。
- 原始运行：official_v15_nf_beginner/、official_v15_nf_intermediate/、official_v15_nf_expert/、official_v15_flag_beginner/、official_v15_flag_intermediate/、official_v15_flag_expert/（每个有 status.json、events.jsonl、games/*.png）。
- 日志：_work/live_v15_beginner.log、live_v15_intermediate.log、live_v15_expert.log、live_v15_flag_*.log。
- Smoke 输出：_work/smoke_v15_live_beg（未计入 300 局）。
- 本报告是最终 live 报告；此前的 README_v15_交付说明.md 提及“未做 live 复测”的旧句已在本轮更新。