#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""构建青梧云枢单机包（dist/）。

产物：
  dist/index.html                 自包含页面：CSS 内联 + 全部 JS 内联 + 四张数据表内联
  dist/qingwu-yunshu.bundle.js    同一份 JS + 数据（可被其它壳复用）
  dist/BUILD_INFO.json            版本 / 构建时间 / 数据指纹 / 计数 / 文件哈希

约束：
  - 不复制 styles/ 与 data/ 目录，不产生任何外部请求；
  - 页面里不允许出现 src="http、"href="http，也不允许再引用 data/*.json。

用法：python tools/build.py
"""

import hashlib
import json
import os
import re
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
DATA = os.path.join(ROOT, "data")

VERSION = "0.5.6"
PHASE = 5
DATA_FILES = ["sites", "pages", "clues", "rules", "intro", "portraits"]
JS_FILES = ["state.js", "renderer.js", "search.js", "engine.js", "router.js", "app.js"]


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main():
    os.makedirs(DIST, exist_ok=True)

    payload = {}
    for name in DATA_FILES:
        with open(os.path.join(DATA, name + ".json"), "r", encoding="utf-8") as fh:
            payload[name] = json.load(fh)

    data_json = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    data_json = data_json.replace("{terminal}", "\\u007bterminal\\u007d").replace("{称呼}", "\\u007b称呼\\u007d")
    data_fingerprint = sha256_text(data_json)

    js_parts = []
    for name in JS_FILES:
        js_parts.append("/* ===== %s ===== */\n%s" % (name, read_text(os.path.join(ROOT, name))))
    js_code = "\n\n".join(js_parts)

    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    header = (
        "/* 青梧云枢 · 单机包 v%s\n"
        " * 构建时间：%s\n"
        " * 数据指纹：%s\n"
        " * 无外部依赖；数据已内联，运行时不发起任何 fetch。\n"
        " */\n" % (VERSION, stamp, data_fingerprint)
    )
    import base64
    inline_portraits = {}
    try:
        portrait_doc = payload["portraits"]["portraits"]
        for pid, item in portrait_doc.items():
            rel = item.get("file") or ""
            path = os.path.join(ROOT, rel)
            if rel and os.path.exists(path):
                with open(path, "rb") as fh:
                    inline_portraits[pid] = "data:image/jpeg;base64," + base64.b64encode(fh.read()).decode("ascii")
    except Exception:
        inline_portraits = {}
    portrait_js = "window.__QW_PORTRAITS__ = " + json.dumps(inline_portraits, ensure_ascii=False) + ";\n"
    bundle = header + portrait_js + "window.__QW_DATA__ = " + data_json + ";\n\n" + js_code + "\n"

    # ---- index.html：内联 CSS 与 bundle ----
    html = read_text(os.path.join(ROOT, "index.html"))
    css = read_text(os.path.join(ROOT, "styles/base.css")) + "\n\n" + read_text(os.path.join(ROOT, "styles/sites.css"))

    html = re.sub(
        r'<link rel="stylesheet" href="styles/base\.css">\s*<link rel="stylesheet" href="styles/sites\.css">',
        "<style>\n" + css.replace("</style>", "<\\/style>") + "\n</style>",
        html,
        count=1,
    )
    html = re.sub(r'<script src="[^"]+" defer></script>\s*', "", html)
    html = html.replace("</body>", "<script>\n" + bundle + "</script>\n</body>")
    html = html.replace(
        "<!DOCTYPE html>",
        "<!DOCTYPE html>\n<!-- 青梧云枢 单机包 v%s · %s · data %s -->" % (VERSION, stamp, data_fingerprint[:16]),
        1,
    )

    if 'src="http' in html or 'href="http' in html:
        raise SystemExit("构建失败：index.html 里出现了外部地址")
    if "data/pages.json" in html:
        raise SystemExit("构建失败：index.html 仍在引用 data/ 目录")

    index_path = os.path.join(DIST, "index.html")
    bundle_path = os.path.join(DIST, "qingwu-yunshu.bundle.js")
    with open(index_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(html)
    with open(bundle_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(bundle)

    index_text = read_text(index_path)
    bundle_text = read_text(bundle_path)

    info = {
        "name": "青梧云枢",
        "version": VERSION,
        "phase": PHASE,
        "builtAt": stamp,
        "offline": True,
        "dependencies": [],
        "dataFingerprint": data_fingerprint,
        "counts": {
            "sites": len(payload["sites"].get("sites", [])),
            "pages": len(payload["pages"].get("pages", [])),
            "clues": len(payload["clues"].get("clues", [])),
            "puzzleRules": len(payload["rules"].get("puzzleRules", [])),
            "endingRules": len(payload["rules"].get("endingRules", [])),
            "horrorRules": len(payload["rules"].get("horrorRules", [])),
        },
        "files": {
            "index.html": {"bytes": len(index_text.encode("utf-8")), "sha256": sha256_text(index_text)},
            "qingwu-yunshu.bundle.js": {"bytes": len(bundle_text.encode("utf-8")), "sha256": sha256_text(bundle_text)},
        },
    }
    with open(os.path.join(DIST, "BUILD_INFO.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print("dist OK · index.html %d bytes · bundle.js %d bytes"
          % (info["files"]["index.html"]["bytes"], info["files"]["qingwu-yunshu.bundle.js"]["bytes"]))
    print("fingerprint %s" % data_fingerprint)
    print("counts %s" % json.dumps(info["counts"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
