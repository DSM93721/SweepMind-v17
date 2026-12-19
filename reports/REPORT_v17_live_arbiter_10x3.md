# V17 本地 Arbiter 实测（NF，初/中/高各 10 局）

时间：2026-12-19 10:14–10:18（Asia/Shanghai）；本机 Minesweeper Arbiter 0.52.3（Desktop\arbiter）。
程序：`v17_player.py`（= v16_player + gate-off）；配置 `cfg_v17_nf_{beginner,intermediate,expert}.json`；NF（无旗）。

| 档位 | 胜-负 | 胜率 | Wilson 95% | 胜局均值 s | 该档总耗时 s |
|---|---:|---:|---|---:|---:|
| 初级 | 10-0 | 100.0% | [72.2, 100.0] | 1.51 | 17.2 |
| 中级 | 9-1 | 90.0% | [59.6, 98.2] | 6.20 | 59.5 |
| 高级 | 4-6 | 40.0% | [16.8, 68.7] | 22.19 | 145.2 |
| **合计** | **23-7** | **76.7%** | **[59.1, 88.2]** | | **221.9** |

- 0 error / 0 fatal；`intuition` 动作 0（gate-off 生效：回到精确路径）。
- 高级 4 个胜局时长 21.4 / 21.7 / 20.7 / 25.0 s。
- 样本很小（每档 n=10，CI 很宽）；新随机盘、无配对基线，只能作冒烟级观察，不能与 v16 的历史大样本胜率做因果比较。

数据：`live_v17_arbiter/nf_{beginner,intermediate,expert}/`（status.json、events.jsonl、games/*.png）
日志：`live_v17_beginner.log`、`live_v17_intermediate.log`、`live_v17_expert.log`