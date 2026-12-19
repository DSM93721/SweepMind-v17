# 版权与出处说明 (Attribution & Provenance)

## 1. 代码来源与归属

本仓库（SweepMind 扫雷求解器）由本机通过 DeepSeek 助手在 2026-12-15 至 2026-12-19 期间
多轮会话迭代开发（v1 → v22）。依据 DeepSeek《用户协议》第 4.2 条：用户提交的输入与由此
生成的输出的权利、所有权和利益均归属于用户，并可将输入与输出用于个人使用、学术研究、
衍生产品开发、训练其他模型（如模型蒸馏）等广泛场景。因此本仓库的生成代码归项目作者所有，
可在 MIT 许可下分发。

## 2. 第三方代码（MIT）

- **DavidNHill / JSMinesweeper**（https://github.com/DavidNHill/JSMinesweeper）为 MIT 许可。
  本仓库的 V18 移植（v18_boxbel.py、v18_risk.py、v18_lookahead.py、v18_pseudo.py、v18_enum.py、
  v18_5050.py 及 ref_davidnhill/ 目录内 Java 参考源码）是对该求解器机制的移植/改编，
  依据 MIT 许可分发，原始版权归 DavidNHill 及其贡献者所有。

## 3. 其他依赖

- 求解器运行时依赖 numpy、Pillow、pywin32（仅实机 Arbiter 播放层需要）。
- native/sweep_enum.dll 由 native/src/lib.rs（Rust，含 C ABI）编译；源码随附。
- 数值权重（sweepnet_v3_weights.npz 等）为本项目自训，随 MIT 许可分发。

## 4. 不含的内容

本仓库已剔除：本地绝对路径、开发者实名、会话日志、会话 ID、调试脚本与实验运行数据。
如需追溯完整实验证据，请见项目内部交付目录（未开源）。
