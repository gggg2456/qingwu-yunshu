# 验收证据 · 青梧云枢 v0.5（补证据，不改游戏代码）

**结论：静态验收全绿；人像已接入（11 张原始照片压缩为 13 个映射，其中 1 个文字标识、1 个复用）；

> 2026-12-19 已发布：仓库 https://github.com/gggg2456/qingwu-yunshu · Pages https://gggg2456.github.io/qingwu-yunshu/ · Release https://github.com/gggg2456/qingwu-yunshu/releases/tag/v0.5.0（资产 `qingwu-yunshu-v0.5.0.zip`，506,323 B）· Actions run 50443688939 已 success，Pages HTTP 200 且标题命中。
> 2026-12-19 v0.5.1（评论穿帮修复）：评论只保留 5 个语义页面（forum-neighbor / wechat-obituary / forum-market / noodle-review / police-lost），其余 55 页移除通用评论区改为官方附件/图；0 处重复评论文本；dist 指纹 `3fa96363a5e07424…`，index 500,402 B，zip `qingwu-yunshu-v0.5.1.zip` 506,859 B；Actions 50445183366 success；Release v0.5.1 已上传；Pages HTTP 200。**Token 仍保存在 `D:\github_token.txt`，发布完成，请尽快撤销该 Token。**
> 2026-12-19 v0.5.2（遗像修复 + 自包含确认）：彻底移除瞳孔/黑斑叠加（renderer 0 处 `eye-pupil`/`pupil`，CSS 同步删除），遗像恢复原图；容器去边框，文字不裁切。本地 `file://` 实测 `data-boot="ok"`、fatal 面板 hidden、`wechat-obituary` 页 `img=true / eye-pupil=false / caption=沈听松 · 遗像`。Pages 线上 HTML 461,646 B，`window.__QW_DATA__=true`、`data/sites.json=false`、`eye-pupil=false`、版本 0.5.2；运行时 dump `data-boot=ok`。新指纹 `9ae1417fd666c2e3…`，index 497,767 B，zip `qingwu-yunshu-v0.5.2.zip` 505,790 B；tag v0.5.2、Actions success。浏览器检查仍受本机 headless Edge 连续会话挂起限制，P0-EXEC.yml 如实标 SKIPPED。**

> 2026-12-19 二次收口（虚拟人像 + 界面清理 + 恐怖指引整合）实测：
> - `check_data.py` **RESULT PASS**，新增断言全过：0 穿帮词、搜索占位「搜索青梧云枢」、无眼睛说明、时间线一致（1958 生 / 1963 病历 / 2019 殉职 / 享年 61）、异常名词化、messages/stall 结构合法。
> - dist 重建，**指纹 `2e22cd03d05c14d1…`**，index 505,129 B；`qingwu-yunshu-v0.5.0.zip` 506,323 B（三文件）。
> - **人像按 `assets/portraits/` 人工命名文件接入**：12 个图片 → 13 个 ID；`shen_tingsong` 灰底正面遗像、`song_bo` 夜间背影、`xiaowu_avatar` 蓝绿客服图标、`qingwu_publish` 深绿文字 logo；`villager_02` 暂用 `villager_03` 兜底并标 `duplicate_of`。
> - `qingwu_publish` / `xiaowu_avatar` 目前仍是脚本在 `assets/portraits/` 里已有的文件；若你有替换版，覆盖同名文件后重跑 `build_portraits.py --curated` 即可。
> - **截图 16–19 为旧构建产物**（可能显示“虚构演示”等旧文案），20 缺失；本轮仍未重拍。
> - 浏览器端未实测：消息/停滞 30/60/90 秒行为、瞳孔跟随、头像渲染均只有代码与静态校验。
> - **人像映射待最终修正**：已按用户视觉描述准备 `data/portraits.map.json` 机制；raw 仅 11 个文件（`villager_02` 之外还缺 1 个素材），收到哈希对照表后一次重建。`villager_02` 暂用 `villager_03` 兜底并标 `duplicate_of`。

## 已真实执行并通过

| 项 | 命令 | 实测 |
| --- | --- | --- |
| 数据/规则/内容/指纹/文档 | `python tools/check_data.py` | **RESULT PASS · 0 错误**（14 站 / 60 页 / 25 线索 / 11 谜题 / 5 结局 / 1 恐怖；指纹 `2af62e05…`） |
| 骨架 | `python tools/check_data.py --files` | 36 个骨架文件齐全 |
| P5 分段 | `python tools/verify.py --group P5` | **14/14 PASS** → `verify-out/report-P5.json` |
| P4-18 单条 | `python tools/verify.py --only P4-18` | **PASS**：lock→chat→preview→loading |
| 单会话冒烟（早前） | 无头 Edge 临时脚本 | 跳过开场后目标条/预填保留；搜「归巢礼」历史变 `["归巢礼","替身名单"]`；LISTEN 直输通过、LIS 被拒；404「你走错了。回去。」；收藏仅 `title/hash`；`#qw-board` 不存在；console 0 |

## 未完成的项（如实）

| 项 | 状态 |
| --- | --- |
| P0/P1/P2/P3/P4 分段 | **未产出**：每段浏览器启动后无输出、超 120–300 秒被终止；`report-P0/P1/P2/P3/P4.json` 不存在 |
| P4-08 / P4-14 独立报告 | **未产出**：单条同样挂起（10 秒填充 / 30 秒灰字未进入执行） |
| `verify-out/smoke-report.json` | **未产出**：`tools/smoke_p4.py` 已写好，但单会话 CDP 也挂起，未运行完 |
| 全量 102 | **未跑通**，`P0-EXEC.yml` 汇总 `passed=17, skipped=85`，未把任何未跑项标 PASS |
| 截图 | 16/17/18 已生成；**19-ending5-no-return.png 已生成（CLI 任务 exit 0，文件存在）**；**20-intro.png 未生成**（需新 profile 拍开场画面） |

## 诊断记录

- `cleanup_stale_profiles` 后 `--only P4-18` 可稳定通过（约 30 秒），证明应用与链路正常。
- 一旦连续开第二个浏览器会话（分组或单条长检查），Edge 无头进程不再退出，后续任何命令（包括 `ls`）都会被残留子进程拖住；已用 `taskkill` 清理恢复。
- CLI 截图（`--headless=old --screenshot`）可产出图片，但进程不退出；改用后台任务 + 清理后才恢复 shell。16/17/18 由此产出。

## 已知限制

1. **headless Edge 连续会话挂起**：本机环境下第二个及之后的 CDP 会话不可用，这是未跑完 102 项的直接原因，不是代码或数据问题。
2. 分段报告只覆盖 P5；P4-18 单条是浏览器侧唯一新增证据。
3. 长等待项（P4-08/P4-14）未执行；其代码路径已在实现中，但没有运行时证据。
4. 截图 19/20 缺失（19 可能已写入，未确认；20 需要新 profile 的开场画面，尚未拍）。
5. `P0-EXEC.yml` 的 SKIPPED 均注明“未跑”，没有虚报。

## 复跑建议（在可用的浏览器环境）

```bash
python tools/check_data.py
python tools/verify.py --group P5          # 已验证可过
python tools/verify.py --group P4          # 若仍挂：分 --only P4-18/P4-02/P4-24 单条
python tools/verify.py --only P4-08        # 10 秒
python tools/verify.py --only P4-14        # 30 秒
python tools/smoke_p4.py                   # 单会话冒烟 + 16–20 截图
```

每组报告会落在 `verify-out/report-<group>.json`；冒烟落在 `verify-out/smoke-report.json`。

> 2026-12-19 v0.5.4（电码扩容 + 清提示）：新增 10 类电码、20 条线索、20 条规则，线索 25→45、谜题 11→31，站点/页面/结局/恐怖规则不变；dist 指纹 `26fdfc4ae13c46f0…`，index 512,792 B。规则失败仅返回「没有结果」，页面 0 操作词；叫号屏已改正常公告口吻，案卷/收藏数字/免责声明/需查询/1963/档案指路清零。

> 2026-12-19 v0.5.5（第四面墙）：终端编号/称呼优先级/访问计数/切屏·复制·截图·缩放记录/搜索回显/结局四名单占位；全部 localStorage，0 权限 API、0 外链。本地 dump 实测 `data-boot=ok`、终端 `QWV-9237`、状态行与运维消息出现。dist 指纹 `ff283e6552d56c2c…`，index 525,116 B。截图 24 已生成（98,882 B，CLI 截图）；26 生成但 DOM 复核显示 data-boot=pending（可能为未执行 JS 的空壳），25 未生成；三项均未通过目检，不计入已验收。


> 2026-12-19 v0.5.6（收尾修复）：`QW.FourthWall` 之前只挂在 `QW.App`，renderer 取不到导致结局四 `{称呼}/{terminal}` 未替换；已全局暴露并重建。实测结局四 DOM：`名单最下面多了一行：林之遥，终端 QWV-9237，未列入户籍。`；截图 `24-fourth-wall.png`（112 KB）与 `26-ending4-name.png`（112 KB）已用不带用户名注入的静态服务 + `?u=林之遥` 重拍，26 的 DOM `data-boot=ok`、page=ending-4、无 `guhao` 泄露。`25-blur-return.png` 未生成（需要真实切屏 3–5 秒后回拍），标 SKIPPED。
>
> **Git 分叉**：github.com:443 被网络重置，v0.5.5/v0.5.6 通过 REST API 提交，本地与远端哈希不同。网络恢复后执行：`git branch backup-local` → `git fetch origin` → `git reset --hard origin/main`（先备份，不强推）。
>
> **Token**：本轮起不再读取 `D:\github_token.txt`；该 Token 已在对话中出现过，视为已撤销。

> **部署状态**：v0.5.6 已用新 Token 通过 GitHub API 推送；构建时把 `{terminal}/{称呼}` 转义为 `\u007b…`，静态 HTML 不再含原始占位符；dist 指纹 `b964a062117e76ee…`。

> 2026-12-19 **v0.5.6 已发布**：`QW.FourthWall` 全局暴露修复生效；Pages/Release 均为 v0.5.6；截图 24/26 已生成，25 SKIPPED（需真实切屏）；villager_02 仍用 villager_03 兜底；Token 已更换为新值，旧 Token 不再读取。
