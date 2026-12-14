#!/usr/bin/env python3
"""피클 대전 E2E — 브라우저 두 개(사람 두 명)로 실제 대전을 돌려 본다.

미니앱에서는 앱이 모든 fetch 에 X-User 를 붙여 주지만, 여기서는 그 일을 작은
프록시가 대신한다: 쿠키 e2e_user 값 → X-User 헤더. 페이지와 사운드도 같은 서버가
내어 주므로 실제 서버(app.py) + 실제 페이지(index.html) 그대로 검사한다.

  · 방 만들기/빠른 대전 → 두 사람이 같은 방
  · 둘 다 준비 → 양쪽 화면에서 3 → 2 → 1 → 출발! (같은 시각)
  · 한쪽이 큰 동물을 만들면 다른 쪽에 알림 배너
  · 양쪽 종료 → 결과 카드(승/패)와 다시 대전하기
  · 콘솔 오류 0

사용법: python3 tools/duel_e2e.py
"""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
from http.cookies import SimpleCookie

from werkzeug.serving import make_server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FAILS: list[str] = []


def ok(cond, label, extra=""):
    if cond:
        print(f"  ✓ {label}")
    else:
        FAILS.append(label + (f" → {extra}" if extra else ""))
        print(f"  ✗ {label}" + (f" → {extra}" if extra else ""))


class Harness:
    """index.html + sounds/ 를 내어 주고, /api/* 에 X-User 를 붙여 Flask 로 넘긴다."""

    def __init__(self, flask_app, index_path, sounds_dir):
        self.app = flask_app
        self.index_path = index_path
        self.sounds_dir = sounds_dir

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "/")
        if path in ("/", "/index.html"):
            with open(self.index_path, "rb") as f:
                body = f.read()
            start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"),
                                      ("Content-Length", str(len(body)))])
            return [body]
        if path.startswith("/sounds/"):
            name = os.path.basename(path)
            full = os.path.join(self.sounds_dir, name)
            if os.path.isfile(full):
                with open(full, "rb") as f:
                    body = f.read()
                start_response("200 OK", [("Content-Type", "audio/mpeg"),
                                          ("Content-Length", str(len(body)))])
                return [body]
            start_response("404 Not Found", [("Content-Type", "text/plain")])
            return [b"not found"]
        if path.startswith("/api/"):
            user = "e2e-anon"
            raw = environ.get("HTTP_COOKIE", "")
            if raw:
                jar = SimpleCookie()
                try:
                    jar.load(raw)
                    if "e2e_user" in jar:
                        user = jar["e2e_user"].value
                except Exception:
                    pass
            environ["HTTP_X_USER"] = user
            environ["HTTP_X_USER_ROLE"] = "owner"
        return self.app(environ, start_response)


def start_server(app_mod, index_path, sounds_dir, data_dir):
    os.environ["DATA_DIR"] = data_dir
    harness = Harness(app_mod.app, index_path, sounds_dir)
    server = make_server("127.0.0.1", 0, harness)   # 요청이 짧아 한 줄로 처리해도 충분
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}/"


def load_app(module_path: str, data_dir: str):
    import importlib.util

    os.environ["DATA_DIR"] = data_dir
    spec = importlib.util.spec_from_file_location("animal2048_e2e_app", module_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def record_countdown(page) -> None:
    """#cdNum 이 바뀔 때마다 (시각, 글자) 를 페이지 안에 쌓아 둔다."""
    page.evaluate("""() => {
      window.__cd = [];
      const el = document.getElementById('cdNum');
      let last = null;
      const t0 = performance.now();
      window.__cdTimer = setInterval(() => {
        const t = el ? el.textContent : null;
        const hidden = document.getElementById('countdown').hasAttribute('hidden');
        if (t !== last) { window.__cd.push({ t: Math.round(performance.now() - t0), label: t, hidden }); last = t; }
      }, 40);
    }""")


def countdown_log(page):
    return page.evaluate("() => { clearInterval(window.__cdTimer); return window.__cd; }")


def open_player(browser, base, user, errors):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    ctx.add_cookies([{"name": "e2e_user", "value": user, "url": base}])
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(f"[{time.strftime('%H:%M:%S')}] {user}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"[{time.strftime('%H:%M:%S')}] {user}: pageerror {e}"))
    page.goto(base, wait_until="load")
    page.wait_for_timeout(400)
    return ctx, page


def main() -> int:
    from playwright.sync_api import sync_playwright

    data_dir = tempfile.mkdtemp(prefix="animal2048-e2e-")
    app_mod = load_app(os.path.join(ROOT, "app.py"), data_dir)
    server, base = start_server(app_mod, os.path.join(ROOT, "index.html"),
                                os.path.join(ROOT, "sounds"), data_dir)
    print(f"대전 E2E — {base} (DATA_DIR={data_dir})")
    errors: list[str] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--disable-gpu", "--no-sandbox",
                                           "--disable-dev-shm-usage", "--disable-software-rasterizer"])
            ctx_a, a = open_player(browser, base, "e2e-a", errors)
            ctx_b, b = open_player(browser, base, "e2e-b", errors)

            # ---- 1) 두 사람이 빠른 대전으로 만난다
            a.click("#tabDuel")
            a.wait_for_timeout(300)
            ok(a.is_visible("#duelPane") and a.is_visible("#duelLobby"), "A: 대전 탭 → 로비가 열린다")
            ok(a.is_hidden("#boardWrap"), "A: 로비에서는 판을 숨긴다")
            a.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-lobby.png"))

            a.click("#btnQuick")
            a.wait_for_timeout(700)
            code_a = a.text_content("#roomCode")
            ok(a.is_visible("#duelWait"), "A: 빠른 대전 → 대기 화면")
            ok(bool(code_a and len(code_a.strip()) == 5), "A: 방 코드 5자리", repr(code_a))

            b.click("#tabDuel")
            b.wait_for_timeout(250)
            b.click("#btnQuick")
            a.wait_for_timeout(1200)
            ok(b.text_content("#roomCode").strip() == code_a.strip(), "B: 같은 방에 자동 매칭",
               f"{b.text_content('#roomCode')} vs {code_a}")
            ok(not a.get_attribute("#btnReady", "disabled"), "A: 상대가 오면 준비 버튼이 열린다")
            a.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-wait.png"))

            # ---- 2) 양쪽 준비 → 3·2·1 동시 시작
            record_countdown(a)
            record_countdown(b)
            a.click("#btnReady")
            a.wait_for_timeout(200)
            ok(a.text_content("#waitNote").find("상대") >= 0, "A: 준비 후 상대를 기다린다")
            b.click("#btnReady")

            b.wait_for_timeout(1000)
            ok(a.is_visible("#countdown") or a.get_attribute("#countdown", "hidden") is None,
               "A: 카운트다운이 뜬다")
            ok(a.text_content("#cdNum").strip() in ("3", "2", "1"), "A: 큰 숫자 카운트다운",
               a.text_content("#cdNum"))
            a.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-countdown.png"))
            a.wait_for_timeout(3800)
            log_a = countdown_log(a)
            log_b = countdown_log(b)
            labels_a = [x["label"] for x in log_a]
            labels_b = [x["label"] for x in log_b]
            ok("3" in labels_a and "2" in labels_a and "1" in labels_a, "A: 3 → 2 → 1", labels_a)
            ok("3" in labels_b and "2" in labels_b and "1" in labels_b, "B: 3 → 2 → 1", labels_b)
            ok("출발!" in labels_a and "출발!" in labels_b, "A·B: 출발!", f"{labels_a} / {labels_b}")
            if "출발!" in labels_a and "출발!" in labels_b:
                gap = abs(log_a[labels_a.index("출발!")]["t"] - log_b[labels_b.index("출발!")]["t"])
                # 두 페이지의 t 기준점이 달라 대략치; 0.6초 안쪽이면 동시 출발로 본다
                ok(gap < 600, "두 화면의 출발! 시각이 거의 같다", f"{gap}ms")

            ok(a.evaluate("() => __duel.state().phase") == "playing", "A: 대전 진행 중")
            ok(b.evaluate("() => __duel.state().phase") == "playing", "B: 대전 진행 중")
            ok(a.evaluate("() => __animal2048.locked()") is False, "A: 판이 열렸다")
            ok(a.is_visible("#versus"), "A: 상단에 나 vs 상대 현황")

            # ---- 3) A 가 큰 동물을 만들면 B 에게 알림
            a.evaluate("() => __animal2048.setBoard([[1024,1024,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]])")
            a.wait_for_timeout(150)
            a.evaluate("() => __animal2048.move('left')")
            a.wait_for_timeout(900)
            ok(a.text_content("#myAnimal") == "유니콘", "A: 내 최고 동물이 유니콘으로", a.text_content("#myAnimal"))
            try:
                b.wait_for_selector("#toast.show", timeout=6000)
                shown = True
            except Exception:
                shown = False
            toast = b.text_content("#toast") or ""
            ok(shown and "상대" in toast and "유니콘" in toast,
               "B: '상대가 유니콘을 만들었어요!' 배너가 바로 뜬다", toast)
            b.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-alert.png"))
            a.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-play.png"))
            ok(b.text_content("#oppAnimal") == "유니콘", "B: 상단에 상대 동물이 보인다", b.text_content("#oppAnimal"))
            ok(b.evaluate("() => __animal2048.counters().alert") >= 1, "B: 알림음이 울렸다",
               str(b.evaluate("() => __animal2048.counters()")))

            # ---- 4) A 그만하기 (기록 확정) → B 는 계속
            a.click("#btnForfeit")
            a.wait_for_timeout(120)
            ok("한 번 더" in a.text_content("#btnForfeit"), "A: 그만하기는 두 번 눌러야 한다")
            a.click("#btnForfeit")
            a.wait_for_timeout(900)
            ok(a.is_visible("#duelStatus") and "확정" in a.text_content("#duelStatus"),
               "A: '내 기록 확정 · 상대 진행 중'", a.text_content("#duelStatus"))
            ok(b.evaluate("() => __duel.state().phase") == "playing", "B: 나는 계속 플레이")
            ok(a.is_visible("#btnLeaveRoom") and a.is_hidden("#btnForfeit"),
               "A: 기록 확정 뒤에는 그만하기 대신 나가기")

            # ---- 5) B 도 그만하기 → 결과 카드
            b.evaluate("() => __animal2048.setBoard([[64,64,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,0]])")
            b.wait_for_timeout(120)
            b.evaluate("() => __animal2048.move('left')")
            b.wait_for_timeout(900)
            b.click("#btnForfeit")
            b.wait_for_timeout(120)
            b.click("#btnForfeit")
            b.wait_for_timeout(1500)
            ok(a.is_visible("#duelOver"), "A: 결과 카드")
            ok("이겼" in a.text_content("#resTitle"), "A: 이겼어요", a.text_content("#resTitle"))
            ok(b.is_visible("#duelOver"), "B: 결과 카드")
            ok("아쉬" in b.text_content("#resTitle"), "B: 아쉬워요", b.text_content("#resTitle"))
            ok(a.text_content("#resOppBest") == "코알라", "A: 상대 최고는 코알라(128)", a.text_content("#resOppBest"))
            ok("높은 동물" in a.text_content("#resRule"), "A: 판정 기준 안내", a.text_content("#resRule"))
            a.screenshot(path=os.path.join(ROOT, "docs", "screenshot-duel-result.png"))

            # ---- 6) 다시 대전하기 → 다시 준비 → 두 번째 카운트다운
            a.click("#btnRematch")
            a.wait_for_timeout(1000)
            ok(a.evaluate("() => __duel.state().phase") == "waiting", "A: 다시 대전 → 대기")
            ok(a.evaluate("() => __duel.state().me.ready") is True, "A: 신청한 쪽은 준비 완료")
            ok(b.evaluate("() => __duel.state().me.ready") is False, "B: 상대는 다시 준비")
            b.click("#btnReady")
            a.wait_for_timeout(1500)
            ok(a.evaluate("() => __duel.state().phase") in ("countdown", "playing"),
               "A: 두 번째 대전이 시작된다")
            a.wait_for_timeout(3500)

            # ---- 7) 나가기
            a.evaluate("() => __animal2048.move('left')")
            a.wait_for_timeout(300)
            b.click("#tabSolo")
            b.wait_for_timeout(200)
            ok(b.is_visible("#boardWrap") and b.is_hidden("#duelPane"), "B: 혼자 하기로 돌아온다")
            ok(b.evaluate("() => __animal2048.mode()") == "solo", "B: 모드가 혼자 하기")

            ok(not errors, "콘솔 오류 0", "; ".join(errors[:4]))
            browser.close()
    finally:
        server.shutdown()

    print(f"\n{'✅' if not FAILS else '❌'} 통과 {0 if FAILS else '전체'} · 실패 {len(FAILS)}건")
    for f in FAILS:
        print("   -", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
