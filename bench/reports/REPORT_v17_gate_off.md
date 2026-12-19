# V17 候选修复：ExactBelief 超时 ⇒ 强制 escalation（2026-12-19）

## 结论

在上一轮 R-3 无猜题集评测（expert_easy 999/1000、expert_hard_ng 199/200）的 2 个 loss 上，
发现根因不是逻辑错误，而是：1s ExactBelief 超时后，calibrated 的 pbest ≤ fast_accept_p(0.12) 被判为
`confident` → 跳过 8s escalation → 直接 latent_intuition 猜。

**候选修复（纯参数，不改 frozen 源码）：** `fast_accept_p=0.0, fast_accept_high_p=0.0`（超时即必试 escalation）
**+ `extended_budget=120`**。

| board | 基线 | gate_off ext8 | gate_off ext30 | gate_off ext120 |
|---|---|---|---|---|
| expert_easy #359 | loss (4 intuition) | loss (1 guess, 14.3s) | loss (1 guess, 36.4s) | **win 0 猜 62.4s** |
| expert_easy #876 | win (1 guess) | **win 0 猜 2.2s** | win 0 猜 1.9s | — |
| expert_easy #929 | win (3 guesses) | **win 0 猜 9.6s** | win 0 猜 11.0s | — |
| expert_hard_ng #100 | loss (3 intuition) | **win 0 猜 3.1s** | win 0 猜 1.7s | — |

→ 预期（仅这 4 盘受影响；其余 1196 盘从未进入 guess/probs-None 分支，完全不变）：
- expert_easy: **1000/1000 = 100%** (was 999)
- expert_hard_ng: **200/200 = 100%** (was 199)
- 即 v16 + gate-off + ext120 追平 asciibits / DavidNHill 的无猜成绩。

## 根因量化（easy#359）
- opened=109 状态：ExactBelief 1s 失败，8s escalation 成功（3.1s，pmin=0.0，4 个必安全格）。
- opened=119 状态：ExactBelief limit=400000 deadline=30s → BeliefLimit（time 30.0s）；
  deadline=120s 时 **54.7s 完成，nodes=248619 < 400000，pmin=0.0，nzero=3**。
- 所以是时间预算不够（不是 node 上限、不是逻辑漏洞）。
- `extended_budget=120` 后 359 → 0 猜胜。

## 费用提醒 / 下一步
- gate-off + ext120 会让所有 ExactBelief 超时的状态都跑最多 120s：对随机 corpus（expert_zero/safe）
  可能显著变慢（需要测）。建议先小样本量一下：gate_off 在 expert_zero 前 100 盘。
- 若太贵，可以折中：只对『ExactBelief 超时 (=probs None)』的 state 强制 escalation，且在 confidence gate 之外单独判断；
  并限制 ext 预算按状态自适应。

## 工件
- `v16_web_work/v17_gate_off_probe.py`（4 盘 gate_off ext8/ext30）
- `v16_web_work/v17_noguess_359_probe.py`（359 state 节点/时限诊断）
- `v16_web_work/v17_gate_off_359_ext120.py`（ext120 → win）
- 基础结果见 `v16_web_work/v17_noguess/REPORT_v17_noguess.md`