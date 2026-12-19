# 数据契约 · 青梧云枢（第三阶段）

数据是唯一内容来源。JS 只负责读表、校验、渲染、记录状态；谜题、五条结局、恐怖触发、引导全部写在 `data/rules.json`。

## 1. `data/sites.json`

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `id` | 是 | 10 个：home / gov / forum / wechat / tourism / clinic / police / noodle / university / hidden |
| `name` / `shortName` / `urlLabel` / `theme` / `homePage` / `navOrder` | 是 | 与一期一致；`homePage` 必须存在 |
| `hidden` | 否 | `true` 时**不进顶栏**，只能直接输地址；页面仍受门禁保护（隐藏站首页 `hidden-songbo`） |

## 2. `data/pages.json`

```json
{
  "id": "cycle2-coordinate",
  "siteId": "home",
  "title": "二周目 · 坐标",
  "searchable": false,
  "keywords": ["二周目", "坐标"],
  "updatedAt": "2026-04-18",
  "requires": {
    "cycleMin": 2,
    "flagValues": { "told_father": false, "destination": "coordinate" },
    "message": "这一页需要你先选择「去坐标上的那个地方」。",
    "hintPage": "cycle2-destination",
    "hintLabel": "回目的地选择"
  },
  "onVisit": { "setFlags": { "horror_queue_fired": true } },
  "blocks": []
}
```

| 字段 | 说明 |
| --- | --- |
| `requires.flagsAll` | 这些旗标都为真才放行 |
| `requires.cycleMin` | 轮次下限（二周目页面用 `2`） |
| `requires.flagValues` | 精确值匹配（布尔/字符串），例如 `{"told_father": false}` |
| `requires.hintPage` / `hintLabel` | 锁页上的回跳入口 |
| `onVisit.setFlags` | **进入页面即写入**的旗标（恐怖层用，避免为页面触发新增 horrorRules） |
| `clue` / `clues` | 进入页面即获得的线索（幂等） |
| `ending` | 为 `true` 时用结局模板渲染（`#/ending/<id>`），带「返回标题」+ 二周目/再走一遍按钮 |

### 区块类型

| 类型 | 字段 | 说明 |
| --- | --- | --- |
| `lead` / `para` / `notice` / `quote` / `list` / `table` / `links` / `divider` / `meta` | 同前 | 正文 |
| `form` | `rule`、`title?`、`note?` | 交互表单：字段与按钮来自规则 `input.fields` / `input.submit`；无 `rule` 时是静态占位 |
| `choice` | `rule`、`title?`、`note?` | 选项来自规则 `options`，按钮带 `data-choice`；规则可配 `idleSeconds` 自动默认项 |
| `screen` | `label`、`line`、`foot?` | 卫生院叫号屏（静态文本，不连任何系统） |
| `portrait` | `caption`、`note?` | 遗像：纯 CSS 人脸 + `.pupil` 瞳孔，由 `mousemove` 位移 |

## 3. `data/clues.json`

字段不变：`id` / `title` / `text` / `sourcePageId` / `tags`；三期仍为 15 条。

## 4. `data/rules.json`

### 4.1 头部

```json
{
  "phase": 3,
  "cycle": { "start": 1, "max": 2 },
  "flags": { "told_father": "二周目：是否告诉周父", "hidden_unlocked": "隐藏站已放开" },
  "search": { "weights": {}, "aliases": { "松伯": "沈听松" }, "maxResults": 20 },
  "state": { "searchHistoryLimit": 12, "visitedLimit": 200 }
}
```

`flags` 是白名单：规则/页面设置的旗标必须登记。值可以是布尔或字符串（`destination`、`coordinate_choice`、`told_father`）。

### 4.2 条件 `when`

| 键 | 含义 |
| --- | --- |
| `cluesAll` / `cluesAny` | 线索集合条件 |
| `flagsAll` / `flagsNot` | 旗标真假 |
| `cycle` | 精确轮次（只有结局一用 `1`） |
| `cycleMin` | 轮次下限（结局 2–5 用 `2`） |
| `flagValues` | 精确值，如 `{"destination": "company"}` |
| `flagValuesNot` | 排除某个值，如 `{"coordinate_choice": "third"}` |
| `choice` | 仅结局规则：绑定最终选项 id |

### 4.3 `puzzleRules`（7 种 kind）

`merge` / `password` / `login` / `query` / `search` / `choice` / `reply`。

`choice` 的选项支持：

```json
{
  "id": "not-tell",
  "label": "不告诉他，先去别的地方",
  "setFlags": { "told_father": false },
  "clearFlags": ["destination", "coordinate_choice"],
  "navigate": "cycle2-destination",
  "message": "你把号码删掉，订了一张票。"
}
```

执行顺序：清旗标 → 设旗标 → 交给 `EndingResolver` → 有结局就跳结局，否则按 `navigate` 跳页。

普通规则成功效果：`addClue` / `setFlags` / `clearFlags` / `toast` / `message` / `navigate`（页面 id） / `hash`（如 `#/buddha`）。
规则可配 `idleSeconds` + `defaultOption`（坐标页 6 秒挂机默认第二项）。

### 4.4 `endingRules`（5 条，按数组顺序求值）

| id | 条件 | 结局页 |
| --- | --- | --- |
| `ending_1` | `cycle:1` + `choice:fight` | `ending-1` |
| `ending_5` | `cycleMin:2` + `flagValues.told_father:true` | `ending-5`（在坐标前短路） |
| `ending_2` | `cycleMin:2` + `told_father:false` + `destination:"company"` | `ending-2` |
| `ending_3` | `cycleMin:2` + `told_father:false` + `destination:"coordinate"` + `coordinate_choice:"third"` | `ending-3` |
| `ending_4` | `cycleMin:2` + `told_father:false` + `destination:"coordinate"` + `flagsAll.coordinate_choice` + `flagValuesNot.coordinate_choice:"third"` | `ending-4` |

每条必须设置自己的 `ending_N_reached`；`check_data.py` 校验 id 集合、cycle 约束与结局页存在。

### 4.5 `horrorRules`（恰好 1 条）

```json
{
  "id": "horror_songbo_search",
  "kind": "search",
  "keywords": ["松伯", "松伯的访客"],
  "simulated": true,
  "prompt": { "title": "…", "body": "…", "allow": "允许", "deny": "拒绝" },
  "onPrompt": { "setFlags": { "horror_camera_fired": true } },
  "success": { "setFlags": { "hidden_unlocked": true }, "toast": "…" },
  "deny": { "setFlags": { "searched_songbo": true }, "toast": "…" }
}
```

- 只有这条规则可以设置 `hidden_unlocked`；`check_data.py` 禁止其它规则/页面/选项设置它。
- `simulated` 必须为 `true`；弹窗只是右下角卡片，不调用任何真实设备。
- 搜索命中时 `HorrorTrigger.fire({rule})` 返回 `fired:true`；无规则时返回 `fired:false, reason:'no-trigger'`。

### 4.6 `guidance`

按顺序匹配第一条，结果显示在线索板「现在可以试」。三期新增（优先级最高）：

1. `cycleMin:2` 且未选 `told_father` → 提示二周目要先决定告诉与否；
2. `cycleMin:2` 且 `told_father:false` 且未选目的地 → 提示目的地决定结局；
3. `searched_songbo` 且未解锁 → 「有些名字不该被搜索」；
4. 只有 `morse_lis` → 提示卫生院/面馆与讣告里的另一段；
5. `listen_unlocked` 且无 `noodle_admin` → 提示账号与开业日期。

之后是二期原有提示，最后兜底。

## 5. 状态（localStorage）

键：`qw.yunchu.state.v1`

```js
{
  version: 1, cycle: 2,
  visitedPages: [], searchHistory: [], clues: [],
  flags: {
    ending_1_reached: true, ending_2_reached: true, ending_3_reached: true,
    ending_4_reached: true, ending_5_reached: true,
    told_father: false, destination: "coordinate", coordinate_choice: "second",
    hidden_unlocked: true, horror_camera_fired: true, horror_portrait_fired: true,
    horror_queue_fired: true, horror_log_fired: true, buddha_decoded: true
  }
}
```

API：

```js
getState() / setState(patch)
setFlags(patch)        // 布尔与字符串都按原值存
clearFlags(keys)
nextCycle()            // cycle+1；cycle>=2 时拒绝（返回 ok:false，防三周目）
resetRunChoices()      // 清 told_father/destination/coordinate_choice，不动 cycle
addVisited / addClue / addSearch / resetProgress / subscribe
```

## 6. 路由

| 地址 | 视图 |
| --- | --- |
| `#/` / `#/home` | 门户 |
| `#/<siteId>` / `#/<siteId>/<pageId>` | 站点首页 / 页面（含门禁） |
| `#/search/<关键词>` | 搜索结果 |
| `#/ending/<pageId>` | 结局页（仍需对应 `ending_N_reached`） |
| `#/buddha` | 佛曰彩蛋（需 `buddha_decoded`） |

## 7. 引擎接口

```js
PuzzleEngine.check(ctx)                  // { ok, phase:3, actions[] }
PuzzleEngine.act(kind, id, values)       // { ok, message, toast, navigate, hash, ended, ending }
PuzzleEngine.available()                 // 可合并规则
PuzzleEngine.rule(id)                    // 字段/选项/idle 定义
PuzzleEngine.horrorSearch(q)             // 命中的唯一恐怖规则或 null
PuzzleEngine.horrorPrompt(rule)          // 弹窗文案 + onPrompt 旗标
PuzzleEngine.resolveHorror(rule, 'allow'|'deny')
EndingResolver.resolve({state, choice})  // 按序匹配 5 条结局
GuidanceHint.suggest(ctx)                // 线索串联提示
HorrorTrigger.fire({rule})               // 有规则 fired:true；无规则 fired:false
```
