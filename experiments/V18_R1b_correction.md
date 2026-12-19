# 纠正：R-1b 真实世界数（2026-12-19）

上一轮 `active_count` 公式漏乘 comb(bfree,kb)，低估了真实值。纠正后：

| 上限 | 覆盖率（大 denom 状态）|
|---:|---:|
| 8192 | 10% |
| 65536 | 21% |
| 1M | 40% |
| 8.4M | 68% |

真实活跃区世界数（frontier 分量 × boundary-free 雷子集）中位 **183.5 万**，最大 **3.9e14**。

## 结论修正

- boundary-free（≤35 格）自身也按 2^bfree 爆炸（2^35≈3.4e10），不能简单显式枚举。
- 干净的多步因子化比预期难得多：boundary-free 的雷态影响 frontier 观测，不能被池化。
- **asciibits/DavidNHill 其实也没有对 75% 大 denom 状态做多步精确值**（DavidNHill BFDA 阈值仅 4000 解，我们已是 8192 世界）。

## 战略调整

- 近端追上 DavidNHill 的**更现实杠杆是 R-2 复合平局**（progress%/secondary-safety），不是完整因子化。
- 多步因子化留作远期（需 bound 层结构建模 / 惰性展开，研究级）。