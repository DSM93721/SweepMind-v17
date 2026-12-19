# V17 / R-3 无猜题集评测报告（2026-12-19）

## 摘要

补齐了 v16 报告里写的『首要缺口』：官方 BoardHunter 无猜语料从零编译成功并生成，跑完冻结 v16。

| 题集 | n | v16 胜/负 | 胜率 | Wilson 95% | asciibits | DavidNHill | Simon Tatham |
|---|---:|---:|---:|---|---:|---:|---:|
| expert_easy | 1000 | 999/1 | 99.9% | [99.44, 99.98] | 100% | 100% | 100% |
| expert_hard_ng | 200 | 199/1 | 99.5% | [97.22, 99.91] | 100% | 100% | 51.5% |
| expert_dense | 200 | 130/70 | 65.0% | [58.16, 71.27] | 66.5% | 69.5% | — |

v16 的**逻辑闭环基本完整**（expert_easy 99.9%、expert_hard_ng 99.5%，只差 1 盘各 1 个）；
expert_dense 65.0% 与公开最强同带略低（asciibits 66.5%、DavidNHill 69.5%）。

## 1. 工具链修复（本次核心工程成果）

- 原状：generator 是纯 Rust（依赖 path 的 minesweeper_solver），Windows 缺 MSVC link.exe；GNU target + zig 链接失败于 `-l` 无搜索路径。
- 本次：
  - `winget install MartinStorsjo.LLVM-MinGW.UCRT`（装到 WinGet Packages，llvm-mingw-20261215-ucrt-x86_64）。
  - 用 GNU target + LLVM-MinGW 的 `x86_64-w64-mingw32-gcc.exe` 作 linker。
  - Rust GNU target 的 std link 规格要 `-lgcc_eh`/`-lgcc`，LLVM-MinGW 用 compiler-rt 无这两个；
    造 `mingw_shim/`: libgcc.a ← libclang_rt.builtins-x86_64.a；libgcc_eh.a ← x86_64-w64-mingw32/lib/libunwind.a。
  - 成功：`cargo build --release --target x86_64-pc-windows-gnu` → corpus_generator.exe。
- 生成（BoardHunter 默认种子，顺序 id）：
  - expert_easy.txt 1000, sha256 AA7FC88686826A4D…
  - expert_hard_ng.txt 200, sha256 DAF1D41894D3BA1B…
  - expert_dense.txt 200, sha256 6DFE5D3202E753C2…
  - 格式与 v16 `load_text_corpus` 完全一致：`w h m sx sy` + `x,y` 雷坐标。

## 2. 评测方法

- frozen v16（零改动）：`v16_web_worker.py` + `v16_benchmark_pilot.play_board`，NF，`cfg_v16_nf_expert.json`。
- 4 线程：expert_easy 分 2 chunk(500+500)，hard_ng 200 单 chunk，dense 200 单 chunk。
- 输出：`v17_noguess/runs/noguess_expert_easy*.jsonl` 等；summary: `noguess_summary_all.json`。

## 3. 两个 loss 的根因（不是逻辑闭包缺口）

**expert_hard_ng #100**：4 线程下 ExactBelief 1s deadline 卡边界（诊断时 0.99s 刚好完成，pmin=0 有 20 个）。
单线程复跑 → win（0 猜）。→ 并发竞争导致超时。

**expert_easy #359**：1s ExactBelief 超时 → 校准返回 pbest=0.095 ≤ fast_accept_p 0.12 → `confident=True` → **跳过 8s escalation** → 直接 latent_intuition 猜。
把 fast_accept_p 强制为 0 后：state opened=109 的 escalation 成功（3.1s，pmin=0 有 4 个）→ 到 opened=119 → 1s 失败 → 8s escalation 也失败（正好 8.0s）→ 仍回退 intuition → 负。
→ 根因是 ExactBelief 组件枚举耗时超预算；confidence gate 只是在第一次超时后掩盖了『该升级没升级』。

## 4. 建议（V17）
- `fast_accept_p` 的逻辑：ExactBelief 超时（probs=None）时不应因 calibrated pbest 小就跳过升级 —— 可把 escalation 改为『超时即必试』。
- 或提高枚举性能/限额（组件枚举 memo、bit-level pruning）。
- expert_dense 65.0% vs asciibits 66.5%：与『猜点质量』主线一致，仍靠 R-1。

## 5. 工件
- `v16_web_work/v17_noguess_eval.py` 评测入口; `v17_noguess_diagnose.py` 复现 loss 状态诊断; `v17_noguess_escalation_probe*.py` 升级探测
- `v16_web_work/v17_noguess/` : corpora, runs, summary, logs
- `v16_web_work/mingw_shim/` : libgcc / libgcc_eh shims
- `v16_web_work/cargo_build_mingw4.log` 成功构建日志