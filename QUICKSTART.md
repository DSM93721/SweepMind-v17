# SweepMind V17 — 操作手册（QUICKSTART）

适用对象：刚 clone 本仓库、想验证或复现成绩的人。
**不需要安装 Minesweeper Arbiter。** 离线评测器（bench/bench.py）和 7 套固定语料（bench/corpus/）
都在仓库里；只有“实机播放”（v17_player.py）才需要本机的 Minesweeper Arbiter 0.52.3。

## 1. 环境要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows x64（推荐；仓库自带 Windows 版 native/target/release/sweep_core.dll） |
| Python | 3.10+ |
| 依赖 | numpy（python -m pip install numpy） |
| 仅实机播放 | Pillow + pywin32 + 本机安装 Minesweeper Arbiter 0.52.3（Windows） |
| 非 Windows | 自带 DLL 不能加载；需要 cd native && cargo build --release。目前未经验证 |

## 2. 三步 smoke test（约 1 分钟）

    git clone https://github.com/DSM93721/SweepMind-v17.git
    cd SweepMind-v17
    python -m pip install numpy

    python bench\verify_v17_runtime.py
    # 期望：
    #   v15_native.available(): True
    #   Rust planner ready

    python bench\bench.py --corpus expert_safe --boards 20 --workers 2 --mode nf --out out\smoke
    # 期望：NATIVE_PLANNER available … ALL_DONE
    # 输出在 out\smoke\nf_expert_safe*.jsonl；每行的 "error" 应为 null

## 3. 完整复现（各 1000 盘）

    python bench\bench.py --corpus expert_zero --boards 1000 --workers 4 --mode nf --out out\zero
    python bench\bench.py --corpus expert_safe --boards 1000 --workers 4 --mode nf --out out\safe

结果文件每行一张盘，含 board_id / result(win|loss) / guesses / intuition /
planner_dp_actions / duration_s / error。

汇总（PowerShell 里用 python 读）：

    python -c "import json,glob; rs=[json.loads(l) for f in glob.glob(r'out\safe\*.jsonl') for l in open(f,encoding='utf-8') if l.strip()]; print('n',len(rs),'wins',sum(r['result']=='win' for r in rs),'errors',sum(1 for r in rs if r.get('error')))"

## 4. 也可以用种子跑虚拟评测

    python v17_eval.py --config cfg_v17_nf_expert.json --seeds 230000 230200 --workers 8 --out out\eval.json

## 5. 想接自己的 harness

v17_web_worker.py 是纯决策 worker（stdin/stdout JSON lines）：

    {"cmd":"init","params":{…cfg 内容…},"level":"expert","rows":16,"cols":30,"mines":99}
    {"cmd":"move","grid":[…480 个 int，-2=隐藏…],"flagged":[]}

返回的 kind 有 logic_wave / exact_safe_wave / guess / latent_intuition / flag_wave / chord_wave。

## 6. 常见问题排查

| 现象 | 原因 | 处理 |
|---|---|---|
| native planner unavailable: sweep_core.dll missing… | DLL 不在 / 平台不对 | 确认 native\target\release\sweep_core.dll 存在；非 Windows 需自己编译 |
| ModuleNotFoundError: numpy | 没装依赖 | python -m pip install numpy |
| bench.py 报 native planner unavailable | 缺 DLL（v17 修复后 bench 会 fail-fast） | 别加 --allow-fallback-without-planner；先修 DLL |
| v17_player.py 找不到窗口 / 缺 win32gui | 实机玩家需要 Windows + Pillow + pywin32 + Arbiter | 跑离线 bench 即可；实机是可选路径 |
| 想跑 50×50（large_50） | 求解核心最多 512 格 | 不支持 |
| error 字段非 null | 某个盘出错 | 把该行 JSON 留下提 issue |

## 7. 数字怎么读（别踩坑）

- 仓库内固定语料（bench/corpus/，各 1000 盘）：expert_zero ≈ 51%、expert_safe ≈ 35.6%
  （v17 的读数；你自己的重跑可能因机器/并发有 ±1–2pp 浮动）。
- 与 asciibits / DavidNHill 的公开对比用的是**另一套**官方 BoardHunter 语料
  （expert_rand_zero / expert_rand_safe，目前不在本仓库内）：V17+C 511/360、
  asciibits 493/340、DavidNHill 522/383。**两套语料的数字不要混着比。**
- 同盘配对 + McNemar 才算有效比较；1000 盘的标准差约 1.5pp。

## 8. 仓库里“没有”的东西

- Minesweeper Arbiter 本体、实机截图 / events.jsonl / 原始评测 JSONL 没有开源；
  只能通过上面的 bench 自己复现离线结果。
- docs/demo/ 是**录像回放**（静态页面），不是实时求解器。

## 9. 官方外部语料（expert_rand_*）与“V17+C”

仓库现在也包含官方 BoardHunter 随机语料（各 1000 盘，可离线复现）：

- bench/corpus/expert_rand_zero.txt（SHA-256 8ab5b4bf084ad8df4045e571ea61deeac05d98ef3e2712dd9d613ae128c3430d）
- bench/corpus/expert_rand_safe.txt（SHA-256 264220cd41472cb39c0329092ec0a88628feb3065cda7500d1ab123170970263）

以上 SHA-256 为 git blob（LF）口径；仓库已带 .gitattributes 强制 bench/corpus/*.txt 保持 LF，
因此正常 checkout 后本地文件 hash 与之一致。若被转成 CRLF，本地 hash 会变，属正常。

运行（plain V17）：

    python bench\bench.py --corpus expert_rand_zero --boards 1000 --workers 4 --mode nf
    python bench\bench.py --corpus expert_rand_safe --boards 1000 --workers 4 --mode nf

说明：这复现的是当前快照的 plain V17 在官方语料上的结果。“V17+C”（R-1a C 枚举 + gate-off，
得到 511/360 的那个变体）目前不是本仓库里的单一 config 开关；其存档基线被 compare_v18.py /
counterfactual_analysis.py 引用。要复现 V17+C，需把 experiments/ 加入 sys.path 并恢复 C 枚举入口。
