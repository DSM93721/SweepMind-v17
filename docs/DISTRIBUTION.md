# 分发与发布 — 这个扫雷小游戏还能发到哪儿（免费渠道 × 自动化程度）

> 目标：让更多玩家**免费、零门槛**地打开 `SweepMind Play`（浏览器扫雷引擎 + 精确概率 + 白话解释 + 复盘）。
> 本文档说明：已上线哪些渠道、还有哪些免费渠道、我能自动做到哪一步、以及**为什么不能全自动**。

---

## 0. 已经上线的（无需再做）

| 渠道 | 链接 | 自动化 |
|---|---|---|
| 🎮 GitHub Pages（中文） | https://dsm93721.github.io/SweepMind-v17/play/ | ✅ 已全自动 |
| 🌐 GitHub Pages（English） | https://dsm93721.github.io/SweepMind-v17/play/index_en.html | ✅ 已全自动 |
| 🏠 落地页（Play / Replay / 下载） | https://dsm93721.github.io/SweepMind-v17/ | ✅ 已全自动 |
| 📺 回放 demo | https://dsm93721.github.io/SweepMind-v17/demo/ | ✅ 已全自动 |
| ⬇ 离线包（Release 附件） | https://github.com/DSM93721/SweepMind-v17/releases/download/v17.1/SweepMind-Play-v17.1.zip | ✅ 已全自动 |
| ⬇ 离线包（Pages 镜像） | https://dsm93721.github.io/SweepMind-v17/download/SweepMind-Play-v17.1.zip | ✅ 已全自动 |
| 🏷️ Release v17.1（中英双语正文 + Assets） | https://github.com/DSM93721/SweepMind-v17/releases/tag/v17.1 | ✅ 已全自动 |
| 🔎 SEO：description / OG / Twitter Card / canonical / sitemap / robots | 见 `docs/play/index.html`、`docs/sitemap.xml` | ✅ 已全自动 |
| 🏷️ 仓库 description / homepage / topics | GitHub 仓库页 | ✅ 已全自动 |

---

## 1. 其他免费渠道 & 我能自动化到哪一步

图例：✅ 已做 / 🟢 有凭据即可全自动 / 🟡 部分自动（自动生成内容，人工粘贴）/ ❌ 需人工（账号、审核、社区规则）

| 渠道 | 免费？ | 需要什么 | 自动化 | 备注 |
|---|---|---|---|---|
| **itch.io**（HTML5 游戏） | ✅ | 账号 + 可选 API key（butler） | 🟢 有 API key 可 `butler push` 全自动；否则 🟡 网页上传 zip | 游戏分发**最对口**的门户；可直接上传我们的 `SweepMind-Play-v17.1.zip`（含 index.html）。本机到 itch.io 连接超时 |
| **Netlify** | ✅ | 账号 + token / 站点 | 🟢 有 token 可用 API / `netlify deploy --prod` | 本机 API 可达（401 = 能连，需鉴权） |
| **Cloudflare Pages** | ✅ | 账号 + API token | 🟢 有 token 可 `wrangler pages deploy` | 本机 DNS 解析 `api.cloudflare.com` 失败（网络受限） |
| **Vercel** | ✅ | 账号 + token | 🟢 有 token 可 `vercel --prod` | 本机连接超时 |
| **Hugging Face Spaces**（Static） | ✅ | 账号 + token | 🟢 有 token 可建 Space + git push | 本机连接超时 |
| **GitLab Pages / Codeberg Pages** | ✅ | 账号 + token | 🟢 有 token 可镜像仓库 + Pages | 适合做「第二份独立托管」 |
| **GitHub Pages（第二仓库/组织）** | ✅ | 已有 GitHub 凭据 | 🟢 可全自动 | 备份/别名，不增加曝光 |
| **jsDelivr CDN** | ✅ | 不需要 | ⚠️ 只能当**源码镜像** | 实测：`.../docs/play/index.html` 以 `text/plain` 返回 → 浏览器显示源码，**不能直接玩**；`sweepmind.js` 正常 `application/javascript` |
| **raw.githack / statically.io** | ✅ | 不需要 | ❌ 本机连不上 | 这类「把 GitHub 原始 HTML 当网页渲染」的服务本机不可达，未验证 |
| **Wayback Machine（存档）** | ✅ | 不需要 | ❌ 本机超时 | 手动 Save Page Now 可留档 |
| **Game Jolt / Newgrounds / Kongregate** | ✅ | 账号 | ❌ 需人工上传/过审 | 门户型 |
| **Poki / CrazyGames / Y8** | ✅（分成） | 申请 + 审核 + 合同 | ❌ | 需要商务流程；适合流量起来后 |
| **Reddit**（r/minesweeper、r/webgames…） | ✅ | 账号 + 社区规则 | ❌ 不能代发（🟡 文案已备好） | 自荐有规则，频率受限，易被当 spam |
| **Hacker News（Show HN）** | ✅ | 账号 | ❌（🟡 文案已备好） | 一次性、看时机 |
| **Product Hunt / Lobsters** | ✅ | 账号 | ❌（🟡 文案已备好） | |
| **中文社区**：V2EX「分享创造」、小众软件、少数派、知乎、B站、即刻 | ✅ | 账号 | ❌（🟡 文案已备好） | 中文文案见下 |
| **Chrome Web Store**（做成扩展/PWA 外壳） | $5 一次性 | 开发者账号 | ❌ | 需要改造成扩展 + 审核 |
| **Google Play / App Store / Steam** | ❌ $25 / $99·年 / $100 | 开发者账号 | ❌ | 不免费；需打包（TWA/WebView/Steam wrapper） |

---

## 2. 为什么不能「全自动」发到所有平台？

1. **账号 & 身份验证**：所有对外发布平台都要注册（邮箱/手机验证码、CAPTCHA、2FA、同意 ToS）。我这边没有这些平台账号，也不应替你去注册/同意条款。
2. **凭据边界**：本机只有 **GitHub** 的 git 凭据（`git credential`）——所以 GitHub Pages / Release / API 我能全自动。Cloudflare / Netlify / Vercel / HF / itch.io 需要各自的 **API token**；没有 token 就无法调用它们的部署 API。
3. **人机验证 / 反自动化**：登录态、reCAPTCHA、二次验证会挡住脚本化流程。
4. **本机网络可达性不一致**（2026-12-21 实测）：`api.netlify.com` 可达（401）；`api.cloudflare.com` DNS 失败；`api.vercel.com`、`itch.io`、`huggingface.co`、`web.archive.org` 超时；`raw.githack.com` 连接失败。**不是平台不可用，而是这台机器到部分外网不稳/不通**——即使有 token，也可能要先解决网络。
5. **平台规则与责任**：商店审核、门户签约、社区自荐规则、版权/隐私声明——这些需要「人」来判断和承担，不能脚本化。
6. **交互式浏览器自动化不可靠**：桌面 CUA 在本机有输入延迟/排队现象（实测过），靠它来驱动登录 + 上传表单不如 API 稳。
7. **反 spam 考量**：自动往多个社区群发同一链接，容易被封号/被当垃圾广告。合理做法是「渠道就位 + 人工挑 2–3 个社区认真发一次」。

> 一句话：**代码和文件层面能自动化的我都自动化了（站点、离线包、SEO、Release、链接校验、文案）；剩下的是「账号 + 身份 + 平台规则」这三个非技术门槛。**

---

## 3. 如果你给 token / 做一次登录，我能立刻继续自动化的

只要提供对应平台的 token（用完可随时撤销），下面每一项我基本都能 5–15 分钟脚本化完成：

| 平台 | 需要你给 | 我会做 |
|---|---|---|
| Cloudflare Pages | `CLOUDFLARE_API_TOKEN` + account id | `wrangler pages deploy docs/play` → 新域名 `*.pages.dev` |
| Netlify | `NETLIFY_AUTH_TOKEN`（+ 可选 site id） | API 创建 site + 部署 zip → `*.netlify.app` |
| Vercel | `VERCEL_TOKEN` | `vercel --prod` → `*.vercel.app` |
| Hugging Face Spaces | `HF_TOKEN` | 建 Static Space + 提交 `docs/play` → `huggingface.co/spaces/...` |
| itch.io | `BUTLER_API_KEY` | `butler push SweepMind-Play-v17.1.zip <user>/sweepmind:html5` |
| GitLab / Codeberg | token | 镜像仓库 + 开 Pages |

> ⚠️ token 等同密码：只放本地环境变量 / 私密渠道，不要贴到公开 issue、截图或聊天群；用完可立刻在平台后台撤销。

---

## 4. 现在就能做的手动步骤（约 5 分钟）

### A. itch.io 上架（最推荐：玩家最可能找到「小游戏」的地方）

1. 注册/登录 <https://itch.io> → **New project**
2. **Kind of project**: `HTML`
3. **Upload files**: 直接上传 `SweepMind-Play-v17.1.zip`（就是 Release 里的那个）
4. 勾选 **"This file will be played in the browser"**；Embed options：viewport 约 `1180 × 900`、勾选 fullscreen button、mobile friendly
5. 粘贴下面「itch.io 文案」；价格选 **No thanks, just take me to the downloads / $0**；Tags：`minesweeper, puzzle, ai, browser, probability`
6. 保存并发布 → 得到 `https://<你的名字>.itch.io/sweepmind-play`

### B. Netlify Drop（不用会命令行）

解压 `SweepMind-Play-v17.1.zip` → 把文件夹拖到 <https://app.netlify.com/drop> → 立刻得到一个 `*.netlify.app` 网址。

### C. Cloudflare Pages / Vercel

连接 GitHub 仓库 → 构建设置留空 → **输出目录**填 `docs/play`（或直接用 `docs`）。之后每次 push 自动部署。

### D. 社区发帖

用下面文案，挑 **2–3 个** 合适的地方发（不要群发）。发之前看一下对应板块的自荐规则。

---

## 5. 现成文案（copy-paste）

### itch.io 简介（English）

> **SweepMind Play** — a Minesweeper engine that shows you the odds.
>
> Play classic Minesweeper (Beginner / Intermediate / Expert) in your browser — and on every hidden cell you can see its **exact mine probability**. An AI core (constraint closure + exact belief + minimum-probability guessing) can give you a hint or play the whole board, while a live panel explains every number in plain language: safe cells, proven mines, consistent worlds, pmin, 3BV. Step back and forth through your moves with ◀ Back / Next ▶ — the timer freezes while you review.
>
> Pure front-end, zero dependencies, works offline. No ads, no tracking, no network requests.
>
> *(A larger research project — exact-probability + anytime-POMDP Minesweeper solver, Arbiter-verified — lives at github.com/DSM93721/SweepMind-v17.)*

中文一句话版：**会算概率、还会讲人话的扫雷**：每格显示精确踩雷概率，实时数值白话解释，可提示/自动通关/上一步下一步复盘；纯前端零依赖，离线可玩。

### Show HN（English）

> **Show HN: SweepMind Play – Minesweeper that shows the exact odds and explains them**
>
> I built a browser Minesweeper where every hidden cell can show its exact mine probability (computed by enumerating constraint components and convolving with free-cell combinations), plus a live side panel that explains what the numbers mean in plain language — safe cells, proven mines, consistent worlds, pmin, 3BV. You can play yourself, ask for a hint, or let the solver auto-play. There's a prev/next review of every move (timer freezes while reviewing).
>
> It's pure front-end JS with zero dependencies and no network calls; also downloadable as a zip. The solver core is a JS port of an exact-probability + anytime-POMDP Minesweeper project (it does not contain the Rust POMDP planner).
>
> Play: https://dsm93721.github.io/SweepMind-v17/play/ · English: .../play/index_en.html · Code: https://github.com/DSM93721/SweepMind-v17

### Reddit — r/minesweeper（English）

> **Title:** I made a Minesweeper that shows the exact mine probability on every cell (and explains it in plain language)
>
> Body: Play: https://dsm93721.github.io/SweepMind-v17/play/ (English: .../play/index_en.html)
>
> Every hidden cell can show its exact mine probability (%); the side panel explains safe cells, consistent worlds (denom), pmin, 3BV in plain words. You can play yourself, ask for a hint, or auto-play; ◀ Back / Next ▶ reviews each move and the timer freezes while reviewing. Pure client-side JS, no ads/tracking. Feedback welcome — especially on the explanations and the UI.
>
> (It's a browser port of the core of a larger solver project: https://github.com/DSM93721/SweepMind-v17)

### V2EX「分享创造」（中文）

> **标题**：做了一个会算概率、还会讲人话的扫雷（浏览器直接玩）
>
> **正文**：https://dsm93721.github.io/SweepMind-v17/play/
>
> 和普通扫雷的区别：
> - 每格能显示**精确踩雷概率**（不是近似），可以开「显示概率 %」看整盘热力；
> - 右边面板把 必安全格 / 必雷格 / 一致方案数 denom / 最优格踩雷概率 pmin / 3BV 这些数值**随局面实时更新**，每一项都有一句大白话解释；
> - 可以自己玩、点「提示」、或让 SweepMind 自动通关；支持 ◀ 上一步 / 下一步 ▶ 复盘（键盘 ← →），复盘时计时冻结；
> - 纯前端零依赖、不联网也能玩；还准备了离线包 `SweepMind-Play-v17.1.zip`（Release 里下载）。
>
> 求解器是 v17 核心的 JS 移植（约束闭包 + ExactBelief 精确边际概率 + pmin 最小概率猜测），不含 Rust anytime-POMDP 规划器。求轻喷，欢迎提意见。

### 小众软件 / 少数派 投稿（中文）

> **标题**：SweepMind 扫雷引擎：能显示每格精确踩雷概率、还会用大白话解释的在线扫雷
>
> 介绍：浏览器直接玩（无需安装）：https://dsm93721.github.io/SweepMind-v17/play/ ；英文版 .../play/index_en.html ；离线包下载见 Release。特点：精确概率热力、实时数值 + 白话解释、提示 / 自动通关 / 上一步下一步复盘、纯前端零依赖。开源（MIT）：https://github.com/DSM93721/SweepMind-v17

### X / Twitter（一条）

> 做了个会算概率、还会讲人话的扫雷 🎮 每格显示**精确踩雷概率**，右边实时解释 必安全格/一致方案数/pmin/3BV，可提示、自动通关、◀上一步下一步▶复盘，纯前端零依赖。来玩：https://dsm93721.github.io/SweepMind-v17/play/ （EN: .../play/index_en.html）

---

## 6. 本轮已做的「可被分享」优化（自动化）

- **OG / Twitter Card / description / canonical** 加到 `docs/play/index.html`、`docs/play/index_en.html`、`docs/index.html` → 链接贴到微信/QQ/X/Discord/Slack 等会有标题 + 描述预览。
- `docs/sitemap.xml` 收录 `/play/` 与 `/play/index_en.html`（配合 `robots.txt`）。
- 离线包两条下载路径 sha256 一致（`ba8af7df…f5d3e5`，30,183 字节），已验证。
- 隐私扫描通过：包内无本地路径 / 用户名 / 邮箱 / token；页面无网络请求、无统计、无 cookie。

---

## 7. 建议的优先级（性价比）

1. **itch.io**（5 分钟手动上传）—— 最像「发布一个小游戏」的地方，能自然获得玩家。
2. **Netlify Drop / Cloudflare Pages**（拖拽或连仓库）—— 多个稳定访问入口，防 GitHub Pages 单点。
3. **1 个社区认真发一次**（中文选 V2EX 或小众软件；英文选 r/minesweeper）—— 标题用「显示精确概率」这个差异化点。
4. 想更正式：Hugging Face Space / GitLab Pages 备胎；或做 PWA「添加到主屏幕」（可自动化，需改一点代码）。
5. 不建议：应用商店（收费/审核重）、群发社区（反 spam）。
