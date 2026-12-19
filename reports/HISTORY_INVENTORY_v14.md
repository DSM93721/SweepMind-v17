# 历史扫雷模型与 Arbiter 评测资料总清单（v14 接手盘点）

日期：2026-12-18。范围：本机 `<USER>` 下的 Desktop、Documents、Downloads、`.dsh`、`.agents`、`ansel`。用文件名正则 `minesweep|mine.?sweep|sweepnet|sweepmind|arbiter|HI-SCORE` 递归搜索，共命中 692 条（659 文件、33 目录）；工作区 `deliverables/` 之外的命中只有 `Desktop\arbiter` 的 live 环境（49 条，含目录）和 `Downloads\arbiter.zip`。没有发现其他独立的扫雷模型或评测项目。原始命中见 `report_assets/whole_user_search.csv` 与 `whole_user_search_summary.json`。

## 1. 六个去重后的训练模型工件（全部历史）

全 `deliverables/` 共 124 个 `.npz`（其中大量是数据集、候选权重和实验缓存）；按文件名含 `weight` 或 `calibrator` 得到 73 份拷贝，按 SHA-256 去重为 **6 个不同模型**（`report_assets/history_model_inventory.json`）。

| 模型 | 大小 | SHA-256 前缀 | 来源/作用 |
|---|---:|---|---|
| `sweepnet_weights.npz` — SweepNet v1 | 39,458 B | `61ed9549…` | 49→96→48→1 MLP；v1 风险猜点回退 |
| `sweepnet_v2_weights.npz` — SweepNet v2b | 76,962 B | `ab094494…` | 49→128→96→1；精确后验软标签；exact/fallback |
| `sweepnet_v2a_weights.npz` — SweepNet v2a | 76,962 B | `f6bc174c…` | 与 v2 集成的第二个权重 |
| `sweepnet_v3_weights.npz` — SweepNet v3 | 210,615 B | `734d565f…` | 73 维约束/BP 特征，73→256→128→1；自 v9 起回退 |
| `v12_1_calibrator.npz` — IntuitionCalibrator | 8,394 B | `17668a3c…` | 29→32→16→1；精确后验软 BCE 概率校准 |
| `v12_3_calibrator.npz` — IntuitionCalibrator large | 14,282 B | `b0cfb781…` | 29→64→16→1；3.89×训练状态；v13 配置的实际后备 |

模型定义与训练脚本：`sweepnet.py`, `sweepnet_v3.py`, `fb_features.py`, `bp_solver.py`, `train_sweepnet*.py`, `train_v12_3_calibrator.py` 等；v1/v2 权重原始位置在 `deliverables/Minesweep_AI_project/`。v11 之后的主要“决策模型”不是新权重，而是解析精确后验 `ExactBelief` + 确定性策略（`v11_belief.py`, `v11_policy.py`），以及 v14 新增的小世界精确 POMDP 残局规划 `v14_endgame.py`。

## 2. 各代策略/模型演进与主要基准（来自各代 README/审计）

| 版本 | 主要方法 | 当时的主要真实/虚拟结果 |
|---|---|---|
| v1 / project | 约束闭包 + SweepNet v1 猜点；Windows Minesweep 5.0 | 原一小时实机 Expert 0 胜 / 39 负 / 1 error；虚拟精确后验 14/40 对 v1 0/40；v2 集成 AUC 0.6197 |
| v2 | 精确后验 + SweepNet v2/v2a 软标签 | 40 种子 virtual：精确 14/40，纯 NN 0/40 |
| v3 | 精确后验接入真实玩家，1.5 s 枚举预算 | 真实 Expert 10 局 3 胜 7 负；验证 16/40；后训 29/40 |
| v4 | 批量安全波、感知加速、同规则虚拟盲验 | 真实 Expert 10 局 5 胜 5 负；盲验 35/80，后训 43/80 |
| v5 | 首次 Arbiter 0.52.3 三档；修正首击只保一格安全 | 真实初/中/高各 10：10/10、8/10、5/10（高级审计纠错后） |
| v6 | BitBlt 快读屏；竞速目标 C；degree 平局；首击改近角 | 20/20/20：15、17、6 胜；胜局均值 2.281 / 8.731 / 24.902 s |
| v7 | quiet_s 0.18→0.09；同帧跳过分类；缓存 origin | 14、18、7 胜（各 20）；胜局均值 1.890 / 5.976 / 19.887 s |
| v8 | quiet_s 0.06 延迟极限；高级 q06 出现一次观察门 error 后 q09 续测 | 初/中各 20：17、14 胜；高级 20 次尝试 8 胜 11 负 1 error |
| v9 | SweepNet-v3 回退（73 维 BP/约束特征） | 真实每档 20：19、13、3 胜（35/60）；虚拟盲验 160/500 vs 138/500 |
| v10 | 反馈预算 2.0 s、回退预算消融；修平局通道 bug | 真实每档 20：18、15、8 胜（41/60） |
| v11 | ExactBelief（完整后验/条件零概率/后验采样）、tie_zdeg；风险折中探索被否定 | Expert 100：35 胜 65 负；独立同种子未显著超 baseline |
| v12 | 潜状态概率云、直觉校准器、1s 快解→置信门→8s 升级 | Expert 50：12 胜 38 负（24%）；virtual 132/400、122/400 |
| v12.1 | 修 `sample_worlds` 漏 proven 雷；29 维校准器+硬证据钳制 | Expert 50：13 胜 37 负（26%）；virtual ≈ v12 +2/800 |
| v12.2 | 置信门控双过程重组，去掉精确路径的云采样 | Expert 50：17 胜 33 负（34%）；virtual 263/800 |
| v12.3 | 3.89× 校准训练、64 隐层、三档真实各 100 | 75 / 82 / 38 胜 =195/300（65.0%） |
| v12.4 | 后验 3BV + elapsed gate 的 rush 控制器 | 各 20 局：16 / 16 / 6 =38/60；真实pace触发0次 |
| v13 | 角点首击、初级精确 pmin 内 `tie_zexact`、关闭 pace、终局即停 | 各 100：**84 / 78 / 40 =202/300（67.33%）**；虚拟独立配对 +2.95/+2.15/+5.13pp；三档最快本地记录 0.16 / 2.90 / 12.90 s |
| **v14** | 继承 v13；新增小世界精确 POMDP 残局规划；F（右旗+中键 chord）与 NF 双模式真实玩家 | 见本目录 `README_v14_交付说明.md`、`report_assets/v14_metrics.json`、`official_v14_*` |

说明：各代真实局来自不同随机盘面/不同局数，表中跨代差异只能描述，不是同盘因果。v5–v13 的显式“虚拟同种子”对照与负结果见各代 README。

## 3. Arbiter 评测环境与原始证据

- **live 安装**：`<DESKTOP>\arbiter`，Minesweeper Arbiter 0.52.3（`version.txt`）。`arbiter.dat` 的 `[CHEAT MODE]` 全部为 0；`ms_arbiter.exe`；`stats.dat`, `statszini.dat`, `textstats.csv`；`HI-SCORE Beg/Int/Exp_*.avf` 本地记录；`replays/` 存 NF 回放（文件名 `Beg_NF…` / `Int_NF…` / `Exp_NF…`），`replays2/` 存 FL 回放（`…_FL_…`，本次 v14 首次产生真实 FL 文件）。
- **旧评测副本**：`deliverables/Minesweep_AI_v10/arbiter_env`（v5 起沿用，另见各代证据包）；v14 未修改 binary/cheat 设置。
- **每代原始终局证据**：`deliverables/Minesweep_AI_v*/official_*`（events.jsonl, status.json, games/*.png），早期 `real_run*`；v13 的 `_arbiter_before/`、`_arbiter_after_v13/` 与 `report_assets/v13_record_changes.json`；v14 的 `_arbiter_before_v14/`、`_arbiter_before_official_v14/`、最终 `_arbiter_after_v14/` 与 `report_assets/v14_record_changes.json`。
- **统一审计材料**：各代 `verify_v*.py`、`report_assets/v*_metrics.json`、`SHA256SUMS*`、`_work/` 下的同种子虚拟结果/配置/日志、`FREEZE_v*.json`。v13 独立评析：`deliverables/SweepMind_v13_独立评析.md`。
- **全机搜索结果**：692 条、无其他扫雷项目；`report_assets/whole_user_search.csv`。

## 4. v14 接手时 v13 的本地最高记录（用于对照）

来自 `deliverables/Minesweep_AI_v13/report_assets/v13_record_changes.json`：最快时间 Beg **0.16 s** (3BV4)、Int **2.90 s** (3BV46)、Exp **12.90 s** (3BV134)；最高 3BV/s Beg 25.30、Int 17.34、Exp 13.36。v14 初始快照 `_arbiter_before_v14` 保留了 42 个当时 HI-SCORE 文件。
