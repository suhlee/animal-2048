#!/usr/bin/env python3
"""개발용 화면 미리보기: 브라우저를 띄워 스크린샷을 저장한다 (배포물 아님).

사용법: LD_LIBRARY_PATH=... python3 tools/preview.py
"""
from __future__ import annotations

import os

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "file://" + os.path.join(ROOT, "index.html")
OUT = os.path.join(ROOT, "docs")

MID = [
    [2, 4, 8, 16],
    [32, 64, 128, 256],
    [512, 1024, 2048, 4096],
    [2, 4, 8, 16],
]

PLAY = [
    [2, 8, 0, 4],
    [4, 32, 16, 2],
    [16, 512, 64, 128],
    [0, 8, 32, 2048],
]


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    launch = dict(args=["--disable-gpu", "--single-process", "--no-zygote",
                        "--disable-dev-shm-usage", "--autoplay-policy=no-user-gesture-required"])
    with sync_playwright() as p:
        b = p.chromium.launch(**launch)
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(URL)
        page.wait_for_timeout(600)
        page.evaluate("() => document.getElementById('toast').classList.remove('show')")
        page.screenshot(path=os.path.join(OUT, "screenshot-phone.png"))

        page.evaluate("(rows) => __animal2048.setBoard(rows, 12480)", PLAY)
        page.evaluate("() => document.getElementById('toast').classList.remove('show')")
        page.wait_for_timeout(350)
        page.screenshot(path=os.path.join(OUT, "screenshot-play.png"))

        page.evaluate("(rows) => __animal2048.setBoard(rows, 30216)", MID)
        page.evaluate("() => document.getElementById('toast').classList.remove('show')")
        page.wait_for_timeout(350)
        page.screenshot(path=os.path.join(OUT, "screenshot-all.png"))

        # 넓은 화면
        b2 = p.chromium.launch(**launch)
        ctx2 = b2.new_context(viewport={"width": 1180, "height": 880}, device_scale_factor=2,
                             locale="ko-KR")
        page2 = ctx2.new_page()
        page2.goto(URL)
        page2.wait_for_timeout(500)
        page2.evaluate("(rows) => __animal2048.setBoard(rows, 12480)", PLAY)
        page2.evaluate("() => document.getElementById('toast').classList.remove('show')")
        page2.wait_for_timeout(300)
        page2.screenshot(path=os.path.join(OUT, "screenshot-wide.png"))
        b2.close()

        print("state:", page.evaluate("() => __animal2048.state()"))
        print("errors:", errors)
        b.close()


if __name__ == "__main__":
    main()
