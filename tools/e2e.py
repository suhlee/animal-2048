#!/usr/bin/env python3
"""브라우저에서 실제로 게임을 돌려 보는 E2E 점검 (개발/검증용).

- 이동·합체·점수·되돌리기·다시하기(한 번에 새 판)·모드 전환
- 2048 달성 시트, 게임오버 시트
- 소리(배경음/효과음) 재생과 토글
- 저장(최고점·도감·이어하기)
- 화면 넘침/콘솔 오류 없음

사용법: python3 tools/e2e.py   (playwright 필요)
"""
from __future__ import annotations

import os
import re
import sys

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "file://" + os.path.join(ROOT, "index.html")
FAILS: list[str] = []


# 타일 이동·합체 연출을 프레임 단위로 기록하는 도우미 (페이지에 설치)
RECORDER_JS = """
() => {
  window.__animStart = function (ms) {
    const frames = [];
    const t0 = performance.now();
    window.__animFrames = frames;
    window.__animT0 = t0;
    window.__pressRel = null;
    function sample() {
      const now = performance.now();
      const tiles = {};
      document.querySelectorAll('#tiles .tile').forEach(function (el) {
        const inner = el.querySelector('.tile-inner');
        const cs = getComputedStyle(el);
        const mm = new DOMMatrix(cs.transform === 'none' ? '' : cs.transform);
        const ics = inner ? getComputedStyle(inner) : null;
        const im = ics ? new DOMMatrix(ics.transform === 'none' ? '' : ics.transform) : null;
        tiles[el.dataset.id] = {
          x: Math.round(mm.m41 * 100) / 100,
          y: Math.round(mm.m42 * 100) / 100,
          cls: el.className,
          scale: im ? Math.round(Math.hypot(im.a, im.b) * 1000) / 1000 : 1,
          op: ics ? Number(ics.opacity) : 1,
          ghost: el.classList.contains('ghost'),
          isNew: el.classList.contains('new'),
          merging: el.classList.contains('merging'),
          pop: el.classList.contains('pop')
        };
      });
      frames.push({
        t: now - t0,
        tiles: tiles,
        ghosts: document.querySelectorAll('#tiles .tile.ghost').length
      });
      if (now - t0 < ms) requestAnimationFrame(sample);
    }
    requestAnimationFrame(sample);
  };
}
"""


def install_recorder(page):
    page.evaluate(RECORDER_JS)


def matrix_xy(tf: str) -> tuple[float, float]:
    if not tf or tf == "none":
        return (0.0, 0.0)
    nums = [float(v) for v in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", tf)]
    if len(nums) < 6:
        return (0.0, 0.0)
    return (nums[4], nums[5])


def record_move(page, key: str, ms: int) -> dict:
    """키를 누르고 ms 동안 화면을 프레임 단위로 기록한다.

    누른 시각도 페이지 안에서 재어 같은 시계로 비교한다(원격 지연 영향 없음)."""
    page.evaluate("(ms) => window.__animStart(ms)", ms)
    page.wait_for_timeout(20)
    page.evaluate(
        "(key) => { window.__pressRel = performance.now() - window.__animT0;"
        " window.dispatchEvent(new KeyboardEvent('keydown', { key: key, bubbles: true })); }",
        key,
    )
    page.wait_for_timeout(ms + 220)
    frames = page.evaluate("() => window.__animFrames")
    press_rel = page.evaluate("() => window.__pressRel") or 0.0

    out = {
        "frames_data": frames,
        "press_rel": press_rel,
        "ghost_peak": max((f["ghosts"] for f in frames), default=0),
        "ghost_after": frames[-1]["ghosts"] if frames else -1,
        "merge_hidden": False,
        "merge_pop": None,
        "new_delay": False,
    }

    # 합체 결과가 미끄러지는 동안 scale 0 으로 숨었는지
    out["merge_hidden"] = any(
        t["merging"] and t["scale"] < 0.05 and t["op"] < 0.1
        for f in frames for t in f["tiles"].values()
    )
    peaks = [t["scale"] for f in frames for t in f["tiles"].values() if t["pop"]]
    if peaks:
        out["merge_pop"] = max(peaks)

    # 새 타일은 착지(100ms) 전에는 보이지 않고, 뒤에 나타난다
    born = [(f["t"], t["scale"]) for f in frames for t in f["tiles"].values() if t["isNew"]]
    if born:
        early = [s for (tm, s) in born if tm < 70]
        late = [s for (tm, s) in born if tm > 280]
        out["new_delay"] = bool(early) and max(early) < 0.3 and bool(late) and max(late) > 0.9

    # 착지 뒤 타일이 모두 제 칸에 있는지
    nodes = page.evaluate("() => __animal2048.tileNodes()")
    out["final_ok"] = all(
        abs(matrix_xy(n["tf"])[0] - n["ex"]) <= 0.6 and abs(matrix_xy(n["tf"])[1] - n["ey"]) <= 0.6
        for n in nodes
    )
    return out


def slide_track(rec: dict):
    """가장 크게 움직인 타일의 이동 궤적을 뽑는다."""
    frames = rec["frames_data"]
    if not frames:
        return None
    first, last = frames[0], frames[-1]
    best = None
    for tid, t0 in first["tiles"].items():
        t1 = last["tiles"].get(tid)
        if not t1:
            continue
        dx, dy = abs(t1["x"] - t0["x"]), abs(t1["y"] - t0["y"])
        if max(dx, dy) < 1:
            continue
        axis = "x" if dx >= dy else "y"
        start, end = t0[axis], t1[axis]
        span = abs(end - start)
        between, vals = [], []
        first_ms = land_ms = None
        for f in frames:
            t = f["tiles"].get(tid)
            if not t:
                continue
            v = t[axis]
            vals.append(v)
            if first_ms is None and abs(v - start) > 1:
                first_ms = f["t"]
            if land_ms is None and abs(v - end) <= 0.6:
                land_ms = f["t"]
            if 0.06 < abs(v - start) / span < 0.94:
                between.append(f["t"])
        if first_ms is None:
            continue
        direction = 1 if end > start else -1
        moving = [v for v in vals if abs(v - start) > 0.6 and abs(v - end) > 0.6]
        monotonic = all((b - a) * direction >= -0.7 for a, b in zip(moving, moving[1:]))
        cand = {
            "axis": axis, "start": start, "end": end, "between": between,
            "first_ms": first_ms, "land_ms": land_ms if land_ms is not None else -1,
            "react_ms": first_ms - rec["press_rel"],
            "duration_ms": (land_ms - first_ms) if land_ms is not None else -1,
            "monotonic": monotonic, "span": span,
        }
        if best is None or span > best["span"]:
            best = cand
    return best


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
    launch = dict(args=["--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
                        "--autoplay-policy=no-user-gesture-required"])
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

        print("\n[2b] 오리지널 2048 식 미끄러짐 연출")
        install_recorder(page)
        # 타일 DOM 은 계속 살아 있고, transform 이 100ms 동안 부드럽게 이동한다
        set_board(page, [[0, 0, 0, 2], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 2, 0]])
        rec = record_move(page, "ArrowLeft", 420)
        track = slide_track(rec)
        if track is None:
            ok(False, "미끄러지는 타일을 찾지 못함")
        else:
            ok(len(track["between"]) >= 3,
               f"목적지까지 중간 위치를 거치며 미끄러짐 (중간 프레임 {len(track['between'])}개)")
            ok(track["react_ms"] <= 50, f"누른 직후 바로 출발 ({track['react_ms']:.0f}ms)")
            ok(70 <= track["duration_ms"] <= 140,
               f"약 100ms 동안 미끄러진 뒤 착지 ({track['duration_ms']:.0f}ms)")
            ok(track["monotonic"], "중간에 튀지 않고 한 방향으로 이동")
        ok(rec["final_ok"], "착지 뒤 모든 타일이 칸에 정확히 맞음")

        print("\n[2c] 합체 연출 — 결과 타일은 착지 뒤에 팝")
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        rec = record_move(page, "ArrowLeft", 480)
        ok(rec["ghost_peak"] == 1, f"미끄러지는 동안 흡수된 타일이 유령으로 남음 ({rec['ghost_peak']})")
        ok(rec["ghost_after"] == 0, f"착지 뒤 유령 타일 제거 ({rec['ghost_after']})")
        ok(rec["merge_hidden"], "합체 결과 타일은 미끄러지는 동안 보이지 않음 (scale 0)")
        ok(rec["merge_pop"] is not None and rec["merge_pop"] > 1.1,
           f"착지 뒤 팝으로 커졌다가 자리잡음 (peak scale {rec['merge_pop'] or 0:.2f})")
        ok(rec["new_delay"], "새 타일은 착지 뒤에 나타남")
        ok(rec["final_ok"], "착지 뒤 타일이 모두 칸에 정확히 맞음")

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
            page.click("#overlay .act:has-text('다시하기')")
            page.wait_for_timeout(300)
        s = state(page)
        ok(s["size"] == 5, "5×5 로 전환")
        ok(page.locator(".cell").count() == 25, "칸 25개")
        page.click(".mode button[data-size='4']")
        page.wait_for_timeout(200)
        if state(page)["sheet"] == "confirm":
            page.click("#overlay .act:has-text('다시하기')")
            page.wait_for_timeout(300)
        ok(state(page)["size"] == 4, "4×4 로 복귀")

        print("\n[8a] 다시하기 버튼 — 한 번 누르면 바로 새 판")
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]], 240)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(320)
        before = state(page)
        ok(before["moves"] >= 1 and before["score"] > 0,
           f"판을 진행시켰다 (moves {before['moves']} score {before['score']})")
        ok(page.is_visible("#btnRestart"), "다시하기 버튼이 화면에 보인다")
        ok("다시하기" in page.inner_text("#btnRestart"),
           f"버튼 문구가 '다시하기' ({page.inner_text('#btnRestart').strip()})")
        page.click("#btnRestart")
        page.wait_for_timeout(320)
        s = state(page)
        ok(s["score"] == 0 and s["moves"] == 0 and len(s["tiles"]) == 2,
           f"한 번 누르면 바로 새 판 (moves {s['moves']} score {s['score']} tiles {len(s['tiles'])})")
        ok(s["domTiles"] == 2 and s["ghosts"] == 0, "새 판 타일도 정확히 2개")
        ok("한 번 더" not in page.inner_text("#btnRestart"), "확인용 '한 번 더!' 상태가 없다")
        # 새 판에서 다시 한 번 더 → 또 새 판 (버튼이 잠기지 않는다)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(260)
        page.click("#btnRestart")
        page.wait_for_timeout(320)
        s = state(page)
        ok(s["moves"] == 0, f"연달아 눌러도 매번 새 판 (moves {s['moves']})")

        print("\n[8b] 화면 크기가 바뀌어도 타일이 제 칸에")
        set_board(page, [[2, 4, 0, 0], [0, 8, 0, 0], [0, 0, 16, 0], [0, 0, 0, 32]])
        page.set_viewport_size({"width": 430, "height": 932})
        page.wait_for_timeout(320)
        nodes = page.evaluate("() => __animal2048.tileNodes()")
        mis = [n for n in nodes
               if abs(matrix_xy(n["tf"])[0] - n["ex"]) > 0.6 or abs(matrix_xy(n["tf"])[1] - n["ey"]) > 0.6]
        ok(not mis and len(nodes) == 5, f"화면이 커져도 타일이 칸에 맞음 (어긋남 {len(mis)}, 타일 {len(nodes)})")
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(320)
        nodes = page.evaluate("() => __animal2048.tileNodes()")
        mis = [n for n in nodes
               if abs(matrix_xy(n["tf"])[0] - n["ex"]) > 0.6 or abs(matrix_xy(n["tf"])[1] - n["ey"]) > 0.6]
        ok(not mis, f"다시 좁혀도 타일이 칸에 맞음 (어긋남 {len(mis)})")

        print("\n[8c] 미끄러지는 중에 되돌리기")
        set_board(page, [[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.evaluate("() => { const t = performance.now(); window.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowLeft'})); window.__undoAt = performance.now(); __animal2048.undo(); }")
        page.wait_for_timeout(340)
        s = state(page)
        nodes = page.evaluate("() => __animal2048.tileNodes()")
        mis = [n for n in nodes
               if abs(matrix_xy(n["tf"])[0] - n["ex"]) > 0.6 or abs(matrix_xy(n["tf"])[1] - n["ey"]) > 0.6]
        ok(s["score"] == 0 and sorted(t["value"] for t in s["tiles"]) == [2, 2], "연출 중 되돌리면 판이 원래대로")
        ok(s["ghosts"] == 0 and not mis, f"되돌린 뒤 유령·어긋남 없음 (유령 {s['ghosts']}, 어긋남 {len(mis)})")
        ok(not [n for n in nodes if " merging" in n["cls"] or " new" in n["cls"]], "되돌린 타일이 숨은 채 남지 않음")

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
        last = page.evaluate("() => __animal2048.lastSfx()") or {}
        ok(last.get("name") == "merge" and not last.get("error"), f"합체음이 실제로 재생 시작 ({last})")
        ok(last.get("paused") is False, "합체음 재생 중 (일시정지 아님)")
        ok(0.95 <= float(last.get("rate") or 0) <= 1.4, f"합체음 재생 속도 {last.get('rate'):.2f}")
        # 큰 동물이 합쳐질수록 음이 더 높아진다 (신나게)
        set_board(page, [[8, 8, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
        page.evaluate("() => { window.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowLeft'})); }")
        page.wait_for_timeout(320)
        big = page.evaluate("() => __animal2048.lastSfx()") or {}
        ok(big.get("name") == "merge" and float(big.get("rate") or 0) > 1.05,
           f"큰 합체는 더 높은 음으로 ({big.get('rate', 0):.2f}배)")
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

        print("\n[11b] 빠른 연타 중에도 타일이 어긋나지 않음")
        page.evaluate("() => __animal2048.newGame(4)")
        page.wait_for_timeout(200)
        for k in ["ArrowLeft", "ArrowDown", "ArrowRight", "ArrowUp"] * 2:
            page.keyboard.press(k)
            page.wait_for_timeout(45)
        page.wait_for_timeout(340)
        s = state(page)
        nodes = page.evaluate("() => __animal2048.tileNodes()")
        misaligned = [
            n for n in nodes
            if abs(matrix_xy(n["tf"])[0] - n["ex"]) > 0.6 or abs(matrix_xy(n["tf"])[1] - n["ey"]) > 0.6
        ]
        ok(not misaligned, f"연타 뒤 모든 타일이 제 칸에 있음 (어긋남 {len(misaligned)}개)")
        ok(not [n for n in nodes if " merging" in n["cls"]], "연타 뒤 숨은 채 남은 타일 없음")
        ok(s["ghosts"] == 0, f"연타 뒤 유령 타일 없음 ({s['ghosts']})")
        ok(s["domTiles"] == len(s["tiles"]), f"연타 뒤 타일 수 일치 ({s['domTiles']} / {len(s['tiles'])})")
        ok(page.locator("#tiles .tile").count() == len(s["tiles"]), "연타 뒤 화면 타일 수 일치")
        # 연타 직후에도 상태와 화면의 값이 같다
        grid = board_values(page)
        ok({t["value"] for t in s["tiles"]} == {n["value"] for n in nodes}, "타일 값이 상태와 화면에서 같음")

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
