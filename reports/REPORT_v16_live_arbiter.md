# SweepMind v16：终局确认修复与真实 Arbiter 180 局测试报告

日期：2026-12-18（Asia/Shanghai）  
对象：从 `deliverables/Minesweep_AI_v15` 直接派生的 V16 玩家/配置；真实 Minesweeper Arbiter 0.52.3  
测试窗口：16:09:06–16:34:34（Asia/Shanghai）

## 1. 结论（先看这里）

**V16 没有改求解器；它修复的是 V15 live 玩家会把“红爆负局”记成“胜”的终局识别竞态。** 在真实 Arbiter 0.52.3 上，按新终局确认规则完成 2 模式 × 3 档 × 30 局 = **180 局**：**124 胜 56 负（68.89%，Wilson 95% [61.79,75.20]）**，0 error / 0 fatal。NF 与 F 均为 **62/90 = 68.89%**：

| 模式 | 初级 | 中级 | 高级 | 合计 |
|---|---:|---:|---:|---:|
| NF（无旗/无 chord） | 26/30 86.67% | 18/30 60.00% | 18/30 60.00% | **62/90 68.89%** |
| F（证明雷右旗 + chord） | 23/30 76.67% | 26/30 86.67% | 13/30 43.33% | **62/90 68.89%** |
| **两模式合计** | — | — | — | **124/180 68.89%** |

独立 PNG 红爆审计 180/180 与玩家记录一致（**0 mismatch**、**0 false-win records**）。终局确认器在 180 局中拦下了 **3 个按 V15 原快路径会记为“胜”的红爆负局**：NF 中级 #2、#19（redmax 213）和 F 初级 #25（redmax 213）。V15 历史 300 局有 5 个同类误判（5/300=1.67%），V16 本轮 3/180=1.67%，量级一致。

**不宣称 V16 胜率更高。** 因为求解器/参数相同，V16 与 V15 的 live 点差只能当独立随机盘上的描述性波动。V16 的价值是把 live 结论从“原始 204 胜、更正 199 胜”这种需要事后纠错的局面，变成 **记录即审计**。

## 2. V15 分析评价（任务前情）

本部分依据用户指定的本机会话 `<session>`（完整原答已存为 `PRIOR_V15_ANALYSIS.md`；取证见 `PRIOR_SESSION_PROVENANCE.md`）。

### 2.1 架构与水平

V15 是“**精确约束闭包 + ExactBelief 精确后验 + Rust 位运算 anytime belief-space POMDP + 极小 MLP 兜底**”的混合求解器，不是端到端神经网络：

- `sweep_solver.logic_state` 做单点/子集消去/全局雷数闭包，`ExactBelief` 按约束分量枚举 + 自由格超几何卷积得到精确边际与一致世界数 denom。
- denom≤8192（默认 cap）时，`v15_planner.py` 打包所有一致世界为位集交给 Rust `sweep_core.dll`；状态是 `(一致世界子集 S, 隐藏格 H)`，支持洪泛观察分组、memo、分支定界、安全闭包宏、D4 对称剪枝、anytime incumbent。
- 122 个 ≤256-world probe 状态中 v15 **122/122 精确**，与 v14 共同完成的 92 个值最大差 1.1e-16；257–8192 的 26 个状态中 2 个证明最优、24 个预算内 incumbent。它是“残局精密仪器”，不是全局最优。
- 对 V15 最重要的是覆盖率：200 个 Expert probe 的 772 个有精确后验的猜点中，**≤8192 仅 148/772（19.2%）**；>65536 的 611 个（79.1%），主因是自由格组合爆炸。这解释了为什么 V15 相对 v14 的 400 种子虚拟提升只有 +1.5pp（168/400 vs 162/400，McNemar p=.451，不显著）。
- V15 真实历史（用户会话完成，50 局/档/模式）：更正后 NF 102/150=68.0%、F 97/150=64.67%、合计 199/300=66.33%；raw 204 胜里 **5 个红爆负局被玩家误记为胜**。v15.1 随后试图走鼠标/输入效率优化，但被用户要求撤销；**V16 明确不沿该方向**。

### 2.2 评价

V15 的强项是正确性、可审计性、可复现的离线验证与如实报告；胜率处在开源 CSP 求解器第一梯队同一带而非遥遥领先；主要缺口是大 denom 的 coverage/长程价值、跨平台视觉与实时性。其最独特的资产是把小世界 POMDP 的**精确值当 oracle** 的潜力；但那是研究级工作，本轮的小规模预算消融不能兑现成稳健胜率增益。

## 3. V16 实现

### 3.1 直接派生与约束

- 所有 V16 文件从 `deliverables/Minesweep_AI_v15` 复制或由 V15 直接改写；V15 原目录不动。
- **没有加入 v15.1 的输入批处理/路径优化/录制**。v15.1 目录在之前会话已被删除；本轮只从其会话史知道结论是“不要走该方向”。V16 输入层仍是 v15 的 `SetCursorPos + mouse_event` 左键/右键/中键。
- 没有改动 `sweep_solver.py`、`ExactBelief`、`v15_planner.py`、Rust DLL、SweepNet 权重、tie 规则、首击与任何搜索预算。

### 3.2 终局确认器 `v16_terminal.py`

- **红爆指标**：对 board-only RGB 帧逐 20×20 格统计 `R>150 & G<100 & B<100` 的像素数；`max≥150` 判红爆。对 V15 300 张截图实测：真实胜局 redmax 最大 111，全负局最小 205，5 个误记胜局 207–213，阈值 150 分离清楚。
- **确认循环**：收到 `opened>=target_safe` 的触发帧后，保持 0.25s 的 settle 窗口；每 ~6ms 抓帧做 4ms 的向量化红爆扫描（每帧不再分类，避免 80ms 级 classifier 延迟）。settle 结束后 classify 一次：若 `opened==target_safe` 且全程无红爆 → win；若任一帧红爆 → loss；若 settle 后 opened 回落到 target 以下 → continue；超时 1.2s 仍 `opened>target` 且无红爆 → unresolved(error)，绝不冒险记胜。
- **接入点**：`v16_player.py` 的循环顶、猜点后、重试后等原本直接 `result='win'` 的分支都进入确认器；加无损的 `terminal_confirm` 事件（game、cause、result、elapsed_s、polls、redmax、red_total、opened）与每局 `terminal_confirms`/`terminal_wait_s` 遥测。
- **不通过“读内存”或“新游戏状态”取巧**；仍只用屏幕像素和最终游戏盘的分类。分类器/solver 的决策路径与 V15 相同。

### 3.3 单元/离线验证

`_work/test_v16_terminal.py` 用真实 V15 截图构造序列，已验证：

1. 由真实胜局裁图作 first frame，随后 fake IO 返回 V15 误记胜局（redmax 207） → 确认器判 `loss`；
2. 稳定真实胜局（opened 216，redmax 108） → settle 后判 `win`；
3. `opened=215` 的误触发 → 判 `continue`（不会被当作 win）。

V16 smoke 两局（NF 初级，均胜）走通真实 live 路径；最早的开发 smoke 因把 `result` 关键字重复传给 ev() 而中止，修正后再做 2 次成功 smoke。所有这些 `_work/smoke*` 均不计入 180 局。

## 4. 虚拟候选消融（为什么不改 solver 预算）

200 个全新 Expert 种子 250000–250199（V15 未用过的 dev 集；只在离线引擎上跑，需 8 worker）：

| 臂 | 胜/200 | 胜率 | 规划器 calls/exact/budget | fallback | 耗时s |
|---|---:|---:|---:|---:|---:|
| V15 anytime 基线 | 80 | 40.0% | 119/99/20 | 18 | 111.3 |
| 关 anytime（对照） | 72 | 36.0% | 0/0/0 | 14 | 85.4 |
| anytime_time=1.0、nodes=200k | 77 | 38.5% | 118/104/14 | 13 | 92.4 |
| 只提交 exact incumbent | 79 | 39.5% | 95/95/0 | 16 | 110.9 |
| cap=16384 + time1/nodes200k | 79 | 39.5% | 119/104/15 | 12 | 91.7 |

- “关 anytime”少 8 胜，给保留 V15 anytime 层提供了一点本地支持（p=.152，非显著）。
- 三个候选改动 77–79，**没有超过 80 基线**；无依据进入 V16。时基搜索在 8 worker 加载下存在个体翻转，200 局也远不能排除 1–2pp 噪声；所以这是一轮筛选，不是效果证明。
- V16 的终局确认不改变虚拟引擎的动作/世界，虚拟对照完全复用 V15 引擎（v16_engine只是 alias），因此不把这些虚拟数字包装成 V16 新算法结果。

## 5. 正式 live 测试协议

- 测试前：确认无残留测试进程；重新启动 `<DESKTOP>\arbiter\ms_arbiter.exe`（FileVersion 0.52.3）；桌面未锁；用 CUA 看过主窗口。
- 配置：六个 `cfg_v16_{nf,f}_{beginner,intermediate,expert}.json` 与对应 `cfg_v15_*.json` **除 `terminal_settle_s=0.25`、`terminal_timeout_s=1.2` 外逐键相同**（脚本校验过）。
  - NF: flag_mode=false, chord_enabled=false，policy 初 tie_zexact，中/高 baseline，first (7,7)/(15,15)/(0,29)，anytime cap=8192、time=.5、nodes=100000、commit budget incumbent=true，rollout=false。
  - F: 同 left-click 决策；flag_mode/chord_enabled=true，flag_settle_s=.012，其余相同。
- 六个 run 依次：`official_v16_nf_beginner` → `..._nf_intermediate` → `..._nf_expert` → `official_v16_f_beginner` → `..._f_intermediate` → `..._f_expert`。每档 30 局，失败不能自动重跑替换；无任何 UI 并发输入。运行约 22.5 分钟。
- 不使用内存、外部作弊或改规则；鼠标动作仅 V15 继承的 left/right/middle。
- 目录中仅 6 个 `official_v16_*` 计入 180；`_work/smoke*` 和 v15 历史目录均不计入。

## 6. 独立审计

审计脚本 `analyze_v16_live.py` 不信任 status：逐张打开 PNG、校验 PNG、裁出棋盘（X0=20,Y0=126,PITCH=20）并计算 `red_metrics`。判据：**任一格 redmax≥150 → loss，否则 win**。结果：180/180 记录一致，false_win_records=0。

结构/像素断言全部 PASS：每 run state=finished，30 个 result，30 个 game_start/game_end，0 fatal，180 张 PNG 有效；每个胜局都有 terminal_confirm(win)，其 redmax<150；每个 terminal_confirm(loss) 都红爆。

**三个被拦下的“会误记胜”的局：**

| 模式/等级 | 局号 | 触发时点 | redmax | 确认耗时 |
|---|---:|---|---:|---:|
| NF 中级 | 2 | after_guess | 213 | 0.049s |
| NF 中级 | 19 | after_guess | 213 | 0.042s |
| F 初级 | 25 | after_guess | 213 | 0.026s |

这三帧在 V15 原逻辑下会走 `opened2>=target_safe -> result='win'`；确认器在红爆绘出后改判 loss。总 `terminal_confirm` 事件 127 条 = 124 win（每个胜局 1 条）+ 3 loss；没有 continue/unresolved/error。

## 7. 结果与对照

### 7.1 全部 live（审计后）

| 模式 | 档位 | 胜/局 | 胜率 [Wilson 95%] | 胜局均值s | 最快s | DP 动作(局) | 确认判负 |
|---|---|---:|---:|---:|---:|---:|---:|
| NF | 初级 | 26/30 | 86.67% [70.32,94.69] | 1.852 | 1.326 | 9 (7) | 0 |
| NF | 中级 | 18/30 | 60.00% [42.32,75.41] | 6.487 | 5.409 | 9 (7) | 2 |
| NF | 高级 | 18/30 | 60.00% [42.32,75.41] | 20.088 | 13.077 | 16 (10) | 0 |
| **NF** | | **62/90** | **68.89% [58.72,77.51]** | | | | **2** |
| F | 初级 | 23/30 | 76.67% [59.07,88.21] | 1.942 | 1.182 | 10 (8) | 1 |
| F | 中级 | 26/30 | 86.67% [70.32,94.69] | 6.429 | 4.966 | 8 (6) | 0 |
| F | 高级 | 13/30 | 43.33% [27.38,60.80] | 22.584 | 17.905 | 22 (13) | 0 |
| **F** | | **62/90** | **68.89% [58.72,77.51]** | | | | **1** |
| **全部** | | **124/180** | **68.89% [61.79,75.20]** | | | **74 (51)** | **3** |

（胜局均值 s 是玩家实际耗时 `duration_s`，包含终局确认约 0.25s；`duration_first_target_s` 是首次到达 target 的时间，详见 JSON。）

### 7.2 与 V15 历史（不同随机盘、非配对，仅描述）

| | V15 更正后（50/档） | V16（30/档） | 差 |
|---|---:|---:|---:|
| NF 合计 | 102/150 68.0% | 62/90 68.89% | +0.89pp |
| F 合计 | 97/150 64.67% | 62/90 68.89% | +4.22pp |
| 全部 | 199/300 66.33% | 124/180 68.89% | +2.56pp |

分档细节：NF +4.67/−20.00/+18.00pp，F −11.33/+14.67/+9.33pp。**不要引用这些点差当模型提升**：V16 的 solver 与 V15 参数相同，采样独立，每格 n=30 的 CI 宽约 ±15pp，且各 CI 重叠。更合理的解读是两者在约 65%–70% 的总体水平带内；本轮主要证明了 V16 的结果记录可靠。

### 7.3 动作/效率（辅助）

- 总动作 4,514；risky 406；guess 405；DP used 74 动作 / 51 局；DP 主动选 `pchosen>pmin` 4 次（NF 初1、NF 高1、F 初1、F 高1）；latent_intuition 1 次（F 高）；0 error/fatal。
- F：flags 3,326；chord 5,404 次 / 9,677 目标格；flag_wave 1,108 次（108+326+674），chord_wave 1,179 次（122+339+718）。全部是在逻辑证明雷/已满足数字上执行。
- 终局确认累计等待约 32.93s（127 次，平均每次约 0.26s）；相比 V15 的旧快路径，每局多约 0.25s 的时间开销。
- High Score：新增 2 个 `HI-SCORE Exp_*.avf`，无删除。`Exp_11.66_3BV=109_3BVs=9.34_Anonymous.avf` 对应 NF 高级 #7（玩家时长13.077s），刷新本机高级最快时间 11.90→11.66s；`Exp_22.22_3BV=216_3BVs=9.72_Anonymous.avf` 对应 F 高级 #3。初级/中级最快仍为 0.16/2.90s。均为本机自动玩家记录，非世界纪录。

## 8. 讨论与限制

1. **V16 是可靠性修复，不是胜率版本。** 不要把它写成“把 V15 从 66.33% 提升到 68.89%”。如果要用胜率判断 solver，应该在不看同一批盘面的情况下做预注册、同种子配对消融，或者扩大真实样本；本轮没有宣称。
2. 虚拟候选都没有超过 80/200 基线；只能说明在当前 200 seeds、8 worker 的预算下，把预算翻倍/扩 cap/拒绝 budget incumbent 都没有可证实收益。不能因此断言这些方向永远无效。
3. 本轮没有尝试自由格因子化、POMCP、规模 >8192 的精确覆盖、跨网页/跨皮肤 harness；V15 分析中这些仍是值得做的 P1/P2 方向。
4. 终局确认依赖红爆像素，且窗口 0.25s / timeout 1.2s 是经验固定；它解决了本机 0.52.3 的红爆竞态。其他皮肤/倍率/动画时序需重新标定，不能假定同一阈值。
5. 我们未回滚机器上 v15.1 之前的 High Score/统计文件；它们不计入本轮 180 局。V15 原目录及其历史证据保持不变。

## 9. 文件与验证命令

- 机器可读：`report_assets/v16_live_metrics.json`（全部 180 记录、每档统计、terminal_loss 详情、与V15描述性对照）、`report_assets/v16_live_audit.txt`、`report_assets/v16_virtual_ablation.json`。
- 原始 live：`official_v16_{nf,f}_{beginner,intermediate,expert}/status.json`、`events.jsonl`、`games/*.png`（每档 30 PNG）。
- 哈希/冻结：`FREEZE_v16.json`（由 `make_freeze_v16.py` 生成；不包含“预注册”宣称——它只是当前交付物 SHA-256 清单）；`verify_v16.py` 复核哈希与 live 审计不变量。
- 也可读上文 `README_v16_交付说明.md` 的 §6 命令复跑审计与虚拟摘要。

`analyze_v16_live.py` 和 `summarize_v16_virtual.py` 均无随机性；重跑会重建相同 JSON（`run_start_iso` 等来自原始证据，不变）。

**最终判断：** V16 是一个小而正确的升级：在不改变 V15 solver 的情况下，把 live 结果从“需要事后红爆审计纠错”修成了“在玩的同时正确判负”，并在全新 180 局上以 0 mismatch、3 次准确拦截验证；整体同种子/非配对水平仍与 V15 同一带，本报告不宣称胜率提升。