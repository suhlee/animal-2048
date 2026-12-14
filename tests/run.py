#!/usr/bin/env python3
"""동물 진화 2048 테스트 러너.

1) 게임 규칙(src/animal-core.js)을 JS 엔진(quickjs)으로 실제 실행해 단위 테스트
2) 빌드된 index.html 구조 검사 (외부 요청 0, alert/confirm/prompt 없음, iPhone 안전영역, 폰트, 12마리 동물)
3) sounds/*.mp3 검사 (존재, 길이, 클리핑, BGM 16~24초)
4) 미니앱 폴더가 빌드 결과와 같은지

사용법:  python3 tests/run.py            # 전체
        python3 tests/run.py --core     # 규칙 테스트만
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WS = os.path.dirname(os.path.dirname(ROOT))
MINI = os.path.join(WS, "mini-apps", "animal-2048")
PASS = 0
FAIL: list[str] = []


def check(name, fn):
    global PASS
    try:
        fn()
    except AssertionError as e:
        FAIL.append(f"{name} → {e}")
        print(f"  ✗ {name} → {e}")
    except Exception as e:  # noqa: BLE001
        FAIL.append(f"{name} → {type(e).__name__}: {e}")
        print(f"  ✗ {name} → {type(e).__name__}: {e}")
    else:
        PASS += 1
        print(f"  ✓ {name}")


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


# --------------------------------------------------------------- 1) core
def run_core():
    print("\n[1/5] 게임 규칙 단위 테스트 (src/animal-core.js)")
    try:
        import quickjs
    except ImportError:
        FAIL.append("quickjs 미설치 → `pip install quickjs` 필요")
        print("  ✗ quickjs 없음: pip install quickjs")
        return

    ctx = quickjs.Context()
    ctx.eval(read(os.path.join(ROOT, "src", "animal-core.js")))
    ctx.eval(read(os.path.join(ROOT, "tests", "core.test.js")))
    res = json.loads(ctx.eval("JSON.stringify(globalThis.__TEST_RESULT__)"))
    global PASS
    PASS += res["passed"]
    shown = 0
    for case in res["cases"]:
        if case.startswith("FAIL"):
            print("  ✗ " + case.split(" ", 1)[1])
            FAIL.append(case.split(" ", 1)[1])
        elif shown < 6:
            print("  ✓ " + case.split(" ", 1)[1])
            shown += 1
    print(f"  … 통과 {res['passed']}건 / 전체 {len(res['cases'])}건")


# --------------------------------------------------------------- 2) html
def run_html():
    print("\n[2/5] index.html 구조 검사")
    path = os.path.join(ROOT, "index.html")
    html = read(path)

    check("<!doctype html> 로 시작", lambda: _assert(html.lstrip().lower().startswith("<!doctype html>"), "doctype"))
    check("lang=ko · 한글 페이지", lambda: _assert('<html lang="ko"' in html, "lang"))
    check("<html data-wide> (넓은 화면 대응)", lambda: _assert(re.search(r"<html[^>]*data-wide", html), "data-wide"))
    check("viewport-fit=cover", lambda: _assert("viewport-fit=cover" in html, "viewport"))
    check("env(safe-area-inset-bottom)", lambda: _assert("env(safe-area-inset-bottom)" in html, "safe-area"))
    check("Jua·Pretendard 폰트 이름", lambda: _assert("Jua" in html and "Pretendard" in html, "fonts"))
    check("제목: 동물 진화 2048", lambda: _assert("<title>동물 진화 2048</title>" in html, "title"))

    for bad in ("alert(", "confirm(", "prompt("):
        check(f"{bad.rstrip('(')}() 사용 없음", lambda b=bad: _assert(b not in html, b))

    # 외부 리소스( http(s):// ) 참조 금지
    urls = re.findall(r"""https?://[^\s"'<>)]+""", html)
    check("외부 URL 참조 없음", lambda: _assert(not urls, f"발견: {urls[:3]}"))

    # src/href 는 상대 경로만
    refs = re.findall(r"""(?:src|href)\s*=\s*["']([^"']+)["']""", html)
    bad_refs = [r for r in refs if not r.startswith(("sounds/", "#", "data:", "pickle:", "prompt:"))]
    check("모든 src/href 가 상대 경로·data", lambda: _assert(not bad_refs, f"발견: {bad_refs[:3]}"))

    # 동물 12마리
    names = ["병아리", "토끼", "아기 고양이", "강아지", "여우", "팬더", "코알라", "사자", "코끼리", "고래", "유니콘", "황금 용"]
    missing = [n for n in names if n not in html]
    check("동물 12마리 이름 모두 있음", lambda: _assert(not missing, f"누락: {missing}"))

    # 동물 그림은 JS 안에 인라인 SVG 문자열로 들어 있다 (외부 이미지 없음)
    animal_defs = html.count("c1: '#")
    check("동물 그림 정의 12개", lambda: _assert(animal_defs == 12, f"{animal_defs}개"))
    check("동물 SVG 템플릿 내장", lambda: _assert('class="animal" viewBox="0 0 100 100"' in html, "SVG 템플릿 없음"))
    check("<img src> 없음 (그림은 전부 SVG)", lambda: _assert("<img" not in html, "img 태그 발견"))

    # 오디오
    check("sounds/bgm.mp3 참조", lambda: _assert("sounds/bgm.mp3" in html, "bgm"))
    check("효과음 6종 참조(대전 알림·카운트다운 포함)",
          lambda: _assert("'slide', 'merge', 'evolve', 'win', 'alert', 'tick'" in html, "효과음 목록"))
    check("Audio() 로 재생 (아이폰 대응)", lambda: _assert("new Audio(" in html, "Audio"))
    check("localStorage 사용", lambda: _assert("localStorage" in html, "localStorage"))

    check("파일 크기 250KB 이하", lambda: _assert(os.path.getsize(path) < 250 * 1024, f"{os.path.getsize(path) / 1024:.0f}KB"))

    # 혼자 하기 / 피클 대전 UI
    ids = ["tabSolo", "tabDuel", "btnRestart", "duelPane", "duelLobby", "duelWait", "roomCode",
           "btnQuick", "btnMake", "btnJoinToggle", "btnJoin", "btnReady",
           "versus", "myAnimal", "oppAnimal", "myDuelScore", "oppDuelScore",
           "countdown", "cdNum", "duelStatus", "btnForfeit", "duelOver", "resTitle", "btnRematch"]
    missing_ids = [i for i in ids if ('id="%s"' % i) not in html]
    check("대전·다시하기 UI 요소 모두 있음", lambda: _assert(not missing_ids, f"누락: {missing_ids}"))
    check("모드 탭 두 개(혼자 하기 / 피클 대전)",
          lambda: _assert("혼자 하기" in html and "피클 대전" in html, "탭 글자"))
    check("다시하기 버튼은 한 번에 새 판 (2단계 확인 없음)",
          lambda: _assert("한 번 더!" not in html and "restartArmed" not in html, "2단계 확인이 남음"))
    check("대전 API 호출(api/duel)", lambda: _assert("'api/' + path" in html and "duel/progress" in html, "API"))
    check("카운트다운 3·2·1·출발 문구", lambda: _assert("동시에 시작!" in html and "출발!" in html, "문구"))

    # ── 아이폰에서 알려 준 세 가지 문제의 회귀 방지 (구조 검사) ──
    def one_reset_button():
        assert html.count('id="btnRestart"') == 1, "btnRestart 가 하나가 아님"
        assert "btnNew" not in html, "예전 '새 게임' 버튼(btnNew)이 남아 있음"
        assert "'새 게임'" not in html, "안내창에 '새 게임' 버튼이 남아 있음"
        assert "처음부터" not in html, "'처음부터' 문구가 남아 있음"
        # 리셋 버튼은 아래 버튼 줄(.actions) 안에 하나만, 모드 바에는 없음
        modebar = html.split('class="modebar"', 1)[1].split("</div>", 1)[0]
        assert "btnRestart" not in modebar, "모드 바에 리셋 버튼이 또 있음"
        actions = html.split('class="actions"', 1)[1].split("</div>", 1)[0]
        assert actions.count("btnRestart") == 1, "아래 버튼 줄에 리셋 버튼이 하나가 아님"
        # 버튼 문구와 안내창 버튼은 모두 '다시하기'
        assert "🔄</span> 다시하기" in actions.split("btnRestart", 1)[1].split("</button>", 1)[0], \
            "리셋 버튼 문구가 '다시하기'가 아님"
        assert html.count("'🔄 다시하기'") == 3, "안내창(달성·게임오버·판 크기)의 리셋 버튼이 '다시하기'로 통일되지 않음"
        assert html.count("다시하기! 새 판 시작") == 1, "다시 시작 토스트가 여러 군데"
    check("리셋('다시하기') 버튼은 플레이 화면에 하나", one_reset_button)

    def arrow_pad_layout():
        assert 'class="board-slot"' in html, "판 자리(board-slot)가 없음"
        assert "--bottom-chrome" in html, "하단 여유(--bottom-chrome) 변수가 없음"
        assert "100dvh" in html, "화면 높이(100dvh) 기준 배치가 없음"
        assert "function fitBoard" in html, "판 크기를 화면에 맞추는 코드가 없음"
        # 아래 방향키도 마크업에 있어야 한다
        assert 'data-dir="down"' in html and 'aria-label="아래로"' in html, "아래 방향키 없음"
    check("사방향키가 한 화면에 들어오는 배치", arrow_pad_layout)

    def slim_controls():
        # 하단 3개 버튼은 작게, 그만큼 판이 커진다
        assert ".actions .act" in html, "하단 버튼 슬리밍 규칙이 없음"
        seg = html.split(".actions .act", 1)[1].split("}", 1)[0]
        assert "font-size: 12px" in seg and "padding: 5px 8px" in seg, "하단 버튼 크기 규칙"
        assert "padding-left: 4px; padding-right: 4px" in html, "폰 화면 좌우 여백 4px 규칙이 없음"
        assert "width: 100px" in html, "낮은 화면의 방향키 크기 규칙이 없음"
    check("하단 3개 버튼은 슬림, 판은 화면 폭을 거의 다 씀", slim_controls)

    def join_code_input_kept():
        # 로비를 다시 그릴 때 '코드로 참가' 입력줄을 닫지 않는다
        lobby = html.split("function showLobby()", 1)[1].split("function ", 1)[0]
        assert "el.joinRow.hidden = !S.joinOpen" in lobby, "showLobby 가 입력줄 상태를 무시함"
        assert "el.joinRow.hidden = true" not in lobby, "showLobby 가 입력줄을 닫음"
        assert "function keepLobby" in html, "폴링 때 화면을 그대로 두는 keepLobby 가 없음"
        assert "function typingCode" in html, "입력 중 판별(typingCode)이 없음"
        # 게임 단축키가 입력란 글자를 먹지 않는다
        assert "t.tagName === 'INPUT'" in html, "키보드 단축키가 입력란을 가로챌 수 있음"
        # 아이폰 키보드용 입력 속성
        assert 'inputmode="text"' in html and 'enterkeyhint="go"' in html, "입력란 속성 누락"
    check("코드 입력 중 폴링이 입력란을 건드리지 않음", join_code_input_kept)

    # 빌드 결과가 src 와 일치하는지
    def built_from_src():
        out = subprocess.run(
            [sys.executable, os.path.join(ROOT, "tools", "build.py"), "--no-mini"],
            capture_output=True, text=True,
        )
        assert out.returncode == 0, out.stderr[-200:]
        assert read(path) == html, "index.html 이 src/ 와 다릅니다 (tools/build.py 재실행 필요)"
    check("index.html == src 빌드 결과", built_from_src)


def _assert(cond, msg):
    assert cond, msg


# --------------------------------------------------------------- 3) sounds
def run_sounds():
    print("\n[3/5] sounds/*.mp3 검사")
    sdir = os.path.join(ROOT, "sounds")
    want = {"bgm.mp3": (16, 24), "slide.mp3": (0.05, 0.6), "merge.mp3": (0.08, 0.6),
            "evolve.mp3": (0.4, 2.0), "win.mp3": (1.0, 4.0),
            "tick.mp3": (0.05, 0.5), "alert.mp3": (0.4, 1.2)}

    def duration(name):
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", os.path.join(sdir, name)],
            capture_output=True, text=True, check=True,
        )
        return float(out.stdout.strip())

    def peak_db(name):
        out = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", os.path.join(sdir, name), "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True, text=True,
        )
        m = re.search(r"max_volume:\s*(-?[\d.]+) dB", out.stderr)
        assert m, "볼륨 측정 실패"
        return float(m.group(1))

    for name, (lo, hi) in want.items():
        check(f"{name} 존재", lambda n=name: _assert(os.path.isfile(os.path.join(sdir, n)), "없음"))
        check(f"{name} 길이 {lo}~{hi}초", lambda n=name, a=lo, b=hi: _assert(a <= duration(n) <= b, f"{duration(n):.2f}초"))
        check(f"{name} 클리핑 없음", lambda n=name: _assert(peak_db(n) < -0.1, f"{peak_db(n)} dBFS"))

    total = sum(os.path.getsize(os.path.join(sdir, n)) for n in want)
    check("사운드 전체 1MB 이하", lambda: _assert(total < 1024 * 1024, f"{total / 1024:.0f}KB"))


# --------------------------------------------------------------- 4) duel
DUEL_PASS = 0


def run_duel():
    print("\n[4/5] 피클 대전 API 테스트 (app.py)")
    import importlib.util

    path = os.path.join(ROOT, "tests", "duel_api.py")
    spec = importlib.util.spec_from_file_location("animal2048_duel_tests", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    before = len(FAIL)
    mod.run(check)
    _ = before


# --------------------------------------------------------------- 5) mini-app
def run_mini():
    print("\n[5/5] 미니앱 폴더 검사")
    idx = os.path.join(MINI, "index.html")
    check("mini-apps/animal-2048/index.html 존재", lambda: _assert(os.path.isfile(idx), "없음"))

    def same():
        assert read(idx) == read(os.path.join(ROOT, "index.html")), "미니앱 파일이 저장소 빌드와 다릅니다"
    check("미니앱 index.html == 저장소 빌드", same)
    check("미니앱에 사운드 폴더", lambda: _assert(os.path.isdir(os.path.join(MINI, "sounds")), "sounds 없음"))
    for snd in ("bgm.mp3", "slide.mp3", "merge.mp3", "evolve.mp3", "win.mp3", "alert.mp3", "tick.mp3"):
        check(f"미니앱 sounds/{snd}", lambda s=snd: _assert(os.path.isfile(os.path.join(MINI, "sounds", s)), "없음"))

    # 피클 대전 backend
    def duel_backend():
        assert os.path.isfile(os.path.join(MINI, "app.py")), "미니앱 폴더에 app.py 가 없습니다"
        assert read(os.path.join(MINI, "app.py")) == read(os.path.join(ROOT, "app.py")), \
            "미니앱 app.py 가 저장소와 다릅니다 (tools/build.py 재실행 필요)"
    check("미니앱 app.py == 저장소 app.py", duel_backend)


def main() -> None:
    only_core = "--core" in sys.argv
    run_core()
    if not only_core:
        run_html()
        run_sounds()
        run_duel()
        run_mini()

    print(f"\n{'✅' if not FAIL else '❌'} 통과 {PASS}건 · 실패 {len(FAIL)}건")
    for f in FAIL:
        print("   -", f)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
