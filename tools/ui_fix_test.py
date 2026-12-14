#!/usr/bin/env python3
"""아이폰에서 직접 플레이해 보고 알려 준 세 가지 문제의 회귀 테스트.

① 사방향키(특히 아래 ↓)가 한 화면에 다 보이는지 — 390×844, 375×667
   · 판은 남는 세로 공간에 맞춰 줄고, 앱 탭 바 자리(하단 여유) 위에 방향키·버튼이 온다
   · 스크롤 없이 한 화면 (문서 높이 == 보이는 높이)
   · 방향키 4개가 실제로 화면 안에 있고 가려지지 않는다(그 자리에 다른 요소 없음)
② 다시하기 버튼이 플레이 화면에 하나뿐이고, 한 번만 누르면 바로 새 판이 되는지
   · 2단계 확인('한 번 더!') 없이 즉시, 결과·게임오버 안내창도 같은 '다시하기' 하나
   · 판은 화면 폭을 거의 다 쓰고(좌우 4px), 맨 밑 3개 버튼 줄은 슬림(≤30px)
③ '코드로 참가' 입력란에 커서를 두고 타이핑하는 동안 폴링이 돌아도
   포커스·입력한 글자·입력줄이 그대로 남고(아이폰 가상 키보드가 닫히지 않음),
   그 코드로 실제 참가까지 되는지

실행: python3 tools/ui_fix_test.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from duel_e2e import Harness, load_app, start_server  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS: list[str] = []


def ok(cond, label, extra=""):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond or not extra else f" → {extra}"))
    if not cond:
        FAILS.append(label + (f" → {extra}" if extra else ""))


def base_args():
    return ["--disable-gpu", "--no-sandbox", "--disable-dev-shm-usage",
            "--autoplay-policy=no-user-gesture-required"]


MEASURE_JS = """() => {
  const rect = el => { const b = el.getBoundingClientRect();
    return {top: b.top, bottom: b.bottom, left: b.left, right: b.right, w: b.width, h: b.height}; };
  const q = s => document.querySelector(s);
  const btns = {};
  document.querySelectorAll('.pad button[data-dir]').forEach(b => { btns[b.dataset.dir] = rect(b); });
  // 그 자리에 실제로 그 버튼이 잡히는지 (다른 요소에 가려지지 않는지)
  const hit = {};
  Object.keys(btns).forEach(d => {
    const r = btns[d];
    const el = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    hit[d] = !!(el && el.closest && el.closest('.pad button[data-dir="' + d + '"]'));
  });
  const reset = Array.from(document.querySelectorAll('button')).filter(b => {
    if (b.closest('#overlay')) return false;
    const st = getComputedStyle(b);
    if (st.display === 'none' || st.visibility === 'hidden') return false;
    const r = b.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    const t = (b.textContent || '').replace(/\\s+/g, '');
    return /^(🔄)?(처음부터|한번더!|새게임|다시하기|다시대전하기)$/.test(t);
  }).map(b => (b.textContent || '').trim());
  return {
    vh: window.innerHeight,
    vw: window.innerWidth,
    docH: document.documentElement.scrollHeight,
    scrollable: document.documentElement.scrollHeight > window.innerHeight + 1,
    padHidden: q('.pad').hasAttribute('hidden'),
    pad: rect(q('.pad')),
    arrows: btns,
    hittable: hit,
    slot: rect(q('.board-slot')),
    board: rect(q('.board')),
    actions: rect(q('.actions')),
    resetButtons: reset,
    resetId: Array.from(document.querySelectorAll('button'))
      .filter(b => /처음부터|다시하기/.test(b.textContent || '')).map(b => b.id)
  };
}"""


def check_phone(page, label, w, h, bottom_reserve, min_board=0):
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_timeout(500)
    m = page.evaluate(MEASURE_JS)
    ok(not m["padHidden"], f"{label}: 사방향키가 보인다 (pad hidden 아님)")
    ok(all(d in m["arrows"] for d in ("up", "left", "right", "down")),
       f"{label}: ↑←↓→ 네 버튼이 모두 있다", str(sorted(m["arrows"])))
    inside = {d: (r["top"] >= 0 and r["bottom"] <= m["vh"]) for d, r in m["arrows"].items()}
    ok(all(inside.values()), f"{label}: 네 방향키가 화면 안에 있다", str(inside))
    ok(m["arrows"]["down"]["bottom"] <= m["vh"] - bottom_reserve + 0.5,
       f"{label}: 아래 방향키가 앱 탭 바 자리({bottom_reserve}px) 위에 있다",
       f"↓ bottom {m['arrows']['down']['bottom']:.1f} / vh {m['vh']}")
    ok(all(m["hittable"].values()), f"{label}: 방향키를 실제로 누를 수 있다(가려지지 않음)",
       str(m["hittable"]))
    ok(not m["scrollable"], f"{label}: 스크롤 없이 한 화면", f"doc {m['docH']} / vh {m['vh']}")
    ok(abs(m["board"]["w"] - m["board"]["h"]) <= 1, f"{label}: 판이 정사각형",
       f"{m['board']['w']}×{m['board']['h']}")
    ok(m["board"]["top"] > 0 and m["actions"]["bottom"] <= m["vh"] - bottom_reserve + 0.5,
       f"{label}: 판·방향키·아래 버튼이 모두 한 화면에", f"actions {m['actions']['bottom']:.1f}")
    # 판은 화면 폭을 거의 다 쓰고(좌우 4px), 화면이 낮으면 세로 공간도 남김없이 쓴다
    ok(m["board"]["w"] >= min_board, f"{label}: 판이 큼직하다 (≥{min_board}px)",
       f"board {m['board']['w']:.0f}px")
    room = min(w - 10, m["slot"]["h"] - 1)   # 폭·높이 중 좁은 쪽을 꽉 채운다
    ok(m["board"]["w"] >= room, f"{label}: 판이 주어진 공간을 꽉 쓴다 (폭 {w}·판자리 {m['slot']['h']:.0f})",
       f"board {m['board']['w']:.0f} / room {room:.0f}")
    # 맨 밑 3개 버튼은 슬림하게 (한 줄 높이 30px 이하)
    ok(m["actions"]["h"] <= 30.5, f"{label}: 맨 밑 버튼 줄이 슬림하다 (≤30px)",
       f"actions h {m['actions']['h']:.1f}")
    ok(len(m["resetButtons"]) == 1, f"{label}: 플레이 화면의 '다시하기' 버튼은 하나",
       str(m["resetButtons"]))
    ok(m["resetId"] == ["btnRestart"], f"{label}: 그 버튼은 #btnRestart 하나", str(m["resetId"]))
    return m


def main() -> int:
    data_dir = tempfile.mkdtemp(prefix="animal2048-ui-")
    app_mod = load_app(os.path.join(ROOT, "app.py"), data_dir)
    server, base = start_server(app_mod, os.path.join(ROOT, "index.html"),
                                os.path.join(ROOT, "sounds"), data_dir)
    print(f"UI 회귀 테스트 — {base}")
    errors: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=base_args())

            # ---------- ① 사방향키가 한 화면에 ----------
            print("\n[1] 작은 폰 화면에서 사방향키(특히 ↓)가 다 보이는가")
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      is_mobile=True, has_touch=True, locale="ko-KR")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.goto(base, wait_until="load")
            page.wait_for_timeout(700)
            check_phone(page, "390×844", 390, 844, 52, min_board=378)
            page.screenshot(path=os.path.join(ROOT, "docs", "screenshot-phone-390.png"))
            check_phone(page, "375×667", 375, 667, 44, min_board=326)
            page.screenshot(path=os.path.join(ROOT, "docs", "screenshot-phone-375.png"))
            # 판 크기를 바꿔도(5×5) 한 화면 유지
            page.evaluate("() => __animal2048.setBoard([[2,2,0,0,0],[0,0,0,0,0],[0,0,0,0,0],[0,0,0,0,0],[0,0,0,0,0]])")
            page.wait_for_timeout(400)
            m5 = page.evaluate(MEASURE_JS)
            ok(not m5["scrollable"] and m5["arrows"]["down"]["bottom"] <= 667 - 44 + 0.5,
               "375×667 5×5: ↓ 까지 한 화면", f"↓ {m5['arrows']['down']['bottom']:.1f}")
            page.evaluate("() => localStorage.clear()")
            ctx.close()

            # ---------- ② 다시하기 하나 · 한 번에 새 판 ----------
            print("\n[2] '다시하기' 하나 — 한 번 누르면 바로 새 판 (결과 안내창 포함)")
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      is_mobile=True, has_touch=True, locale="ko-KR")
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
            page.goto(base, wait_until="load")
            page.wait_for_timeout(600)
            m = page.evaluate(MEASURE_JS)
            ok(len(m["resetButtons"]) == 1 and m["resetButtons"][0].replace(" ", "") == "🔄다시하기",
               "처음 화면: '🔄 다시하기' 버튼 하나", str(m["resetButtons"]))
            # 판을 진행시킨 뒤, 버튼 한 번만 눌러 새 판이 되는지
            page.evaluate("() => __animal2048.setBoard([[2,2,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]], 120)")
            page.evaluate("() => __animal2048.move('left')")
            page.wait_for_timeout(500)
            before = page.evaluate("() => __animal2048.state()")
            ok(before["moves"] >= 1 and before["score"] > 0, "판을 진행시켰다",
               f"moves {before['moves']} score {before['score']}")
            page.click("#btnRestart")
            page.wait_for_timeout(320)
            st = page.evaluate("() => __animal2048.state()")
            ok(st["moves"] == 0 and st["score"] == 0 and len(st["tiles"]) == 2,
               "다시하기 한 번 → 바로 새 판", f"moves {st['moves']} score {st['score']} tiles {len(st['tiles'])}")
            label = page.text_content("#btnRestart") or ""
            ok("다시하기" in label and "한 번 더" not in label and "처음부터" not in label,
               "버튼 문구는 '다시하기' 하나(확인 단계 없음)", label.strip())
            # 유니콘(2048) 달성 안내창에도 리셋 버튼은 '🔄 다시하기' 하나 (+ 계속하기)
            page.evaluate("""() => __animal2048.setBoard([[1024,1024,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]])""")
            page.evaluate("() => __animal2048.move('left')")
            page.wait_for_timeout(700)
            sheet = page.evaluate("""() => {
              const o = document.getElementById('overlay');
              const labels = Array.from(o.querySelectorAll('button')).map(b => b.textContent.trim());
              return {shown: !o.hasAttribute('hidden'), labels, sheet: (__animal2048.state().sheet || null)};
            }""")
            if sheet["shown"]:
                resets = [x for x in sheet["labels"] if "다시하기" in x]
                ok(len(resets) == 1 and "다시하기" in resets[0],
                   "유니콘 달성 안내창의 리셋 버튼도 '🔄 다시하기' 하나", str(sheet["labels"]))
                page.click("#overlay button:has-text('다시하기')")
                page.wait_for_timeout(400)
                st = page.evaluate("() => __animal2048.state()")
                ok(st["moves"] == 0 and st["score"] == 0 and len(st["tiles"]) == 2,
                   "안내창의 '다시하기'도 한 번에 새 판",
                   f"moves {st['moves']} tiles {len(st['tiles'])}")
            else:
                ok(False, "유니콘 달성 안내창이 떴다", str(sheet))
            ctx.close()

            # ---------- ③ 코드 입력 중 폴링 ----------
            print("\n[3] '코드로 참가' 입력 중 폴링이 돌아도 키보드(포커스)가 유지되는가")
            ctx_b = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                        is_mobile=True, has_touch=True, locale="ko-KR")
            ctx_b.add_cookies([{"name": "e2e_user", "value": "ui-b", "url": base}])
            b = ctx_b.new_page()
            b.on("pageerror", lambda e: errors.append(f"B pageerror: {e}"))
            b.goto(base, wait_until="load")
            b.wait_for_timeout(500)
            b.click("#tabDuel")
            b.wait_for_timeout(300)
            b.click("#btnMake")
            b.wait_for_timeout(800)
            code = (b.text_content("#roomCode") or "").strip()
            ok(len(code) == 5, "B: 방을 만들고 코드 5자리를 받는다", repr(code))

            ctx_a = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                        is_mobile=True, has_touch=True, locale="ko-KR")
            ctx_a.add_cookies([{"name": "e2e_user", "value": "ui-a", "url": base}])
            a = ctx_a.new_page()
            a.on("pageerror", lambda e: errors.append(f"A pageerror: {e}"))
            a.goto(base, wait_until="load")
            a.wait_for_timeout(500)
            a.click("#tabDuel")
            a.wait_for_timeout(400)
            a.click("#btnJoinToggle")
            a.wait_for_timeout(250)
            ok(a.is_visible("#joinRow"), "A: '코드로 참가'를 누르면 입력줄이 열린다")
            ok(a.evaluate("() => document.activeElement && document.activeElement.id") == "joinCode",
               "A: 입력란에 바로 커서가 간다")

            # 게임 단축키(a/d/w/s, n, z)가 코드 글자를 먹지 않는지
            a.type("#joinCode", "adsw", delay=50)
            a.wait_for_timeout(150)
            val = a.evaluate("() => document.getElementById('joinCode').value")
            moves = a.evaluate("() => __animal2048.state().moves")
            ok(val == "adsw", "코드란에서는 a·d·w·s 도 그대로 쳐진다(게임 키에 안 먹힘)", val)
            ok(moves == 0, "코드 입력 중에는 판이 움직이지 않는다", f"moves {moves}")
            a.fill("#joinCode", "")

            # 폴링이 여러 번 도는 동안(자동 폴링 0.8초 간격) 포커스·글자·입력줄 유지
            a.evaluate("""() => {
              window.__joinRef = document.getElementById('joinCode');
              window.__joinRef.dataset.keep = '1';
              window.__pollSeen = [];
              const t0 = performance.now();
              window.__pollWatch = setInterval(() => {
                window.__pollSeen.push({
                  t: Math.round(performance.now() - t0),
                  focus: document.activeElement && document.activeElement.id,
                  same: window.__joinRef === document.getElementById('joinCode'),
                  rowHidden: document.getElementById('joinRow').hasAttribute('hidden'),
                  value: document.getElementById('joinCode').value
                });
              }, 60);
            }""")
            a.type("#joinCode", code[:2], delay=60)
            # 손으로 폴링을 여러 번 돌린다 (실제 폴링 간격보다 촘촘히)
            for _ in range(4):
                a.evaluate("() => __duel.poll()")
                a.wait_for_timeout(420)
            a.type("#joinCode", code[2:], delay=60)
            for _ in range(3):
                a.evaluate("() => __duel.poll()")
                a.wait_for_timeout(420)
            watch = a.evaluate("() => { clearInterval(window.__pollWatch); return window.__pollSeen; }")
            focus_lost = [x for x in watch if x["focus"] != "joinCode"]
            replaced = [x for x in watch if not x["same"]]
            hidden = [x for x in watch if x["rowHidden"]]
            ok(not focus_lost, f"폴링 {len(watch)}번 관찰: 포커스가 한 번도 풀리지 않는다",
               str(focus_lost[:3]))
            ok(not replaced, "폴링 중에도 입력란 DOM 이 그대로다(새로 만들지 않음)", str(len(replaced)))
            ok(not hidden, "폴링 중에도 입력줄이 숨겨지지 않는다", str(len(hidden)))
            typed = a.evaluate("() => document.getElementById('joinCode').value")
            ok(typed.strip().upper() == code, "입력한 코드가 그대로 남아 있다", typed)
            ok(a.evaluate("() => document.getElementById('joinCode').dataset.keep") == "1",
               "입력란 요소가 같은 객체로 유지된다")

            a.click("#btnJoin")
            a.wait_for_timeout(1200)
            ok(a.is_visible("#duelWait"), "A: 참가를 누르면 대기 화면으로 들어간다")
            got = (a.text_content("#roomCode") or "").strip()
            ok(got == code, "A: 입력한 코드의 방에 들어갔다", f"{got} vs {code}")
            ok(a.evaluate("() => __duel.state().phase") == "waiting", "A: 상태가 대기")
            a.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-join-code.png"))
            ctx_b.close()
            ctx_a.close()

            # ---------- 대전 로비·플레이 화면도 한 화면 ----------
            print("\n[4] 대전 화면에서도 ↓·버튼이 보이는가")
            ctx2 = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, locale="ko-KR")
            p2 = ctx2.new_page()
            p2.goto(base, wait_until="load")
            p2.wait_for_timeout(500)
            p2.click("#tabDuel")
            p2.wait_for_timeout(400)
            m = p2.evaluate("""() => {
              const r = el => { const b = el.getBoundingClientRect(); return {top: b.top, bottom: b.bottom}; };
              return {pane: r(document.getElementById('duelPane')), vh: innerHeight,
                      scroll: document.documentElement.scrollHeight > innerHeight + 1};
            }""")
            ok(not m["scroll"] and m["pane"]["bottom"] <= m["vh"] - 44,
               "대전 로비도 한 화면 안", f"{m['pane']['bottom']:.0f} / {m['vh']}")
            p2.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-lobby.png"))
            ctx2.close()

            ok(not errors, "콘솔 오류 없음", "; ".join(errors[:4]))
            browser.close()
    finally:
        server.shutdown()

    print(f"\n{'✅ 전부 통과' if not FAILS else '❌ 실패 ' + str(len(FAILS)) + '건'}")
    for f in FAILS:
        print("   -", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
