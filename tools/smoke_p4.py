# -*- coding: utf-8 -*-
"""v0.5 单会话冒烟：一条浏览器会话内覆盖核心链路 + 5 张截图。

输出 verify-out/smoke-report.json（逐条 ok/detail），截图写入 docs/screenshots/。
不做全量断言，只覆盖：开场、跳过、无线索板、搜索篡改、LISTEN 直输、404、收藏、
结局五（无返回标题 + 父亲没有回头）、锁页灰字（可选等待）、控制台错误。
"""

import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import verify as V

ROOT = V.ROOT
OUT = os.path.join(ROOT, "verify-out")
SHOTS = V.SCREENSHOT_DIR
RESULTS = []


def record(cid, name, ok, detail):
    RESULTS.append({"id": cid, "name": name, "ok": bool(ok), "detail": detail})
    print("[%s] %s %s · %s" % ("PASS" if ok else "FAIL", cid, name, detail), flush=True)


async def main():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(SHOTS, exist_ok=True)
    server = V.StaticServer().start()
    base = server.base
    browser = V.Browser(V.find_edge(), profile=os.path.join(OUT, "smoke-profile"))
    try:
        await browser.__aenter__()
        await browser.nav(base + "/")
        await browser.ready()

        # 1) 开场五画面
        if await browser.eval("!document.getElementById('qw-intro').hidden"):
            await browser.screenshot(V.screenshot_path("20-intro.png"))
        screens = []
        for _ in range(5):
            sid = await browser.eval(
                "(document.querySelector('[data-intro-screen]')||{}).getAttribute ?"
                " document.querySelector('[data-intro-screen]').getAttribute('data-intro-screen') : null")
            screens.append(sid)
            if sid in (None, "home", "loading"):
                break
            await browser.click("[data-intro-next]")
            await asyncio.sleep(0.4)
        record("S-01", "开场五画面按序", screens[:4] == ["lock", "chat", "preview", "loading"],
               "→".join(str(s) for s in screens))

        # 等待加载页结束（87% 停 2 秒）
        await asyncio.sleep(2.8)
        skipped = not (await browser.eval("!document.getElementById('qw-intro').hidden"))
        goal = await browser.eval("!document.getElementById('qw-goal').hidden")
        prefill = await browser.eval("document.getElementById('qw-search-input').value")
        record("S-02", "加载后进入首页且保留目标条/预填", skipped and goal and prefill == "周予安",
               "intro_hidden=%s；goal=%s；prefill=%s" % (skipped, goal, prefill))

        # 2) 无线索板
        board = await browser.eval("!!document.getElementById('qw-board')")
        text = await browser.eval("document.body.textContent")
        record("S-03", "无线索板 UI/文案", board is False and "线索板" not in text,
               "board=%s；文案=%s" % (board, "线索板" in text))
        await browser.screenshot(V.screenshot_path("16-no-clueboard.png"))

        # 3) 搜索 + 历史篡改
        await browser.search("归巢礼")
        await asyncio.sleep(0.5)
        history = json.loads(await browser.eval("JSON.stringify(QWState.getState().searchHistory.map(r=>r.q))"))
        record("S-04", "搜索历史多出「替身名单」", "替身名单" in history, json.dumps(history, ensure_ascii=False))
        await browser.screenshot(V.screenshot_path("18-tampered-history.png"))

        # 4) 404
        await browser.nav(base + "/#/nope/nowhere")
        await asyncio.sleep(0.4)
        page_text = await browser.page_text()
        record("S-05", "404 文案", "你走错了。回去。" in page_text, page_text[:30])
        await browser.screenshot(V.screenshot_path("17-404.png"))

        # 5) 面馆 LISTEN 直输 / LIS 拒绝
        await browser.nav(base + "/#/noodle/noodle-admin")
        await asyncio.sleep(0.3)
        await browser.submit_form("noodle_admin_login",
                                  {"account": "qingwu0512", "password": "20190512", "log": "LIS"})
        await asyncio.sleep(0.4)
        rejected = await browser.form_message("noodle_admin_login")
        await browser.submit_form("noodle_admin_login",
                                  {"account": "qingwu0512", "password": "20190512", "log": "LISTEN"})
        await asyncio.sleep(0.6)
        landed = await browser.current_page_id()
        record("S-06", "LISTEN 直输通过、LIS 被拒",
               "不对" in rejected and landed == "noodle-admin-log",
               "rejected=%s；landed=%s" % (rejected[:12], landed))

        # 6) 收藏夹只存标题+链接
        await browser.nav(base + "/#/wechat/wechat-obituary")
        await asyncio.sleep(0.3)
        await browser.click("[data-fav-page]")
        await asyncio.sleep(0.3)
        favs = json.loads(await browser.eval("JSON.stringify(QWState.getState().favorites)"))
        ok = bool(favs) and set(favs[0].keys()) == {"title", "hash"}
        record("S-07", "收藏夹字段仅 title/hash", ok, json.dumps(favs, ensure_ascii=False)[:100])

        # 7) 结局一 → 二周目 → 告诉 → 结局五
        await V._walk_to_ending1(browser, base)
        ending1 = await browser.eval("location.hash")
        await browser.click("[data-ending-action='newgame']")
        await asyncio.sleep(0.6)
        await browser.eval("(() => { const bt = document.querySelector('button[data-choice=\"tell\"][data-rule=\"cycle2_father\"]'); bt.click(); return 'ok'; })()")
        await asyncio.sleep(0.7)
        text5 = await browser.page_text()
        no_title = await browser.eval("document.querySelectorAll('[data-ending-action=\"title\"]').length")
        state = json.loads(await browser.eval("JSON.stringify(QWState.getState())"))
        record("S-08", "结局五：无返回标题 + 父亲没有回头",
               "ending-1" in ending1 and "父亲没有回头" in text5
               and no_title == 0 and state["flags"].get("ending_5_reached") is True,
               "ending1=%s；无返回=%s；cycle=%s" % ("ending-1" in ending1, no_title == 0, state["cycle"]))
        await browser.screenshot(V.screenshot_path("19-ending5-no-return.png"))

        # 8) 控制台
        record("S-09", "单会话无 console 错误", not browser.console_errors,
               "0 条" if not browser.console_errors else "；".join(browser.console_errors)[:200])

        # 9) 锁页灰字（30 秒，单独冒烟里跑一次）
        await browser.nav(base + "/#/home/cycle2-father")
        await asyncio.sleep(31)
        foot = await browser.eval("(document.getElementById('qw-lock-foot')||{}).textContent || ''")
        record("S-10", "锁页 30 秒灰字", "这里没有你要找的东西。" in foot, foot[:30])

        suite_ok = sum(1 for r in RESULTS if r["ok"])
        payload = {"generatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                   "summary": {"total": len(RESULTS), "passed": suite_ok, "failed": len(RESULTS) - suite_ok},
                   "checks": RESULTS,
                   "note": "单会话降级冒烟；全量 102 项受限于本机 headless Edge 连续会话挂起，未产出完整报告"}
        with open(os.path.join(OUT, "smoke-report.json"), "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        print("SMOKE %d/%d" % (suite_ok, len(RESULTS)))
    finally:
        try:
            await browser.close_gracefully()
        except Exception:
            pass
        server.stop()


if __name__ == "__main__":
    asyncio.run(main())
