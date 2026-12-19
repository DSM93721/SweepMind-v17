# R-1b 决定性证据：自由格因子化可让 planner 覆盖 ~100%（2026-12-19）

## 测量（120 个专家猜点状态，冻结数据）

- **75%（90/120）** 的专家猜点状态 denom > 8192 → 精确 anytime-POMDP 不可达。
- 其中 **99%（89/90）的 frontier 世界数 ≤ 8192**，100% ≤ 65536。
- 全 denom 高达 ~10^87，而 frontier 世界数仅 12–4860。
- 爆炸**完全来自自由格组合** comb(f0, k)（f0 最高 450），frontier 分量枚举很小。

示例（expert_zero #7）：denom ≈ 1.8e87，frontier 世界数 = **66**，f0 = 426，2 个分量。

## 结论

R-1a（枚举加速）+ gate-off 只把 V17+C 推到 expert_zero 51.5% / expert_safe 35.6%（vs 基线 +2/+6，ns），
因为 planner 仍够不到那 75% 的大 denom 状态。**真正的胜负手是 R-1b：把自由格作为可交换的『exterior 池』从 planner 状态里因子化**，
让状态从『frontier 赋值 × 自由格组合』压缩为『frontier 赋值 × 自由雷计数』。

## R-1b 设计（下一步实现）

1. 世界枚举：`enumerate_world_masks` 改为只枚举 frontier 分量赋值（每分量 assignments 的组合，量级 = frontier 世界数 ≤8192）。
2. 状态表示：(frontier 赋值 S, 已开格, 自由雷计数 k)。自由格不单独实例化。
3. 转移：
   - 点 frontier 格：按现有观测分组（与自由格无关，因为自由格不邻任何已开数字）。
   - 点自由格：命中概率 = k/f0（k = R − 该 frontier 赋值下已定雷数）；若安全，其观测（数字/零区）由『自由区内邻雷数』决定 → 需要保留自由区的空间结构（网格上做，而非纯计数）。
4. 难点：自由格点击后的观测会暴露其邻域雷数，把部分自由格变成新 frontier。需要『自由区 + 边界』的惰性展开，而不是简单可交换池。
5. 建议先做**纯 frontier 简化版**（自由格点击用解析式 pmin 近似），测 win-rate 上限，再决定是否上 Rust 完整版。

## 附：V17+C 基准（expert，1000 盘 NF，同 board_id 配对）

| 题集 | v16 基线 | V17+C | 差 | McNemar p | intuition | 耗时 s |
|---|---:|---:|---:|---:|---:|---:|
| expert_zero | 513 | 515 | +2 | 0.754 | 7 | 1425.3 |
| expert_safe | 350 | 356 | +6 | 0.070 | 3 | 1078.3 |

（DavidNHill 目标：expert_zero>52.2% = 522；expert_safe>38.3% = 383。尚差 −7 / −27。）