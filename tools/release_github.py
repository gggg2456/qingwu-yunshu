#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 Release zip 上传到 GitHub Releases（可选；不落盘、不打印 Token）。

环境变量：
  GITHUB_TOKEN   必填
  GITHUB_OWNER   必填
  GITHUB_REPO    必填
  GITHUB_TAG     可选，默认 v0.5.0
  GITHUB_API     可选，默认 https://api.github.com

用法：python tools/release_github.py [--dry-run] [zip路径]
"""

import json
import os
import sys
import urllib.error
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_ZIP = os.path.join(ROOT, "qingwu-yunshu-v0.5.0.zip")


def need(name):
    value = os.environ.get(name)
    if not value:
        raise SystemExit("缺少环境变量：%s" % name)
    return value


def api(method, url, token, data=None, content_type="application/json"):
    body = None
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "qingwu-yunshu-release",
    }
    if data is not None:
        body = data if isinstance(data, bytes) else json.dumps(data).encode("utf-8")
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", "replace")
        return exc.code, {"error": payload}


def main():
    dry = "--dry-run" in sys.argv[1:]
    zip_path = next((arg for arg in sys.argv[1:] if arg.lower().endswith(".zip")), DEFAULT_ZIP)
    if not os.path.exists(zip_path):
        raise SystemExit("找不到 zip：%s" % zip_path)

    missing = [name for name in ("GITHUB_TOKEN", "GITHUB_OWNER", "GITHUB_REPO") if not os.environ.get(name)]
    if missing:
        print("缺少环境变量：%s（Token 不会被打印）" % "、".join(missing))
        print("未发起任何网络请求。设置后重跑：python tools/release_github.py")
        return 2

    token = os.environ["GITHUB_TOKEN"]
    owner = os.environ["GITHUB_OWNER"]
    repo = os.environ["GITHUB_REPO"]
    tag = os.environ.get("GITHUB_TAG", "v0.5.0")
    base = os.environ.get("GITHUB_API", "https://api.github.com").rstrip("/")
    name = os.path.basename(zip_path)
    print("目标：%s/%s · tag=%s · 资产=%s（%d 字节）" % (owner, repo, tag, name, os.path.getsize(zip_path)))
    if dry:
        print("dry-run：不发起请求")
        return 0

    status, release = api("GET", "%s/repos/%s/%s/releases/tags/%s" % (base, owner, repo, tag), token)
    if status == 404:
        status, release = api("POST", "%s/repos/%s/%s/releases" % (base, owner, repo), token, {
            "tag_name": tag, "name": "青梧云枢 " + tag, "draft": False, "prerelease": False,
            "body": "离线包：" + name,
        })
    if status >= 300:
        print("创建/获取 Release 失败：HTTP %s" % status)
        print(release.get("error", "")[:400])
        return 1
    release_id = release.get("id")
    upload_base = release.get("upload_url", "").split("{")[0] or "https://uploads.github.com/repos/%s/%s/releases/%s/assets" % (owner, repo, release_id)

    with open(zip_path, "rb") as fh:
        payload = fh.read()
    status, result = api("POST", upload_base + "?name=" + urllib.request.quote(name), token,
                         payload, "application/zip")
    if status == 422:
        # 同名资产已存在：先删除再上传
        status_assets, assets = api("GET", "%s/repos/%s/%s/releases/%s/assets" % (base, owner, repo, release_id), token)
        for asset in assets if isinstance(assets, list) else []:
            if asset.get("name") == name:
                api("DELETE", "%s/repos/%s/%s/releases/assets/%s" % (base, owner, repo, asset.get("id")), token)
        status, result = api("POST", upload_base + "?name=" + urllib.request.quote(name), token,
                             payload, "application/zip")
    if status >= 300:
        print("上传失败：HTTP %s" % status)
        print(result.get("error", "")[:400])
        return 1
    print("上传成功：%s（%d 字节）" % (result.get("name", name), result.get("size", len(payload))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
