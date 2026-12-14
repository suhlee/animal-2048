"""피클 대전 backend(app.py) API 테스트.

`tests/run.py` 가 `run(check)` 을 불러 실행한다. Flask 의 test_client 로 실제 라우트를
호출하고, 두 사람(헤더 X-User 가 다른)이 방에 들어와 3·2·1 동시 시작 → 진행 보고 →
양쪽 종료 → 승패 판정까지를 그대로 밟는다.
"""
from __future__ import annotations

import importlib.util
import os
import sqlite3
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_PATH = os.path.join(ROOT, "app.py")
DB_NAME = "duel.sqlite3"


# --------------------------------------------------------------- helpers
def load_app(tmpdir: str):
    os.environ["DATA_DIR"] = tmpdir
    spec = importlib.util.spec_from_file_location("animal2048_duel_app", APP_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Player:
    """한 사람의 요청 도우미 (X-User 헤더로 구분)."""

    def __init__(self, mod, user: str):
        self.client = mod.app.test_client()
        self.user = user

    def get(self, path: str):
        res = self.client.get(path, headers={"X-User": self.user})
        return res.status_code, res.get_json()

    def post(self, path: str, body=None):
        res = self.client.post(path, json=body or {}, headers={"X-User": self.user})
        return res.status_code, res.get_json()

    # 자주 쓰는 동작
    def quick(self, board=4):
        return self.post("/api/duel/quick", {"board": board})

    def state(self):
        return self.get("/api/duel")

    def ready(self, ready=True):
        return self.post("/api/duel/ready", {"ready": ready})

    def progress(self, score, best, finished=False):
        return self.post("/api/duel/progress", {"score": score, "best": best, "finished": finished})

    def leave(self):
        return self.post("/api/duel/leave")


def force_start(tmpdir: str) -> None:
    """카운트다운을 이미 지난 것으로 만든다 (3.5초를 기다리지 않기 위해)."""
    conn = sqlite3.connect(os.path.join(tmpdir, DB_NAME), timeout=8)
    try:
        conn.execute("UPDATE rooms SET start_at = ?, phase = 'playing'", (time.time() - 1,))
        conn.commit()
    finally:
        conn.close()


def pair(tmpdir: str, mod, a: Player, b: Player) -> None:
    """두 사람을 같은 방에 넣고 양쪽 준비까지."""
    a.quick()
    b.quick()
    a.ready()
    b.ready()


def eq(actual, expected, label="") -> None:
    assert actual == expected, f"{label} (기대 {expected!r}, 실제 {actual!r})"


def ok(cond, label) -> None:
    assert cond, label


# --------------------------------------------------------------- tests
def run(check) -> None:
    tmpdir = tempfile.mkdtemp(prefix="animal2048-duel-")
    mod = load_app(tmpdir)

    check("대전: GET /api/load 는 대전 지원을 알린다", lambda: (
        eq(mod.app.test_client().get("/api/load").get_json()["supports_duel"], True, "supports_duel"),
        eq(mod.app.test_client().get("/api/load").get_json()["countdown_ms"], 3500, "countdown"),
    ))

    def load_is_stable():
        one = mod.app.test_client().get("/api/load").get_json()
        time.sleep(0.05)
        two = mod.app.test_client().get("/api/load").get_json()
        eq(one, two, "load 는 실행마다 달라지면 안 된다")
    check("대전: load 는 두 번 불러도 같은 값", load_is_stable)

    def no_user():
        res = mod.app.test_client().get("/api/duel")
        eq(res.status_code, 401, "X-User 없으면 401")
        eq(res.get_json()["code"], "no_user", "code")
    check("대전: 사용자 헤더가 없으면 401", no_user)

    a = Player(mod, "user-a")
    b = Player(mod, "user-b")
    c = Player(mod, "user-c")

    def empty_room():
        _s, body = a.state()
        eq(body["room"], None, "방에 들어가기 전에는 room 이 null")
    check("대전: 방에 들어가기 전 상태", empty_room)

    def quick_makes_room():
        status, body = a.quick()
        eq(status, 200, "200")
        ok(body["room"], "방 코드가 있어야 한다")
        eq(len(body["room"]), 5, "코드는 5자리")
        eq(body["phase"], "waiting", "phase")
        eq(body["seats"], 1, "혼자")
        eq(body["me"]["seat"], 0, "첫 사람은 0번 자리")
        eq(body["opp"], None, "상대 없음")
    check("대전: 빠른 대전이 방을 만든다", quick_makes_room)

    def quick_matches():
        code_a = a.state()[1]["room"]
        _s, body = b.quick()
        eq(body["room"], code_a, "두 번째 사람은 같은 방으로 자동 매칭")
        eq(body["seats"], 2, "두 명")
        eq(body["me"]["seat"], 1, "두 번째 사람은 1번 자리")
        ok(body["opp"]["present"], "상대가 접속 중으로 보인다")
    check("대전: 빠른 대전이 두 사람을 자동 매칭", quick_matches)

    def ready_one_side():
        a.ready()
        _s, body = b.state()
        eq(body["me"]["ready"], False, "나는 아직 준비 전")
        eq(body["opp"]["ready"], True, "상대는 준비 완료")
        eq(body["phase"], "waiting", "한쪽만 준비했으면 아직 대기")
        eq(body["start_in_ms"], None, "시작 시각 없음")
    check("대전: 한쪽만 준비하면 아직 시작하지 않는다", ready_one_side)

    def both_ready_countdown():
        _s, body = b.ready()
        eq(body["phase"], "countdown", "양쪽 준비 완료 → 카운트다운")
        ok(1500 <= body["start_in_ms"] <= 3600, f"시작까지 3.5초 안쪽 ({body['start_in_ms']}ms)")
        _s2, other = a.state()
        eq(other["phase"], "countdown", "상대 화면도 카운트다운")
        ok(abs(other["start_in_ms"] - body["start_in_ms"]) <= 250,
           "두 화면의 시작 시각이 거의 같다")
    check("대전: 양쪽 준비 완료 → 같은 시각에 3·2·1 시작", both_ready_countdown)

    def starts_together():
        force_start(tmpdir)
        eq(a.state()[1]["phase"], "playing", "A 화면 진행 중")
        eq(b.state()[1]["phase"], "playing", "B 화면 진행 중")
        eq(a.state()[1]["start_in_ms"], 0, "남은 시간 0")
    check("대전: 시작 시각이 지나면 양쪽 다 진행 중", starts_together)

    def report_and_see():
        a.progress(40, 64)
        _s, body = b.state()
        eq(body["me"]["best"], 0, "내 기록은 아직 0")
        eq(body["opp"]["best"], 64, "상대 최고 동물 64")
        eq(body["opp"]["score"], 40, "상대 점수 40")
        eq(body["opp"]["finished"], False, "아직 진행 중")
    check("대전: 내 기록을 올리면 상대에게 보인다", report_and_see)

    def opponent_higher():
        b.progress(60, 128)
        _s, body = a.state()
        eq(body["opp"]["best"], 128, "상대 최고 동물 128")
        eq(body["opp"]["score"], 60, "상대 점수 60")
    check("대전: 상대 최고 동물·점수를 받아 온다", opponent_higher)

    def one_finishes():
        a.progress(40, 64, finished=True)
        _s, body = a.state()
        eq(body["me"]["finished"], True, "내 기록 확정")
        ok(body["phase"] != "over", "상대가 아직이면 결과가 나오지 않는다")
        eq(body["result"], None, "결과 없음")
        _s2, other = b.state()
        eq(other["opp"]["finished"], True, "상대가 끝난 것이 보인다")
        eq(other["phase"], "playing", "나는 계속 플레이")
    check("대전: 한쪽이 먼저 끝나도 다른 쪽은 계속", one_finishes)

    def both_finished_result():
        b.progress(60, 128, finished=True)
        _s, body_a = a.state()
        eq(body_a["phase"], "over", "양쪽 다 끝나면 종료")
        eq(body_a["result"]["winner"], "opp", "더 높은 동물을 만든 B 승")
        eq(body_a["result"]["rule"], "best", "판정 기준은 최고 동물")
        eq(body_a["result"]["my_best"], 64, "내 최고")
        eq(body_a["result"]["opp_best"], 128, "상대 최고")
        _s2, body_b = b.state()
        eq(body_b["result"]["winner"], "me", "B 쪽에서는 내가 승")
    check("대전: 양쪽 종료 → 최고 동물로 승패 판정", both_finished_result)

    def progress_never_drops():
        eq(a.state()[1]["me"]["best"], 64, "높은 기록 유지 1")
        a.progress(10, 32)
        eq(a.state()[1]["me"]["best"], 64, "낮은 값은 무시하고 최고 기록 유지")
    check("대전: 최고 동물 기록은 내려가지 않는다", progress_never_drops)

    def rematch_resets():
        _s, body = a.post("/api/duel/rematch")
        eq(body["phase"], "waiting", "다시 대전 → 대기")
        eq(body["me"]["score"], 0, "점수 초기화")
        eq(body["me"]["best"], 0, "최고 동물 초기화")
        eq(body["me"]["ready"], True, "신청한 사람은 준비 완료")
        eq(body["opp"]["ready"], False, "상대는 다시 준비해야 한다")
        eq(body["result"], None, "지난 결과 지움")
        eq(body["start_in_ms"], None, "시작 시각 없음")
    check("대전: 다시 대전하기 → 판을 비우고 다시 준비", rematch_resets)

    def tie_by_score():
        b.ready()
        force_start(tmpdir)
        a.progress(10, 64, finished=True)
        b.progress(99, 64, finished=True)
        _s, body = a.state()
        eq(body["phase"], "over", "종료")
        eq(body["result"]["rule"], "score", "같은 동물이면 점수 비교")
        eq(body["result"]["winner"], "opp", "점수가 높은 B 승")
    check("대전: 최고 동물이 같으면 점수로 판정", tie_by_score)

    def tie_by_first():
        a.post("/api/duel/rematch")
        b.post("/api/duel/ready")
        force_start(tmpdir)
        a.progress(30, 64)              # A 가 먼저 64 를 만든다
        time.sleep(0.02)
        b.progress(30, 64)              # B 는 같은 값을 나중에
        a.progress(30, 64, finished=True)
        b.progress(30, 64, finished=True)
        _s, body = a.state()
        eq(body["result"]["rule"], "first", "동물·점수까지 같으면 먼저 만든 쪽")
        eq(body["result"]["winner"], "me", "먼저 만든 A 승")
        eq(b.state()[1]["result"]["winner"], "opp", "B 화면에서는 패")
    check("대전: 동물·점수까지 같으면 먼저 만든 쪽 승", tie_by_first)

    def draw():
        a.post("/api/duel/rematch")
        b.post("/api/duel/ready")
        force_start(tmpdir)
        a.progress(0, 0, finished=True)
        b.progress(0, 0, finished=True)
        _s, body = a.state()
        eq(body["result"]["winner"], "draw", "완전히 같으면 무승부")
    check("대전: 완전히 같으면 무승부", draw)

    def leave_after_game():
        _s, body = a.leave()
        eq(body["room"], None, "나가면 방이 없다")
        _s2, other = b.state()
        eq(other["room"] is not None, True, "남은 사람에게는 방이 남아 있다")
        eq(other["opp"]["left"], True, "상대가 나간 것으로 보인다")
        b.leave()
        eq(b.state()[1]["room"], None, "둘 다 나가면 방이 정리된다")
    check("대전: 나가면 방에서 빠진다", leave_after_game)

    # ---- 코드로 방 만들기 / 참가
    def create_and_join_by_code():
        _s, made = a.post("/api/duel/create", {"board": 4})
        code = made["room"]
        ok(code, "방 코드")
        eq(made["phase"], "waiting", "대기")
        _s2, joined = b.post("/api/duel/join", {"code": code.lower()})
        eq(joined["room"], code, "소문자로 넣어도 같은 방")
        eq(joined["seats"], 2, "두 명")
    check("대전: 방 만들기 + 코드로 참가", create_and_join_by_code)

    def join_wrong_code():
        status, body = c.post("/api/duel/join", {"code": "ZZZZZ"})
        eq(status, 404, "없는 코드는 404")
        eq(body["code"], "no_room", "code")
    check("대전: 없는 코드로 참가하면 404", join_wrong_code)

    def join_full():
        status, body = c.post("/api/duel/join", {"code": a.state()[1]["room"]})
        eq(status, 409, "두 명이 찬 방은 409")
        eq(body["code"], "room_full", "code")
    check("대전: 두 명이 찬 방에는 못 들어간다", join_full)

    def leave_before_start():
        a.leave()
        _s, body = b.state()
        eq(body["seats"], 1, "남은 사람은 혼자")
        eq(body["phase"], "waiting", "다시 대기")
        eq(body["opp"], None, "상대 자리 비었")
        eq(body["me"]["ready"], False, "준비도 풀린다")
    check("대전: 시작 전에 나가면 자리만 비운다", leave_before_start)

    def leave_during_play():
        # B 와 C 가 새로 대전
        b.leave()
        b.quick()
        c.quick()
        b.ready()
        c.ready()
        force_start(tmpdir)
        b.progress(20, 32)
        c.progress(30, 32, finished=True)
        b.leave()                              # B 가 대전 중 나간다 → 기록 확정
        _s, body = c.state()
        eq(body["phase"], "over", "나간 사람 기록으로 종료")
        eq(body["result"]["rule"], "score", "점수 비교")
        eq(body["result"]["winner"], "me", "남은 C 승 (30 > 20)")
    check("대전: 대전 중 나가면 그때까지 기록으로 판정", leave_during_play)

    def bad_best():
        c.leave()
        c.quick()
        status, body = c.progress(0, 7)
        eq(status, 400, "없는 동물 값은 400")
        eq(body["code"], "bad_best", "code")
    check("대전: 알 수 없는 동물 값은 거부", bad_best)

    def quick_queue_three():
        c.leave()
        p1 = Player(mod, "user-q1")
        p2 = Player(mod, "user-q2")
        p3 = Player(mod, "user-q3")
        p1.quick()
        p2.quick()
        _s, body = p3.quick()
        ok(body["room"] not in (p1.state()[1]["room"],), "세 번째는 새 방을 만든다")
        eq(body["seats"], 1, "혼자 시작")
    check("대전: 대기 중인 방이 차 있으면 새 방을 만든다", quick_queue_three)

    def progress_needs_room():
        d = Player(mod, "user-d")
        status, body = d.progress(10, 16)
        eq(status, 404, "방 없이 보고하면 404")
        eq(body["code"], "no_room", "code")
    check("대전: 방 없이 기록을 보내면 404", progress_needs_room)
