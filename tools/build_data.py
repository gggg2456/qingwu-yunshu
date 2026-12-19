#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 data/*.json 打包成 data/bundle.js（仅供 file:// 直接打开时降级使用）。

规范：JSON 是唯一数据源；本文件只做等价序列化，不做任何内容裁剪。
重新生成：python tools/build_data.py
校验一致：python tools/check_data.py
"""

import hashlib
import json
import os
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
FILES = ["sites", "pages", "clues", "rules", "intro", "portraits"]


def read_json(name):
    path = os.path.join(DATA, name + ".json")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def canonical(obj):
    text = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text.replace("{terminal}", "\\u007bterminal\\u007d").replace("{称呼}", "\\u007b称呼\\u007d")


def main():
    payload = {}
    missing = []
    for name in FILES:
        if not os.path.exists(os.path.join(DATA, name + ".json")):
            missing.append(name + ".json")
            continue
        payload[name] = read_json(name)

    if missing:
        print("缺少数据表：" + "、".join(missing), file=sys.stderr)
        return 1

    body = canonical(payload)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    text = (
        "/* GENERATED FILE — do not edit.\n"
        " * Source: data/sites.json, data/pages.json, data/clues.json, data/rules.json\n"
        " * Regenerate: python tools/build_data.py\n"
        " * sha256: %s\n"
        " */\n"
        ";(function () {\n"
        "  window.__QW_BUNDLE__ = %s;\n"
        '  window.__QW_BUNDLE_META__ = { sha256: "%s", files: %s };\n'
        "})();\n"
    ) % (digest, body, digest, json.dumps(FILES))

    out_path = os.path.join(DATA, "bundle.js")
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)

    print("bundle OK · %d bytes · sha256 %s" % (len(text.encode("utf-8")), digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
