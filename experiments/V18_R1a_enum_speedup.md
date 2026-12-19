# V18 R-1a 完成：ExactBelief 枚举 C 加速（2026-12-19）

## 成果

- 把 v11_belief._enumerate_component（纯 Python DFS+传播）移植为 C bitset 内核（native/sweep_enum.c -> native/sweep_enum.dll，LLVM-MinGW gcc 编译，零 Rust 依赖）。
- v18_enum.py ctypes 封装 + v11_belief 内置快速路径（V18_DISABLE_C=True 可强制回退 Python 做对照）。

## 实测（本机冻结证据）

| 指标 | Python | C | 加速 |
|---|---:|---:|---:|
| 组件枚举（board359 43 变量分量，20717 节点）| 5.78s | 0.053s | 109x |
| ExactBelief 端到端（board359 opened=109 状态）| 3.35s | 0.37s | 9x |
| board359 整盘（无猜盘，之前 62.4s）| 62.4s | 6.7s 0 猜 | 9x |

- 正确性：denom 与参考值精确相等；C 与 Python 的 denom/probs 完全一致；15 个真实 expert_zero 状态回归 0 mismatch；节点数一致（20726）。
- 之前那个 54.7s / 248,619 节点的状态现在默认 ext=8 秒级解决。

## 意义

- ExactBelief 不再因 wall-clock 超时退回校准 MLP，精确 pmin==0 的逻辑闭包在预算内总是可达。
- 这是 R-1（自由格/exterior 因子化）的地基。
- 预期：随机题集 intuition 回退 -> 0，专家级猜点质量提升（待 1000 盘配对基准复核）。

## 文件

- v18_enum.py、native/src/sweep_enum.c、native/sweep_enum.dll、v11_belief.py（已改）。