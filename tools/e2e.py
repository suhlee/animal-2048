#!/usr/bin/env python3
"""브라우저에서 실제로 게임을 돌려 보는 E2E 점검 (개발/검증용).

- 이동·합체·점수·되돌리기·새 게임·모드 전환
- 2048 달성 시트, 게임오버 시트
- 소리(배경음/효과음) 재생과 토글
- 저장(최고점·도감·이어하기)
- 화면 넘침/콘솔 오류 없음

사용법: python3 tools/e2e.py   (playwright 필요)
"""
from __future__ import annotations

import os
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "file://" + os.path.join(ROOT, "index.html")
FAILS: list[str] = []


def ok(cond, msg):
    print(("  ✓ " if cond else "  ✗ ") + msg)
    if not cond:
        FAILS.append(msg)


def state(page):
    return page.evaluate("() => __animal2048.state()")


def board_values(page):
    s = state(page)
    grid = [[0] * s["size"] for _ in range(s["size"])]
    for t in s["tiles"]:
        grid[t["r"]][t["c"]] = t["value"]
    return grid


def set_board(page, rows, score=0):
    page.evaluate("([r, s]) => __animal2048.setBoard(r, s)", [rows, score])
    page.wait_for_timeout(60)


def main() -> None:
    errors: list[str] = []
    launch = dict(args=["--disable-gpu", "--single-process", "--no-zygote",
                        "--disable-dev-shm-usage", "--autoplay-policy=no-user-gesture-required"])
    with sync_playwright() as p:
        b = p.chromium.launch(**launch)
        ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                            is_mobile=True, has_touch=True, locale="ko-KR")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console: {m.text}") if m.type == "error" else None)
        page.goto(URL)
        page.wait_for_timeout(700)

        print("\n[1] 첫 화면")
        s = state(page)
        ok(s["size"] == 4, "기본 4×4")
        ok(len(s["tiles"]) == 2, "타일 2개로 시작")
        ok(all(t["value"] in (2, 4) for t in s["tiles"]), "시작 타일은 2 또는 4")
        ok(page.locator(".cell").count() == 16, "빈 칸 16개")
        ok(page.locator(".dex .chip").count() == 12, "도감 칩 12개")
        sw = page.evaluate("() => [document.documentElement.scrollWidth, window.innerWidth]")
        ok(sw[0] <= sw[1], f"가로 넘침 없음 ({sw[0]} ≤ {sw[1]})")
        doc = page.evaluate("() => document.documentElement.scrollHeight")
        ok(doc <= 900, f"세로 높이 적당 ({doc}px)")

        print("\n[2] 이동과 합체")
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(320)
        g = board_values(page)
        ok(g[0][0] == 4, f"2+2 → 4 (왼쪽 위: {g[0][0]})")
        ok(state(page)["score"] == 4, f"점수 +4 (실제 {state(page)['score']})")
        ok(state(page)["domTiles"] == 2, "합체 후 새 타일 1개 등장")

        print("\n[3] 되돌리기")
        page.click("#btnUndo")
        page.wait_for_timeout(200)
        s = state(page)
        ok(s["score"] == 0, "점수 원복")
        ok(sorted(t["value"] for t in s["tiles"]) == [2, 2], "타일 원복")

        print("\n[4] 한 번에 한 번만 합체")
        set_board(page, [[4, 2, 2, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(320)
        g = board_values(page)
        ok(g[0][0] == 4 and g[0][1] == 4, f"4 | 2+2 → 4 | 4 ({g[0][:2]})")

        print("\n[5] 방향키·WASD·화면 밀기")
        set_board(page, [[0, 0, 0, 2], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.keyboard.press("d")
        page.wait_for_timeout(300)
        ok(board_values(page)[0][3] == 2, "D 키로 오른쪽 이동")
        set_board(page, [[0, 0, 0, 2], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.keyboard.press("ArrowDown")
        page.wait_for_timeout(300)
        ok(board_values(page)[3].count(2) >= 1, "아래 방향키 이동")
        # 화면 밀기 (터치 이벤트 직접 발생)
        set_board(page, [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 2, 0], [0, 0, 0, 0]])
        page.evaluate("""() => {
          const el = document.getElementById('board');
          const r = el.getBoundingClientRect();
          const mk = (t, x, y) => new Touch({identifier: 1, target: el, clientX: x, clientY: y});
          const x0 = r.left + r.width / 2, y0 = r.top + r.height / 2;
          el.dispatchEvent(new TouchEvent('touchstart', {bubbles: true, cancelable: true, touches: [mk('start', x0, y0)], changedTouches: [mk('start', x0, y0)]}));
          el.dispatchEvent(new TouchEvent('touchmove', {bubbles: true, cancelable: true, touches: [mk('move', x0 + 80, y0)], changedTouches: [mk('move', x0 + 80, y0)]}));
          el.dispatchEvent(new TouchEvent('touchend', {bubbles: true, cancelable: true, touches: [], changedTouches: [mk('end', x0 + 80, y0)]}));
        }""")
        page.wait_for_timeout(320)
        ok(board_values(page)[2][3] == 2, "오른쪽으로 밀기 동작")

        print("\n[6] 2048 달성")
        set_board(page, [[1024, 1024, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], 20000)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(420)
        s = state(page)
        ok(s["sheet"] == "win", f"2048 달성 시트 표시 ({s['sheet']})")
        ok("유니콘" in page.locator("#overlay").inner_text(), "유니콘 안내 문구")
        ok(2048 in s["dex"], "도감에 유니콘 등록")
        page.click("#overlay .act:has-text('계속하기')")
        page.wait_for_timeout(200)
        ok(state(page)["sheet"] is None, "계속하기로 닫힘")

        print("\n[7] 게임 오버")
        # 마지막 한 칸이 새 타일로 채워지며 막히는 상황 (난수 고정)
        page.evaluate("() => { window.__rand = Math.random; Math.random = () => 0.5; }")
        set_board(page, [[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 4, 2, 4]], 500)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(420)
        page.evaluate("() => { Math.random = window.__rand; }")
        s = state(page)
        ok(s["over"] is True, "더 움직일 수 없음")
        ok(s["sheet"] == "gameover", f"게임오버 시트 ({s['sheet']})")
        page.click("#overlay .act:has-text('되돌리기')")
        page.wait_for_timeout(250)
        ok(state(page)["sheet"] is None, "게임오버에서 되돌리기")

        print("\n[8] 5×5 쉬움 모드")
        page.click(".mode button[data-size='5']")
        page.wait_for_timeout(200)
        if state(page)["sheet"] == "confirm":
            page.click("#overlay .act:has-text('새 게임')")
            page.wait_for_timeout(300)
        s = state(page)
        ok(s["size"] == 5, "5×5 로 전환")
        ok(page.locator(".cell").count() == 25, "칸 25개")
        page.click(".mode button[data-size='4']")
        page.wait_for_timeout(200)
        if state(page)["sheet"] == "confirm":
            page.click("#overlay .act:has-text('새 게임')")
            page.wait_for_timeout(300)
        ok(state(page)["size"] == 4, "4×4 로 복귀")

        print("\n[9] 소리")
        page.click("#board", position={"x": 30, "y": 30})
        page.wait_for_timeout(600)
        a = page.evaluate("() => __animal2048.audio()")
        ok(a["unlocked"] is True, "첫 터치에서 소리 잠금 해제")
        playing = page.evaluate("""() => {
          const bgm = [...document.querySelectorAll('audio')].find(x => x.src.includes('bgm'));
          return bgm ? {paused: bgm.paused, t: bgm.currentTime, ended: bgm.ended} : null;
        }""")
        # 오디오 엘리먼트는 new Audio() 로 만들어져 DOM 에 없다 → 재생 여부는 카운터로 확인
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(400)
        c = page.evaluate("() => __animal2048.counters()")
        ok(c["slide"] >= 1, f"미끄러짐 효과음 재생 카운트 ({c['slide']})")
        ok(c["merge"] >= 1, f"합체 효과음 재생 카운트 ({c['merge']})")
        page.click("#btnSfx")
        page.wait_for_timeout(100)
        before = page.evaluate("() => __animal2048.counters().merge")
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(300)
        ok(page.evaluate("() => __animal2048.audio().sfxOn") is False, "효과음 끄기 저장")
        page.click("#btnSfx")
        page.wait_for_timeout(100)

        print("\n[10] 저장과 이어하기")
        page.evaluate("() => localStorage.clear()")
        page.reload()
        page.wait_for_timeout(600)
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], 100)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(350)
        before = state(page)
        page.reload()
        page.wait_for_timeout(600)
        after = state(page)
        ok(after["score"] == before["score"], "새로 열어도 점수 유지(이어하기)")
        ok(len(after["tiles"]) == len(before["tiles"]), "판 그대로 복원")
        ok(after["best"] >= before["score"], "최고점 저장")
        ok(4 in after["dex"], "도감 저장")

        print("\n[11] 연타·무작위 플레이")
        import random as _random
        _random.seed(11)
        page.evaluate("() => __animal2048.newGame(4)")
        page.wait_for_timeout(200)
        keys = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"]
        for i in range(150):
            page.keyboard.press(keys[_random.randrange(4)])
            if i % 25 == 0:
                page.wait_for_timeout(40)
        page.wait_for_timeout(700)
        s = state(page)
        ok(s["domTiles"] == len(s["tiles"]), f"빠르게 눌러도 타일 수 일치 ({s['domTiles']} / {len(s['tiles'])})")
        ok(page.locator("#tiles .tile").count() == len(s["tiles"]), "화면 타일 수 일치")
        ok(s["score"] >= 0 and not errors, f"연타 중 오류 없음 ({errors[:2]})")

        print("\n[12] 오류·외부 요청 없음")
        ok(not errors, f"콘솔 오류 없음 ({errors[:3]})")
        reqs: list[str] = []
        page.on("request", lambda r: reqs.append(r.url))
        page.reload()
        page.wait_for_timeout(500)
        external = [u for u in reqs if not u.startswith("file://")]
        ok(not external, f"외부 요청 없음 ({external[:3]})")

        b.close()

    print("\n" + ("✅ 전부 통과" if not FAILS else f"❌ 실패 {len(FAILS)}건"))
    for f in FAILS:
        print("   -", f)
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
