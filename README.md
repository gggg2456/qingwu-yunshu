# 青梧云枢 · Qingwu Cloud Hub（v0.5.6）

一个纯前端、可离线运行的**虚拟政务平台解谜游戏**。14 个站点、60 个页面、25 条线索、5 个结局，没有后端、没有第三方库、没有外部资源。**没有线索板**：靠搜索、收藏夹和页面里的暗示推进。

> 本作内容为创作，与任何真实政府网站、业务系统、权限体系无关；不调用摄像头、定位、通知等真实权限。

## 在线试玩

部署 GitHub Pages 后地址形如：

```
https://<your-name>.github.io/<repository>/
```

（占位链接，替换 `<your-name>` 与仓库名；启用方法见 [docs/发布步骤.md](docs/发布步骤.md)。）

## 离线下载

- **Release 包**：在本仓库 Releases 下载 `qingwu-yunshu-v0.5.0.zip`，解压后双击 `index.html`。
- **仓库内直接玩**：打开 [`dist/index.html`](dist/index.html)（自包含，CSS/JS/数据全部内联）。

> `file://` 下部分浏览器禁用本地存储，进度只在当前页面有效，顶部会提示「离线模式不保存进度」；需要完整存档请用本地服务。

## 本地运行与构建

```bash
python tools/build_data.py    # 数据 → data/bundle.js（源码 file:// 降级用）
python tools/build.py         # 数据 + JS + CSS + intro → dist/
python serve.py               # http://127.0.0.1:8123/
```

Windows 下可双击 `启动.cmd`（预览）或 `构建.cmd`（构建）。

产物：`dist/index.html`、`dist/qingwu-yunshu.bundle.js`、`dist/BUILD_INFO.json`（版本/时间/数据指纹/计数/两个产物的 sha256）。

## 验收口径（重要：没有虚报全绿）

```bash
python tools/check_data.py    # 静态：结构 / 规则 / 内容规则 / 指纹 / 文档
python tools/verify.py        # 102 项（P0 16 + P1 13 + P2 14 + P3 12 + P4 32 + P5 15）
```

当前状态（详见 [EVIDENCE.md](EVIDENCE.md) 与 [P0-EXEC.yml](P0-EXEC.yml)）：

- **静态：`check_data.py` RESULT PASS**（14 站 / 60 页 / 25 线索 / 11 谜题 / 5 结局 / 1 恐怖；dist 指纹 `2af62e05…`）。
- **P5 分段：14/14 PASS**（`verify-out/report-P5.json`）。
- **P4-18 单条：PASS**（五画面按序推进）。
- **P0–P4 分段与 P4-08 / P4-14 长等待项：SKIPPED** —— 本机 headless Edge 连续会话挂起，第二个浏览器会话后所有命令被残留子进程拖住；未产出这些报告。
- **合计：17 项实测通过 + 85 项 SKIPPED + 0 FAIL**，`P0-EXEC.yml` 102 行逐项标注，**未把未跑项标 PASS**。

需要补完时，在与 Edge 兼容的机器上按组跑：

```bash
python tools/verify.py --group P4
python tools/verify.py --only P4-08
python tools/verify.py --only P4-14
python tools/smoke_p4.py
```

每组报告落在 `verify-out/report-<group>.json`，冒烟落在 `verify-out/smoke-report.json`。

## 玩法（不剧透）

从门户首页的「归巢礼」公告出发，在政务、论坛、公众号、文旅、卫生院、面馆、警务、大学、气象、交通、供水、电力之间对照。没有线索板；搜索、收藏和页面细节是全部工具。第一周目结束会进入二周目分支。

- 卡住先看 [docs/攻略-不剧透版.md](docs/攻略-不剧透版.md)（只给方向）。
- 完整结局条件在 [docs/结局路线图-剧透版.md](docs/结局路线图-剧透版.md)（严重剧透）。

## 目录

```
.
├─ index.html / app.js / router.js / renderer.js / search.js / state.js / engine.js
├─ data/                  sites / pages / clues / rules / intro（唯一内容来源）
├─ styles/                base.css / sites.css
├─ dist/                  单机包（构建产物，随仓库提供离线下载）
├─ tools/                 build_data.py / build.py / check_data.py / verify.py / smoke_p4.py
├─ docs/                  plan / 发布步骤 / DATA-SCHEMA / 攻略 / 路线图 / 彩蛋清单 / screenshots
├─ verify-out/            验收证据（report-P5.json 等）
├─ evidence/report.json   最近一次 verify 的结构化结果
├─ .github/workflows/pages.yml
├─ serve.py / 启动.cmd / 构建.cmd
├─ CHANGELOG.md / LICENSE
├─ P0-EXEC.yml            102 行验收清单（PASS / SKIPPED 如实）
└─ EVIDENCE.md            验收证据与限制
```

## 已知限制

- **headless Edge 连续会话挂起**：本机环境第二个及后续浏览器会话不可用，这是 85 项 SKIPPED 的直接原因，不是代码或数据问题。
- `file://` 可能不保存进度（隐私模式/浏览器策略）；需要存档请用 `serve.py`。
- 最多两周目，不存在三周目。
- `verify.py` 依赖 Windows + Microsoft Edge；CI 只跑构建与 `check_data.py`。
- 改 `data/*.json` 后必须重新 `python tools/build.py`，否则 `check_data.py` 会因指纹不一致报错。
- 截图 16–19 已生成；24（第四面墙）与 26（结局四名单）已生成，待目检；20、25 需人工补拍。
- 所有剧情、单位、人名、档案号均为虚构。

## 剧透

<details>
<summary>展开：五条结局与二周目分支（严重剧透）</summary>

- [docs/结局路线图-剧透版.md](docs/结局路线图-剧透版.md)：结局条件表、二周目分支图、`ending_4` 的 `flagsAll` 说明、佛曰 `hash` 跳转说明、两处计划偏差。
- [docs/彩蛋清单.md](docs/彩蛋清单.md)：九类平台异常与旗标。

</details>

## 许可

- **代码**（HTML/CSS/JS/Python/工作流）：MIT，见 [LICENSE](LICENSE)。
- **剧情文本 / 谜题 / 文档**（`data/*.json`、`docs/*.md`、页面文案）：CC BY-NC-SA 4.0（署名 — 非商业性使用 — 相同方式共享）。


## 隐私与本地环境（第四面墙）

- 网页只读取浏览器可见环境（UA 派生的系统/浏览器、语言、时区、分辨率、DPR、CPU 线程数，缺失则省略），在**本机**生成终端编号 `QWV-xxxx` 并写入 `localStorage`；不上传、不打印、不请求任何真实权限。
- 称呼优先级：本地启动器注入 `window.__QW_USER__` > 链接 `?u=` > 本机 `localStorage` > 站务页「称呼（选填）」> 默认「访客」。
- 访问次数、首次/最近访问、最长停滞、终端编号只存本机；切屏、复制、右键、截图键、缩放只做轻量记录，不阻止操作。
- `python serve.py` 启动的本地页面可选择注入本机用户名（仅本机渲染，不进仓库、不上传）；GitHub Pages 上没有该变量，自动降级为「访客 / 终端编号」。
- `prefers-reduced-motion` 下只保留静态文本，无闪烁与动画。

- GitHub 网络受限时可能通过 API 提交，导致本地与远端哈希分叉；恢复后先 `git branch backup-local`，再 `git fetch origin && git reset --hard origin/main`，不要强推。
