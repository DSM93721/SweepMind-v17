# SweepMind 架构说明（开发者向）

## 0. 分层总览

```
[感知层] Arbiter 窗口 BitBlt → classify_board → np.int8 grid（-2=隐藏, 0..8=数字）
   │  （固定 20px 格、固定调色板；v6_vision.py / arb_vision.py）
   ▼
[逻辑层] sweep_solver.logic_state
   │  单点规则 + 子集消去(subset difference) + 全局雷数闭包 → safe 集 / proven 雷 / 约束列表
   ▼
[信念层] v11_belief.ExactBelief
   │  约束按连通分量分解 → 每分量传播 + DFS 枚举(limit 400k) → 分量雷数直方图 × 自由格超几何
   │  → 每个候选格的精确边际雷概率 probs + 一致世界数 denom
   ▼
[决策层] v15_planner（Rust sweep_core）+ v14_policy / v13_policy 平局规则 + 校准兜底
   │  denom ≤ 8192 且 pmin>0 → anytime expectimax（位压缩世界 + memo + 分支定界 + 安全闭包宏）
   │  否则 → tie_zexact / tie_zdeg 等 + 一轮 lookahead；枚举失败 → sweepnet_v3 + v12.3 校准器兜底
   ▼
[动作层] Win32 鼠标：左键 / 右键旗 / 中键 chord；wait_change 稳定帧 → 新 grid → 循环
```

## 1. 关键模块

| 文件 | 职责 | 输入 → 输出 |
|---|---|---|
| sweep_solver.py | 确定性逻辑闭包 | grid → (safe, proven_mines, constraints) |
| v11_belief.py | 精确后验概率 | grid, constraints → probs, denom, 世界枚举 |
| v14_endgame.py | 小世界精确 POMDP | 世界集 S → 最优动作/值（denom≤256） |
| v15_planner.py / v15_native.py | Rust anytime 规划 | 世界集 S → 预算内最优动作（cap 8192） |
| v13_policy.py / v14_policy.py | 平局选择 | probs, 特征 → 单格选择 |
| v12_1_calibrator.py / v12_3_calibrator.py | 概率校准 | 29 维特征 → 校准后风险 p_hat |
| sweepnet.py / sweepnet_v3.py | 兜底猜点网络 | 73 维约束/BP 特征 → 风险分 |
| v16_terminal.py | 终局确认 | 帧序列 → win/loss（防爆炸动画误判） |
| v17_engine.py / v17_eval.py | 无头评测 | 种子 → 胜率统计 |
| v17_player.py | Arbiter 实机播放 | 屏幕 → 动作 → 记录 |
| bench/bench.py | 离线固定棋盘基准 | 语料 → 逐盘结果 |

## 2. 核心算法要点

### ExactBelief（v11_belief.py）
- 把约束按连通分量分解；每分量做 DFS 枚举所有一致雷布局（上限 400k），得到分量雷数直方图。
- 各分量直方图与自由格超几何分布卷积，得到全局 denom（一致世界总数）与每格精确边际概率。
- 这是与 DavidNHill ProbabilityEngineFast 的 BoxBelief 逐格边缘概率精确等价的实现。

### anytime belief-space planner（v15_planner.py + native）
- 状态 =（一致世界子集 S, 隐藏格掩码 H）；世界用 8×u64 位压缩（≤512 格）。
- eval_action 按观测分组：0 洪泛按（新隐藏掩码 + 新线索字节）分组，非 0 按 clue 1..8 分组。
- 记忆化 expectimax + 分支定界（P(safe) ≤ incumbent 即剪枝）；安全闭包宏一次转移。
- 精确对称商 D4（正方形）/ 4 种（矩形）；anytime：每完成一个根动作给出可证下界。

### 校准器（v12_3_calibrator.py）
- 29 维特征（后验统计 + 纹理）→ 64→16→1 小 MLP，输出校准后风险，做置信门 + 升级决策。

## 3. 配置与触发

cfg_v17_nf_*.json 关键项：
- anytime_dp / anytime_worlds_cap / anytime_time / anytime_nodes：规划器开关与预算。
- extended_budget / fast_accept_p：ExactBelief 超时后的扩展求解与快速接受门。
- policy（baseline / tie_zexact）、fallback_policy（calibrated）：平局策略与兜底。
- first（首击坐标）、opening（arbiter=首击必安全）。

## 4. 复现基准

```
bench/bench.py --corpus <expert_zero|expert_safe|expert_easy|expert_hard_ng|expert_dense|beginner|intermed> --boards N --workers 4 --mode nf
```
语料位于 bench/corpus/（7 套固定题集，SHA256 可查）。同盘配对 McNemar 比较请用相同 board_id。

## 5. 已知边界

- 专家盘约 79% 猜点 denom>65536（中位 ~1.9e86），这些退回贪心 pmin + 校准 MLP，不做精确规划。
- 深度≥2 精确值在本机 4C/8T 算力下单猜 30–60s，无法支撑 1000 盘基准。
- rollout（精确后验采样 POMCP）在开发语料上为负结果，默认关闭。
