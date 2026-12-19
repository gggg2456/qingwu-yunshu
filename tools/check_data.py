#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""青梧云枢 · 数据校验（v0.5/v0.6）

- 规模：14 站 / 60 页 / 25 线索 / 5 结局 / 1 恐怖规则
- 无线索板、无操作提示、无 guidance
- 每页内容规则：元信息 ≥3、正文 ≥120、评论/附件/图 ≥1、加粗 ≥2、关键页自然链接 ≥1
- flags 设置点、页面可达性、clues 不被 UI 渲染、异常文案黑名单、intro 无剧透
- 文档结局名、dist 数据指纹

用法：python tools/check_data.py [--files]
"""

import hashlib
import json
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

SKELETON = [
    "index.html", "app.js", "router.js", "search.js", "state.js", "renderer.js", "engine.js",
    "data/sites.json", "data/pages.json", "data/clues.json", "data/rules.json", "data/intro.json",
    "styles/base.css", "styles/sites.css",
    "tools/build_data.py", "tools/build.py", "tools/check_data.py", "serve.py",
    "启动.cmd", "构建.cmd",
    "README.md", "CHANGELOG.md", "LICENSE", ".gitignore",
    ".github/workflows/pages.yml",
    "docs/DATA-SCHEMA.md", "docs/plan.md", "docs/发布步骤.md", "docs/CHANGELOG.md",
    "docs/攻略-不剧透版.md", "docs/结局路线图-剧透版.md", "docs/彩蛋清单.md",
    "docs/screenshots/01-home.png",
    "dist/index.html", "dist/qingwu-yunshu.bundle.js", "dist/BUILD_INFO.json",
]

FILES = ["sites", "pages", "clues", "rules", "intro", "portraits"]
SITE_IDS = ["home", "gov", "forum", "wechat", "tourism", "clinic", "police",
            "noodle", "university", "meteo", "traffic", "water", "power", "hidden"]
RULE_KINDS = {"merge", "password", "login", "query", "search", "choice", "reply"}
BLOCK_TYPES = {"lead", "para", "notice", "quote", "list", "table", "links", "divider",
               "meta", "screen", "portrait", "form", "choice", "comments", "attachments", "figure", "visitor"}
BOARD_TERMS = ["线索板", "可合并", "现在可以试", "clue-board", "qw-board", "board-hint"]
OPS_WORDS = ["点击", "点一下", "输入", "前往", "请", "尝试", "选择", "提交", "返回", "按"]
SPOILER_WORDS = ["献祭", "替身名单", "松伯", "听松洞", "青梧井"]
MEDIA_TYPES = {"comments", "attachments", "figure"}
EXPECTED = {"sites": 14, "pages": 60, "clues": 45, "puzzleRules": 31, "endings": 5, "horror": 1}

errors = []
notes = []


def err(message):
    errors.append(message)


def ok(message):
    notes.append(message)


def load(name):
    path = os.path.join(DATA, name + ".json")
    if not os.path.exists(path):
        err("%s.json 不存在" % name)
        return None
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as exc:
        err("%s.json 不是合法 JSON：%s" % (name, exc))
        return None


def is_list(value):
    return isinstance(value, list)


def check_files():
    missing = [p for p in SKELETON if not os.path.exists(os.path.join(ROOT, p))]
    for path in missing:
        err("缺少文件：" + path)
    if not missing:
        ok("骨架文件齐全 · %d 个" % len(SKELETON))


def page_text(page):
    parts = []

    def push(value):
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, list):
            for item in value:
                push(item)
        elif isinstance(value, dict):
            for item in value.values():
                push(item)

    for block in page.get("blocks", []):
        for key in ("text", "title", "note", "cite", "label", "line", "foot"):
            push(block.get(key))
        for key in ("items", "head", "rows"):
            push(block.get(key))
    return " ".join(parts)


def page_clue_ids(page):
    ids = []
    if page.get("clue"):
        ids.append(page["clue"])
    if is_list(page.get("clues")):
        ids.extend(page["clues"])
    return ids


def source_blob():
    blob = ""
    for name in ("index.html", "app.js", "renderer.js", "router.js", "search.js", "state.js", "engine.js"):
        path = os.path.join(ROOT, name)
        if os.path.exists(path):
            blob += open(path, encoding="utf-8").read()
    for name in ("base.css", "sites.css"):
        path = os.path.join(ROOT, "styles", name)
        if os.path.exists(path):
            blob += open(path, encoding="utf-8").read()
    return blob


def check_global_terms(pages):
    blob = source_blob()
    hits = [term for term in BOARD_TERMS if term in blob]
    if hits:
        err("源码仍含线索板/提示文案：%s" % "、".join(hits))
    text_all = " ".join(page_text(page) for page in pages)
    data_hits = [term for term in BOARD_TERMS if term in text_all]
    if data_hits:
        err("页面数据仍含线索板/可合并文案：%s" % "、".join(data_hits))
    if "hint" in blob.lower() and "anomaly" not in blob.lower():
        pass
    if "clue" in open(os.path.join(ROOT, "renderer.js"), encoding="utf-8").read().lower():
        err("renderer.js 仍引用 clue（线索不得有任何 UI 渲染）")
    ok("无线索板 / 无提示文案 / clues 不进渲染层")


def check_sites(sites_doc, pages):
    sites = sites_doc.get("sites")
    if not is_list(sites) or not sites:
        err("sites.json 缺少 sites 数组")
        return {}
    by_id = {}
    for site in sites:
        sid = site.get("id")
        if not sid:
            err("sites.json 有站点缺少 id")
            continue
        if sid in by_id:
            err("站点 id 重复：" + sid)
        by_id[sid] = site
        for field in ("name", "shortName", "urlLabel", "theme", "homePage"):
            if not site.get(field):
                err("站点 %s 缺少字段 %s" % (sid, field))
    for expected in SITE_IDS:
        if expected not in by_id:
            err("缺少站点：" + expected)
    extra = sorted(set(by_id) - set(SITE_IDS))
    if extra:
        err("出现未登记站点：" + "、".join(extra))
    if len(by_id) != EXPECTED["sites"]:
        err("站点数应为 %d，实际 %d" % (EXPECTED["sites"], len(by_id)))
    for sid, site in by_id.items():
        if site.get("homePage") not in {p.get("id") for p in pages}:
            err("站点 %s 的 homePage 不存在" % sid)
    counts = {}
    for page in pages:
        counts[page.get("siteId")] = counts.get(page.get("siteId"), 0) + 1
    for sid in by_id:
        if sid == "hidden":
            continue
        if counts.get(sid, 0) < 3:
            err("站点 %s 少于 3 页（实际 %d）" % (sid, counts.get(sid, 0)))
    ok("sites.json · %d 站（隐藏 1），非隐藏站均 ≥3 页" % len(by_id))
    return by_id


def check_pages(pages_doc, sites, clue_ids):
    pages = pages_doc.get("pages")
    if not is_list(pages) or not pages:
        err("pages.json 缺少 pages 数组")
        return []
    if len(pages) != EXPECTED["pages"]:
        err("页面数应为 %d，实际 %d" % (EXPECTED["pages"], len(pages)))
    by_id = {}
    for page in pages:
        pid = page.get("id")
        if not pid:
            err("页面缺少 id")
            continue
        if pid in by_id:
            err("页面 id 重复：" + pid)
        by_id[pid] = page

    link_from = {}
    for page in pages:
        pid = page.get("id")
        if not pid:
            continue
        if page.get("siteId") not in sites:
            err("页面 %s 的 siteId 不存在" % pid)
        for field in ("title", "subtitle", "updatedAt"):
            if not page.get(field):
                err("页面 %s 缺少 %s" % (pid, field))
        if not is_list(page.get("keywords")):
            err("页面 %s 缺少 keywords" % pid)
        if page.get("searchable") is None:
            err("页面 %s 缺少 searchable" % pid)
        if not is_list(page.get("blocks")):
            err("页面 %s 缺少 blocks" % pid)
            continue

        text = page_text(page).replace("**", "")
        bold_pairs = page_text(page).count("**") // 2
        meta_items = sum(len(b.get("items") or []) for b in page["blocks"] if b.get("type") == "meta")
        media = any(b.get("type") in MEDIA_TYPES for b in page["blocks"])
        links = sum(len(b.get("items") or []) for b in page["blocks"] if b.get("type") == "links")

        if len(text) < 120:
            err("页面 %s 正文不足 120 字（%d）" % (pid, len(text)))
        if meta_items < 3:
            err("页面 %s 元信息少于 3 项（%d）" % (pid, meta_items))
        if not media:
            err("页面 %s 缺少评论/附件/图片" % pid)
        if bold_pairs < 2:
            err("页面 %s 加粗少于 2 处（%d）" % (pid, bold_pairs))
        for segment in page_text(page).split("**")[1::2]:
            for word in OPS_WORDS:
                if word in segment:
                    err("页面 %s 的加粗词含操作词「%s」" % (pid, word))

        key = page.get("id") in {s.get("homePage") for s in sites.values()} or any(
            token in page["id"] for token in ("notice", "archive", "history", "queue", "index"))
        if key and links < 1 and page.get("siteId") != "hidden":
            err("关键页 %s 缺少自然链接" % pid)

        for clue_id in page_clue_ids(page):
            if clue_id not in clue_ids:
                err("页面 %s 引用不存在的线索 %s" % (pid, clue_id))
        if len(page_clue_ids(page)) > 3:
            err("页面 %s 线索过多（>3）" % pid)

        for block in page["blocks"]:
            btype = block.get("type")
            if btype not in BLOCK_TYPES:
                err("页面 %s 有未知区块类型 %s" % (pid, btype))
            if btype == "links":
                for item in block.get("items") or []:
                    to = item.get("to")
                    if not to:
                        err("页面 %s 的链接缺少 to" % pid)
                        continue
                    target = to[5:] if to.startswith("site:") else to
                    if to.startswith("site:"):
                        if target not in sites:
                            err("页面 %s 链接到不存在的站点 %s" % (pid, to))
                    else:
                        if target not in by_id:
                            err("页面 %s 链接到不存在的页面 %s" % (pid, to))
                        else:
                            link_from.setdefault(target, []).append(pid)


    ok("pages.json · %d 页（内容规则全部达标）" % len(by_id))
    return pages


def check_intro(intro):
    screens = intro.get("screens") if intro else None
    if not is_list(screens) or len(screens) != 5:
        err("intro.json 应有 5 个画面，实际 %s" % (len(screens) if is_list(screens) else "非数组"))
        return
    expected = ["lock", "chat", "preview", "loading", "home"]
    got = [s.get("screenId") for s in screens]
    if got != expected:
        err("intro 画面顺序应为 %s，实际 %s" % (expected, got))
    for screen in screens:
        sid = screen.get("screenId", "?")
        for field in ("screenId", "text", "buttonText", "next", "skipTo", "reducedMotionBehavior", "meta"):
            if field not in screen:
                err("intro 画面 %s 缺少字段 %s" % (sid, field))
        meta = screen.get("meta") or {}
        for field in ("unread", "timestamp", "sender"):
            if field not in meta:
                err("intro 画面 %s 的 meta 缺少 %s" % (sid, field))
        if screen.get("reducedMotionBehavior") not in ("static", "no-progress"):
            err("intro 画面 %s 的 reducedMotionBehavior 不认识" % sid)
        button = screen.get("buttonText", "")
        if not (button == "跳过" or button.startswith("继续") or button.startswith("打开")):
            err("intro 画面 %s 的按钮文案超出允许范围：%s" % (sid, button))
        payload = " ".join([
            str(screen.get("headline", "")), " ".join(screen.get("text") or []),
            str(screen.get("link") or ""), " ".join(screen.get("bullets") or []),
            str(screen.get("footnote", ""))
        ])
        for word in SPOILER_WORDS:
            if word in payload:
                err("intro 画面 %s 出现剧透词「%s」" % (sid, word))
        for word in OPS_WORDS:
            if word in payload:
                err("intro 画面 %s 出现操作词「%s」" % (sid, word))
    chat = screens[1]
    chat_text = " ".join(chat.get("text") or [])
    if "我到了" not in chat_text or "别来找我" not in chat_text:
        err("intro 聊天画面缺少关键台词")
    if "2019-05-12 23:47" not in (chat.get("footnote") or ""):
        err("intro 聊天画面缺少最后登录时间")
    if screens[3].get("progress") != 87:
        err("intro 加载画面进度应为 87")
    if screens[3].get("holdMs") != 2000:
        err("intro 加载画面应停留 2000ms")
    ok("intro.json · 五画面顺序/字段/文案校验通过")


def check_rules(rules, pages, clue_ids):
    global rules_flags
    flags = rules.get("flags") or {}
    rules_flags = flags
    if rules.get("phase") != 5:
        err("rules.json 的 phase 应为 5")
    if "guidance" in rules:
        err("rules.json 仍含 guidance（应改为 anomalyText）")
    anomaly = rules.get("anomalyText") or {}
    items = anomaly.get("items") or {}
    required = ["history", "autofill", "title", "invert", "log", "eyes", "404",
                "placeholder", "lock", "favorite", "ending5"]
    for key in required:
        if key not in items:
            err("anomalyText 缺少 %s" % key)
    for key, text in items.items():
        for word in OPS_WORDS:
            if word in (text or ""):
                err("anomalyText.%s 含操作词「%s」" % (key, word))

    required_flags = ["forum_unlocked", "listen_unlocked", "noodle_admin", "shen_record",
                      "police_file", "lin_report", "hidden_unlocked", "searched_songbo",
                      "told_father", "destination", "coordinate_choice",
                      "ending_1_reached", "ending_2_reached", "ending_3_reached",
                      "ending_4_reached", "ending_5_reached",
                      "intro_done", "intro_skipped",
                      "anomaly_history", "anomaly_autofill", "anomaly_title", "anomaly_invert",
                      "anomaly_log_tail", "anomaly_eyes_reset", "anomaly_404",
                      "anomaly_placeholder", "anomaly_lock_hint", "anomaly_favorites",
                      "anomaly_ending", "anomaly_cursor", "anomaly_date"]
    for key in required_flags:
        if key not in flags:
            err("flags 缺少 %s" % key)

    blob = ""
    for name in FILES:
        path = os.path.join(DATA, name + ".json")
        if os.path.exists(path):
            blob += open(path, encoding="utf-8").read()
    blob += source_blob()
    for key in flags:
        if blob.count(key) < 2:
            err("flag %s 没有设置点" % key)

    endings = rules.get("endingRules")
    if not is_list(endings) or len(endings) != EXPECTED["endings"]:
        err("结局规则应为 5 条，实际 %s" % (len(endings) if is_list(endings) else "非数组"))
        endings = endings if is_list(endings) else []
    seen = set()
    for rule in endings:
        rid = rule.get("id")
        if not rid:
            err("结局规则缺少 id")
            continue
        seen.add(rid)
        when = rule.get("when") or {}
        if rid == "ending_1":
            if when.get("cycle") != 1 or when.get("choice") != "fight":
                err("ending_1 必须是 cycle:1 + choice:fight")
        elif not isinstance(when.get("cycleMin"), int) or when["cycleMin"] < 2:
            err("%s 必须 cycleMin>=2" % rid)
        if rule.get("ending") not in {p.get("id") for p in pages}:
            err("%s 的结局页不存在" % rid)
        if not (rule.get("setFlags") or {}).get(rid + "_reached"):
            err("%s 未设置 %s_reached" % (rid, rid))
    if seen != {"ending_%d" % i for i in range(1, 6)}:
        err("结局 id 不完整：%s" % sorted(seen))

    puzzles = rules.get("puzzleRules") or []
    if len(puzzles) != EXPECTED["puzzleRules"]:
        err("谜题规则应为 %d 条，实际 %d" % (EXPECTED["puzzleRules"], len(puzzles)))

    horror = rules.get("horrorRules") or []
    if len(horror) != EXPECTED["horror"]:
        err("恐怖规则必须恰好 1 条")
    else:
        rule = horror[0]
        if rule.get("kind") != "search":
            err("恐怖规则必须是 search")
        if rule.get("simulated") is not True:
            err("恐怖规则必须 simulated:true")
        if not (rule.get("success") or {}).get("setFlags", {}).get("hidden_unlocked"):
            err("恐怖规则必须放开 hidden_unlocked")
    ok("rules.json · 异常文本/旗标设置点/5 结局/1 恐怖规则")


def check_clues(clues_doc, pages, rules_ref):
    clues = clues_doc.get("clues") if clues_doc else []
    if not is_list(clues):
        err("clues.json 缺少 clues")
        return set()
    if len(clues) != EXPECTED["clues"]:
        err("线索数应为 %d，实际 %d" % (EXPECTED["clues"], len(clues)))
    ids = set()
    by_id = {p.get("id"): p for p in pages}
    used = set()
    for page in pages:
        used.update(page_clue_ids(page))
    for rule in (rules_ref.get("puzzleRules") or []):
        clue = (rule.get("success") or {}).get("addClue")
        if clue:
            used.add(clue)
    for rule in (rules_ref.get("horrorRules") or []):
        for branch in ("success", "deny"):
            clue = (rule.get(branch) or {}).get("addClue")
            if clue:
                used.add(clue)
    for clue in clues:
        cid = clue.get("id")
        if not cid:
            err("线索缺少 id")
            continue
        if cid in ids:
            err("线索 id 重复：" + cid)
        ids.add(cid)
        for field in ("title", "text", "sourcePageId"):
            if not clue.get(field):
                err("线索 %s 缺少 %s" % (cid, field))
        if clue.get("sourcePageId") not in by_id:
            err("线索 %s 的来源页不存在" % cid)
        if cid not in used:
            err("孤儿线索（没有任何页面写入）：" + cid)
    ok("clues.json · %d 条，0 孤儿" % len(ids))
    return ids


def check_reachability(pages, rules):
    by_id = {p.get("id"): p for p in pages}
    graph = {pid: set() for pid in by_id}
    for page in pages:
        for block in page.get("blocks", []):
            if block.get("type") != "links":
                continue
            for item in block.get("items") or []:
                to = item.get("to") or ""
                target = to[5:] if to.startswith("site:") else to
                if to.startswith("site:"):
                    site_home = next((p["id"] for p in pages if p.get("siteId") == target and p["id"].endswith("index")), None)
                    if site_home:
                        graph[page["id"]].add(site_home)
                elif target in graph:
                    graph[page["id"]].add(target)
    for rule in rules.get("puzzleRules") or []:
        success = rule.get("success") or {}
        if success.get("navigate") in graph:
            for page in pages:
                if any(b.get("rule") == rule.get("id") for b in page.get("blocks", [])):
                    graph[page["id"]].add(success["navigate"])
        for option in rule.get("options") or []:
            nav = option.get("navigate")
            if nav in graph:
                for page in pages:
                    if any(b.get("rule") == rule.get("id") for b in page.get("blocks", [])):
                        graph[page["id"]].add(nav)
        if success.get("hash"):
            pid = success["hash"].rstrip("/").split("/")[-1]
            if pid in graph:
                for page in pages:
                    if any(b.get("rule") == rule.get("id") for b in page.get("blocks", [])):
                        graph[page["id"]].add(pid)
    for rule in rules.get("endingRules") or []:
        target = rule.get("ending")
        if target in graph:
            for page in pages:
                if any(b.get("rule") == "final_choice" for b in page.get("blocks", [])) or page.get("id") == "cycle2-father":
                    graph[page["id"]].add(target)
    if "ending-1" in graph and "cycle2-father" in graph:
        graph["ending-1"].add("cycle2-father")
    # 松伯隐藏站：仅搜索可达
    horror = (rules.get("horrorRules") or [{}])[0]
    hidden_page = next((p["id"] for p in pages if p.get("siteId") == "hidden"), None)
    if hidden_page:
        graph["home-index"].add(hidden_page)

    depth = {"home-index": 0}
    queue = ["home-index"]
    while queue:
        node = queue.pop(0)
        for nxt in graph.get(node, ()):
            if nxt not in depth:
                depth[nxt] = depth[node] + 1
                queue.append(nxt)
    unreachable = [pid for pid in graph if pid not in depth]
    if unreachable:
        err("存在链接不可达页面：%s" % "、".join(unreachable[:8]))

    clue_pages = {}
    for page in pages:
        for cid in page_clue_ids(page):
            clue_pages[cid] = page["id"]
    bad_depth = [(cid, pid, depth.get(pid)) for cid, pid in clue_pages.items()
                 if depth.get(pid) is None or depth.get(pid) > 4]
    if bad_depth:
        err("线索来源页深度超限（>4 跳）：%s" % bad_depth[:5])

    if hidden_page:
        links_to_hidden = [p["id"] for p in pages if hidden_page in graph.get(p["id"], set())]
        links_to_hidden = [pid for pid in links_to_hidden if pid != "home-index"]
        if links_to_hidden:
            err("隐藏站出现站内入口：%s" % links_to_hidden)
        hidden_links = [b for b in by_id[hidden_page]["blocks"] if b.get("type") == "links"]
        if hidden_links:
            err("隐藏站不应有站内返回链接")
    ok("页面可达性 BFS 通过；线索来源页深度 ≤4 跳；隐藏站仅搜索可达")



BANNED = ["虚拟人像", "模拟照片", "眼睛跟随", "隐藏彩蛋", "触发条件", "演示", "虚构演示"]
NOUNS = ["听松洞", "青梧井", "沈听松", "松伯", "替身名单", "QW-SL-0031"]


def check_ui_cleanup(pages):
    blob = ""
    for page in pages:
        blob += page_text(page)
    for rel in ("renderer.js", "index.html", "app.js"):
        path = os.path.join(ROOT, rel)
        if os.path.exists(path):
            blob += open(path, encoding="utf-8").read()
    hits = [word for word in BANNED if word in blob]
    if hits:
        err("仍含穿帮/元说明词：%s" % "、".join(hits))

    renderer = open(os.path.join(ROOT, "renderer.js"), encoding="utf-8").read()
    if "搜索青梧云枢" not in renderer:
        err("搜索框占位未改为「搜索青梧云枢」")
    for word in ("归巢礼", "周予安", "青梧面馆"):
        if "placeholder: '搜索" in renderer and word in renderer.split("placeholder: '搜索", 1)[1].split("'", 1)[0]:
            err("搜索占位含关键词：" + word)
    for marker in ("眼睛会跟着", "眼睛跟随"):
        if marker in blob:
            err("遗像说明行/眼睛说明仍存在：" + marker)
    if not hits:
        ok("UI 清理：0 穿帮词，搜索占位不含关键词，无眼睛说明")


PORTRAIT_IDS = ["shen_tingsong", "zhou_yuan", "lin_liang", "cen_officer", "song_bo",
                 "villager_01", "villager_02", "villager_03", "villager_04",
                 "noodle_customer_01", "noodle_customer_02", "xiaowu_avatar", "qingwu_publish"]


def check_portraits(pages):
    mapping = os.path.join(DATA, "portraits.json")
    if not os.path.exists(mapping):
        err("data/portraits.json 不存在：先运行 python tools/build_portraits.py")
        return
    data = json.load(open(mapping, encoding="utf-8"))
    files = data.get("portraits") or {}
    missing = [pid for pid in PORTRAIT_IDS if pid not in files]
    if missing:
        err("人像映射缺少 ID：%s" % missing)
    bad = []
    for pid, item in files.items():
        rel = item.get("file") or ""
        if not rel or rel.startswith("http") or "://" in rel:
            bad.append(pid)
            continue
        if not os.path.exists(os.path.join(ROOT, rel)):
            bad.append(pid)
    if bad:
        err("人像文件缺失/外链：%s" % bad[:6])

    refs = set()
    for page in pages:
        for block in page.get("blocks", []):
            if block.get("type") == "portrait" and block.get("portrait"):
                refs.add(block["portrait"])
            if block.get("type") == "comments":
                for item in block.get("items", []):
                    if item.get("avatar"):
                        refs.add(item["avatar"])
    unknown = [rid for rid in refs if rid not in files]
    if unknown:
        err("页面引用了不存在的人像 ID：%s" % unknown)
    if not missing and not bad and not unknown:
        ok("人像接入：%d 个映射（含 1 个标识、1 个复用），页面引用全部本地可解析"
           % len(files))


def check_timeline(pages):
    obit = next((p for p in pages if p.get("id") == "wechat-obituary"), None)
    text = page_text(obit) if obit else ""
    need = ["1958", "2019", "61"]
    bad = ["2026 年 3 月 2 日", "享年 68", "68 岁"]
    missing = [w for w in need if w not in text]
    conflicts = [w for w in bad if w in text]
    clinic = next((p for p in pages if p.get("id") == "clinic-record"), None)
    clinic_text = page_text(clinic) if clinic else ""
    if "2019 年因公殉职" not in clinic_text:
        conflicts.append("clinic-record 未同步殉职年份")
    if missing or conflicts:
        err("沈听松时间线不一致：缺 %s / 冲突 %s" % (missing, conflicts))
    else:
        ok("沈听松时间线一致：1958 生 / 1963 病历 / 2019 殉职 / 享年 61")


def check_messages(rules):
    items = (rules.get("anomalyText") or {}).get("items") or {}
    missing = [k for k, v in items.items()
               if k not in ("autofill", "ending5") and not any(n in v for n in NOUNS)]
    if missing:
        err("异常文本缺少可搜索名词：%s" % missing)

    messages = rules.get("messages") or {}
    chars = messages.get("characters") or []
    if len(chars) != 4:
        err("messages.characters 应为 4 个角色，实际 %d" % len(chars))
    for item in chars:
        if not item.get("id") or not item.get("name") or not item.get("when") or not item.get("text"):
            err("messages 角色字段不完整：" + str(item.get("id")))
        for word in OPS_WORDS:
            if word in (item.get("text") or ""):
                err("消息文案含操作词：%s" % word)
    stall = rules.get("stall") or {}
    if stall.get("thresholds") != [30, 60, 90]:
        err("stall.thresholds 应为 [30,60,90]")
    if stall.get("repeatEvery") != 60 or stall.get("maxRepeats") != 3:
        err("stall 重复策略应为 60 秒 / 最多 3 次")
    for text in stall.get("texts") or []:
        for word in OPS_WORDS:
            if word in text:
                err("停滞文案含操作词：%s" % word)
    if not missing:
        ok("异常名词化 + 消息/停滞数据结构合法")


def check_comments(pages):
    seen = {}
    problems = []
    all_avatars = set()
    for page in pages:
        for block in page.get("blocks", []):
            if block.get("type") != "comments":
                continue
            pid = page.get("id")
            items = block.get("items") or []
            if block.get("pageId") != pid:
                problems.append("%s 评论未绑定 pageId" % pid)
            if not items:
                problems.append("%s 评论区为空" % pid)
            texts = tuple((item.get("text") or "").strip() for item in items)
            if any(not text for text in texts):
                problems.append("%s 有空白评论" % pid)
            key = "||".join(texts)
            if key in seen:
                problems.append("%s 与 %s 评论完全相同" % (pid, seen[key]))
            else:
                seen[key] = pid
            avatars = [item.get("avatar") or "" for item in items]
            if any(not a for a in avatars):
                problems.append("%s 有评论缺少头像" % pid)
            all_avatars.update(a for a in avatars if a)
            if len(items) >= 2 and len(set(avatars)) < 2:
                problems.append("%s 评论头像全部相同" % pid)

    whitelist = {"你身后没人": "forum-neighbor", "老板别回头": "noodle-review"}
    for page in pages:
        for block in page.get("blocks", []):
            if block.get("type") != "comments":
                continue
            for item in block.get("items") or []:
                text = item.get("text") or ""
                for phrase, only in whitelist.items():
                    if phrase in text and page.get("id") != only:
                        problems.append("异常评论「%s」出现在 %s" % (phrase, page.get("id")))

    renderer = open(os.path.join(ROOT, "renderer.js"), encoding="utf-8").read()
    if "DEFAULT_COMMENT" in renderer or "默认评论" in renderer:
        problems.append("renderer 仍存在默认评论 fallback")

    if problems:
        err("评论区问题：%s" % problems[:6])
    elif len(all_avatars) < 3:
        err("评论头像种类过少：%d" % len(all_avatars))
    else:
        ok("评论绑定页面：%d 页有评论、%d 种头像、无跨页复用" % (len(seen), len(all_avatars)))


def check_portrait_clean(pages):
    renderer = open(os.path.join(ROOT, "renderer.js"), encoding="utf-8").read()
    css = open(os.path.join(ROOT, "styles", "base.css"), encoding="utf-8").read()
    problems = []
    for token in ("eye-pupil", "pupil", "portrait-face", "ellipse", "canvas"):
        if token in renderer:
            problems.append("renderer 含 " + token)
    if ".pupil" in css or ".eye-pupil" in css:
        problems.append("CSS 仍含瞳孔样式")
    block = ""
    i = css.find(".portrait-photo{")
    if i >= 0:
        block = css[i:i + 220]
        if "border:" in block and "border:0" not in block:
            problems.append("遗像容器有边框")
    else:
        problems.append("缺少 .portrait-photo 样式")
    if ".portrait figcaption" not in css:
        problems.append("遗像文字缺少不裁切样式")
    mapping = json.load(open(os.path.join(DATA, "portraits.json"), encoding="utf-8"))
    if any("eyes" in item for item in mapping["portraits"].values()):
        problems.append("portraits.json 仍含 eyes")
    obit = next((p for p in pages if p.get("id") == "wechat-obituary"), None)
    portrait = next((b for b in (obit or {}).get("blocks", []) if b.get("type") == "portrait"), None)
    if not portrait or portrait.get("portrait") != "shen_tingsong":
        problems.append("讣告遗像未绑定 shen_tingsong")
    if portrait and portrait.get("note"):
        problems.append("遗像仍有说明行")
    if problems:
        err("遗像叠加/容器问题：%s" % problems[:5])
    else:
        ok("遗像无瞳孔/黑斑叠加，容器无边框，文字不裁切")

UI_BANNED = ["案卷", "anomaly_progress", "本地数据表", "未连接任何", "不连接任何", "需查询", "档案还在"]


def check_clean_ui(pages):
    blob = ""
    for rel in ("renderer.js", "app.js", "index.html"):
        path = os.path.join(ROOT, rel)
        if os.path.exists(path):
            blob += open(path, encoding="utf-8").read()
    page_text_all = " ".join(page_text(p) for p in pages)
    rules_doc = json.load(open(os.path.join(DATA, "rules.json"), encoding="utf-8"))
    stall_text = " ".join(((rules_doc.get("stall") or {}).get("texts") or []))
    hits = [word for word in UI_BANNED if word in blob or word in page_text_all or word in stall_text]
    if hits:
        err("仍含开发/免责/提示词：%s" % "、".join(hits))
    if "qw-fav-count" in blob or "qw-progress" in blob or "qw-status" in blob:
        err("仍含收藏数字/案卷入口")
    if "本页内容来自本地数据表" in blob or "不连接任何真实业务系统" in blob:
        err("页脚免责声明仍存在")

    clinic = next((p for p in pages if p.get("id") == "clinic-queue"), None)
    if not clinic:
        err("找不到 clinic-queue 页面")
        return
    text = page_text(clinic)
    for bad in ("不连接", "屏幕右下角", "需查询", "1963", "没有连接任何系统"):
        if bad in text:
            err("叫号屏仍含：%s" % bad)
    screen = next((b for b in clinic["blocks"] if b.get("type") == "screen"), None)
    if not screen or screen.get("label") != "门诊叫号屏" or screen.get("line") != "当前：A-000" or screen.get("foot") != "下一个：你":
        err("叫号屏内容不是「门诊叫号屏 / 当前：A-000 / 下一个：你」")
    link_labels = [i.get("label") for b in clinic["blocks"] if b.get("type") == "links" for i in b.get("items", [])]
    if "历史病历" not in link_labels:
        err("缺少「历史病历」入口")
    if clinic.get("updatedAt") == "2026-05-20" and "2019" in text:
        err("叫号屏更新时间与正文 2019 冲突")
    if not hits:
        ok("UI 清理：无案卷/免责/需查询/不连接，叫号屏内容与入口正确")


CIPHER_KEYS = ["morse", "t9", "caesar", "pigpen", "suzhou", "rail", "timecode", "dots", "hex", "radical"]


def check_ciphers(clues):
    groups = {}
    for clue in clues:
        key = clue.get("cipher")
        if key:
            groups[key] = groups.get(key, 0) + 1
    missing = [k for k in CIPHER_KEYS if groups.get(k, 0) < 2]
    if missing:
        err("电码类型缺少至少 2 处来源：%s" % missing)
    else:
        ok("10 类电码各 ≥2 处来源 · 共 %d 条电码线索" % sum(groups.values()))


FW_OPS = ["搜索", "尝试", "建议", "下一步", "需查询", "档案还在", "请解密", "答案", "提示"]


def check_fourth_wall(rules, pages):
    fw = rules.get("fourthWall")
    if not fw:
        err("rules.json 缺少 fourthWall 配置")
        return
    for key in ("terminal", "visitor", "status", "texts", "characters", "limits", "reducedMotion"):
        if key not in fw:
            err("fourthWall 缺少 " + key)
    texts = list((fw.get("texts") or {}).values()) + [c.get("text", "") for c in fw.get("characters") or []]
    blob = " ".join(texts)
    hits = [w for w in FW_OPS if w in blob]
    if hits:
        err("第四面墙文案含解谜操作词：%s" % hits)
    if "{terminal}" not in fw.get("status", ""):
        err("状态行缺少终端占位")
    if len(fw.get("characters") or []) < 4:
        err("第四面墙角色不足 4 个")

    app = open(os.path.join(ROOT, "app.js"), encoding="utf-8").read()
    for token in ("QWV-", "fwTerminal", "fwHash", "__QW_USER__", "URLSearchParams", "qw_visitor_name", "qw_visit_count", "QW.FourthWall"):
        if token not in app:
            err("app.js 缺少第四面墙实现：" + token)
    if "prefersReducedMotion" not in app or "reducedMotion" not in fw:
        err("缺少 reduced-motion 分支")

    banned_api = ["getUserMedia", "mediaDevices", "geolocation", "Notification.requestPermission", "navigator.permissions"]
    source = ""
    for rel in ("app.js", "renderer.js", "router.js", "state.js", "engine.js", "index.html"):
        source += open(os.path.join(ROOT, rel), encoding="utf-8").read()
    api_hits = [token for token in banned_api if token in source]
    if api_hits:
        err("出现真实权限 API：%s" % api_hits)
    if "http://" in source.replace("http://127.0.0.1", "") or "https://" in source.replace("https://api.github.com", ""):
        err("源码含外部链接")

    ending = next((p for p in pages if p.get("id") == "ending-4"), None)
    ending_text = page_text(ending) if ending else ""
    if "{称呼}" not in ending_text and "{terminal}" not in ending_text:
        err("结局四名单未使用称呼/终端占位")
    if not hits and not api_hits:
        ok("第四面墙：终端/称呼/时间/访问计数/localStorage，无权限 API 与外链")

def check_docs(rules):
    roadmap = os.path.join(ROOT, "docs", "结局路线图-剧透版.md")
    if os.path.exists(roadmap):
        text = open(roadmap, encoding="utf-8").read()
        missing = [r.get("title") for r in rules.get("endingRules") or []
                   if r.get("title") and r["title"] not in text]
        if missing:
            err("文档结局名缺失：" + "、".join(missing))
        else:
            ok("文档结局名与 rules.json 一致 · 5 条")
    else:
        err("缺少 docs/结局路线图-剧透版.md")
    for rel in ("docs/攻略-不剧透版.md", "docs/彩蛋清单.md", "docs/plan.md", "README.md", "CHANGELOG.md"):
        if not os.path.exists(os.path.join(ROOT, rel)):
            err("缺少文档：" + rel)


def check_dist():
    info_path = os.path.join(ROOT, "dist", "BUILD_INFO.json")
    if not os.path.exists(info_path):
        err("dist/BUILD_INFO.json 不存在：先运行 python tools/build.py")
        return
    try:
        info = json.load(open(info_path, encoding="utf-8"))
    except ValueError as exc:
        err("BUILD_INFO.json 解析失败：%s" % exc)
        return
    data = {name: load(name) for name in FILES}
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    canonical = canonical.replace("{terminal}", "\\u007bterminal\\u007d").replace("{称呼}", "\\u007b称呼\\u007d")
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if info.get("dataFingerprint") != digest:
        err("dist 与源码不一致：数据改过但没有重新构建（python tools/build.py）")
    else:
        ok("dist 数据指纹与源码一致 · " + digest[:16])
    counts = info.get("counts") or {}
    expected_counts = {"sites": EXPECTED["sites"], "pages": EXPECTED["pages"],
                       "clues": EXPECTED["clues"], "endingRules": EXPECTED["endings"],
                       "horrorRules": EXPECTED["horror"]}
    for key, value in expected_counts.items():
        if counts.get(key) != value:
            err("BUILD_INFO.%s 应为 %s，实际 %s" % (key, value, counts.get(key)))
    for name in ("index.html", "qingwu-yunshu.bundle.js"):
        path = os.path.join(ROOT, "dist", name)
        if not os.path.exists(path):
            err("dist 缺少 " + name)
            continue
        text = open(path, encoding="utf-8").read()
        recorded = (info.get("files") or {}).get(name) or {}
        actual = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if recorded.get("sha256") != actual:
            err("dist/%s 的 sha256 与 BUILD_INFO 不一致" % name)
        if name == "index.html":
            if 'src="http' in text or 'href="http' in text:
                err("dist/index.html 含外链")
            if "__QW_DATA__" not in text:
                err("dist/index.html 未内联数据")


def main():
    if "--files" in sys.argv[1:]:
        check_files()
    else:
        check_files()
        sites_doc = load("sites") or {}
        pages_doc = load("pages") or {}
        clues_doc = load("clues") or {}
        rules = load("rules") or {}
        intro = load("intro") or {}

        pages = pages_doc.get("pages") or []
        clue_ids = check_clues(clues_doc, pages, rules)
        sites = check_sites(sites_doc, pages)
        check_pages(pages_doc, sites, clue_ids)
        check_comments(pages)
        check_portrait_clean(pages)
        check_clean_ui(pages)
        check_fourth_wall(rules, pages)
        check_ciphers(clues_doc.get("clues") or [])
        check_rules(rules, pages, clue_ids)
        check_reachability(pages, rules)
        check_intro(intro)
        check_ui_cleanup(pages)
        check_portraits(pages)
        check_timeline(pages)
        check_messages(rules)
        check_global_terms(pages)
        check_docs(rules)
        check_dist()
        ok("规模 · %d 站 / %d 页 / %d 线索 / 5 结局 / 1 恐怖规则"
           % (len(sites), len(pages), len(clue_ids)))

    for line in notes:
        print("[OK] " + line)
    for line in errors:
        print("[ERR] " + line)
    if errors:
        print("RESULT FAIL · %d 个错误" % len(errors))
        return 1
    print("RESULT PASS · 0 个错误")
    return 0


if __name__ == "__main__":
    sys.exit(main())
