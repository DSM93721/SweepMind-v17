# 冲击「全球最强扫雷模型」路线图（V18 战略）

日期：2026-12-19。目标：在公开同口径 benchmark 上可验证地超过 asciibits 与 DavidNHill，成为专家级胜率最强。

## 0. 现状基准（本机冻结 V16/V17 实测）

| 题集 | V16 | V17(gate-off) | asciibits | DavidNHill | 差距(需追) |
|---|---:|---:|---:|---:|---:|
| beginner | 97.5% | — | 96.3% | 96.8% | 已领先 |
| intermed | 88.1% | — | 86.9% | 86.7% | 已领先 |
| expert_zero | 51.3% | 51.0% | 49.3% | **52.2%** | −0.9pp |
| expert_safe | 35.0% | 35.6% | 34.0% | **38.3%** | −2.7pp |
| expert_easy | 99.9%→100% | 100% | 100% | 100% | 持平 |
| expert_hard_ng | 99.5%→100% | 100% | 100% | 100% | 持平 |
| expert_dense | 65.0% | 65.0% | 66.5% | **69.5%** | −4.5pp |

结论：初级/中级已世界级；**真正的战场是专家级大 denom 猜点质量**（expert_safe −2.7pp、expert_dense −4.5pp）。

## 1. 唯一瓶颈：自由格组合爆炸（大 denom 猜点）

V16 精确 anytime-POMDP 只覆盖 ~19% 专家猜点（denom≤8192）；79% 的 denom>65536（中位 ~1.9e86），
这些全退回『贪心 pmin + 校准 MLP』。asciibits/DavidNHill 都通过把自由格作为『exterior』解析式处理来绕过它。

## 2. 路线（按期望收益/成本排序）

### R-1（P0，决胜杠杆）自由格 / exterior 因子化 + 枚举加速
- 现在：planner 状态=(一致世界集 S, hidden)，S 含自由格组合 → denom 爆炸。
- 目标：状态=(frontier 分量赋值 × 自由雷计数分布)，自由格按可交换『池』解析式转移 → 把多步精确价值从 19% 推到 50–80%。
- 同时把 `v11_belief._enumerate_component`（纯 Python DFS）移植到 Rust bitset+log-space，
  把 easy#359 那种 54.7s 状态压到亚秒 → 预算内可达的精确状态更多。
- 这是**真正可写进论文的差异化**：公开求解器没有『大 denom 下的精确多步价值』。

### R-2（P1）『best option』复合平局（progress% + secondary-safety）
- 纯 entropy 平局已证伪（R-2 消融 −0.8pp）。DavidNHill 的平局是 progress%/secondary-safety 的复合，不是纯熵。
- 用现成的 `flood_value_stats`（已实现）+ `secondary_scores`（已实现）做 blended tie-break，固定棋盘配对 McNemar 验证。

### R-3（P2）价值蒸馏 CNN
- 用 ≤8192 的精确 planner 当 oracle 生成 (state→value) 标签，训练 30×16 板面 CNN，泛化到 80% 大 denom 猜点。

### R-4（P3）速度 / 3BV（若目标是榜单最快胜局）
- chord 进 planner、pace 控制、开局优化。

## 3. 迭代闭环与统计协议

- 单变量消融 → 固定棋盘(4000–10000 盘) 配对 McNemar + Wilson + bootstrap → 采用/否决 → 记录。
- 负结果也固化（R-2 熵平局、v15 rollout 均已否决），避免重复烧算力。
- 单一事实来源：本文件 + 各 `REPORT_v17_*.md` + `FREEZE_v17.json`。

## 4. 本机资源/权限（已具备）

- 权限：danger-full-access、无审批弹窗、CUA 桌面/截图/键鼠、系统输入。
- 工具链：LLVM-MinGW UCRT（winget 已装）、corpus_generator.exe（bench/tools）、Rust planner DLL。
- 语料：7 套固定题集（4 随机 + 3 无猜，bench/corpus）。
- 硬件：4C/8T CPU，8GB RAM；磁盘已清理释放 ~3.7GB。
- 待补：若做 CNN 训练需确认有无 GPU（当前未核）；更大统计样本直接扩 corpus 即可。