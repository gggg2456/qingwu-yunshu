#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""全自动发布：读 D:\\github_token.txt → 建仓/推送/打 tag/上传 Release/开 Pages。

Token 只在内存与临时 git 参数里使用；不打印、不写入 .git/config、不写进仓库。
"""

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_FILE = r"D:\github_token.txt"
REPO_NAME = "qingwu-yunshu"
TAG = "v0.5.0"
API = "https://api.github.com"
SECRET = ""


def say(text):
    if SECRET:
        text = str(text).replace(SECRET, "***")
    print(text, flush=True)


def read_token():
    global SECRET
    if not os.path.exists(TOKEN_FILE):
        raise SystemExit("找不到 %s" % TOKEN_FILE)
    with open(TOKEN_FILE, "r", encoding="utf-8") as fh:
        token = fh.read().strip()
    if not token:
        raise SystemExit("Token 文件为空")
    SECRET = token
    return token


def api(method, path, token, data=None):
    body = None
    headers = {
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "qingwu-auto-publish",
    }
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(API + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8") or "{}"
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"message": raw[:300]}
        return exc.code, payload


def run(cmd, extra_env=None, check=True):
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)
    if proc.returncode != 0 and check:
        say(proc.stdout[-800:])
        say(proc.stderr[-800:])
        raise SystemExit("命令失败：%s" % " ".join(cmd[:3]))
    return proc


def ensure_gitignore():
    path = os.path.join(ROOT, ".gitignore")
    text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    needed = ["assets/raw-portraits/", ".plan-mode/", "*.zip", "__pycache__/", "*.log", "github_token.txt"]
    additions = [line for line in needed if line not in text.splitlines()]
    if additions:
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("\n# 全自动发布补充\n" + "\n".join(additions) + "\n")
        say("gitignore 补充：%s" % "、".join(additions))
    run(["git", "add", ".gitignore"])
    run(["git", "-c", "user.name=qingwu", "-c", "user.email=qingwu@localhost",
         "commit", "-q", "--amend", "--no-edit"])
    tracked = run(["git", "ls-files"], check=False).stdout
    if "github_token.txt" in tracked or "assets/raw-portraits/" in tracked:
        raise SystemExit("敏感/原始素材被 git 跟踪，停止")


def main():
    token = read_token()
    status, user = api("GET", "/user", token)
    if status != 200:
        raise SystemExit("Token 校验失败：HTTP %s %s" % (status, user.get("message", "")))
    owner = user.get("login")
    say("Token 校验通过，OWNER=%s" % owner)

    repo = "%s/%s" % (owner, REPO_NAME)
    status, info = api("GET", "/repos/" + repo, token)
    if status == 404:
        status, info = api("POST", "/user/repos", token, {
            "name": REPO_NAME, "private": False, "auto_init": False,
            "description": "青梧云枢 · 虚拟政务平台解谜（纯前端，可离线）",
        })
        if status >= 300:
            raise SystemExit("创建仓库失败：HTTP %s %s" % (status, info.get("message", "")))
        say("仓库已创建：%s" % repo)
    elif status == 200:
        say("仓库已存在：%s" % repo)
    else:
        raise SystemExit("查询仓库失败：HTTP %s %s" % (status, info.get("message", "")))

    ensure_gitignore()
    run(["git", "branch", "-M", "main"])
    remotes = run(["git", "remote"], check=False).stdout.split()
    url = "https://github.com/%s.git" % repo
    if "origin" not in remotes:
        run(["git", "remote", "add", "origin", url])
        say("已添加 origin（不含 Token）")
    else:
        run(["git", "remote", "set-url", "origin", url])
    say("remote 已就绪：%s" % url)

    def push(ref, first=False):
        header = "Authorization: Bearer " + token
        base = ["git", "-c", "http.extraHeader=" + header, "push"]
        if first:
            base += ["-u", "origin", ref]
        else:
            base += ["origin", ref]
        proc = run(base, check=False)
        if proc.returncode != 0:
            basic = "Authorization: Basic " + base64.b64encode(("x-access-token:" + token).encode()).decode()
            alt = ["git", "-c", "http.extraHeader=" + basic, "push"]
            alt += ["-u", "origin", ref] if first else ["origin", ref]
            proc = run(alt, check=False)
        if proc.returncode != 0:
            say(proc.stderr[-500:])
            raise SystemExit("推送失败：%s" % ref)
        say("推送成功：%s" % ref)

    push("main", first=True)
    tags = run(["git", "tag", "-l", TAG]).stdout.strip()
    if not tags:
        run(["git", "-c", "user.name=qingwu", "-c", "user.email=qingwu@localhost",
             "tag", "-a", TAG, "-m", "青梧云枢 " + TAG])
    push(TAG)

    say("上传 Release 资产…")
    proc = run([sys.executable, "tools/release_github.py"], extra_env={"GITHUB_TOKEN": token,
                                                                       "GITHUB_OWNER": owner,
                                                                       "GITHUB_REPO": REPO_NAME},
               check=False)
    say(proc.stdout.strip()[-600:])
    if proc.returncode != 0:
        say(proc.stderr.strip()[-600:])
        raise SystemExit("Release 上传失败")

    say("启用 GitHub Pages（workflow 构建）…")
    status, pages = api("GET", "/repos/%s/pages" % repo, token)
    if status == 404:
        status, pages = api("POST", "/repos/%s/pages" % repo, token, {"build_type": "workflow"})
    else:
        status, pages = api("PUT", "/repos/%s/pages" % repo, token, {"build_type": "workflow"})
    if status >= 300:
        say("Pages 启用失败：HTTP %s %s" % (status, pages.get("message", "")))
    else:
        say("Pages 已启用：%s" % pages.get("html_url", ""))

    status, runs = api("GET", "/repos/%s/actions/runs?per_page=1" % repo, token)
    run_info = ""
    if status == 200 and runs.get("workflow_runs"):
        latest = runs["workflow_runs"][0]
        run_info = "%s (%s)" % (latest.get("html_url"), latest.get("status"))
    status, rel = api("GET", "/repos/%s/releases/tags/%s" % (repo, TAG), token)
    assets = [a.get("name") for a in rel.get("assets", [])] if status == 200 else []

    say("---")
    say("仓库：https://github.com/%s" % repo)
    say("Pages：https://%s.github.io/%s/" % (owner.lower(), REPO_NAME))
    say("Release：https://github.com/%s/releases/tag/%s" % (repo, TAG))
    say("Release 资产：%s" % (", ".join(assets) or "无"))
    say("Actions：%s" % (run_info or "尚未触发"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
