"""동물 진화 2048 — 🐾 피클 대전 backend (Flask + SQLite).

두 사람이 각자 폰에서 이 미니앱을 열고 한 방에 들어오면, 서버가 정한 **같은 시작 시각**에
양쪽 화면에서 3 → 2 → 1 → 출발! 카운트다운이 함께 돌고 보드가 동시에 열린다.
대전 중에는 각자 자기 최고 동물·점수를 보고하고(1~1.5초 폴링) 상대 것을 받아 간다.
한쪽 판이 먼저 막혀도 다른 쪽은 계속하고, **양쪽 다 끝나면** 최고 동물 → 점수 → 먼저 만든 쪽
순서로 승패를 정한다.

이 프로세스는 요청마다 새로 뜨므로 남겨야 하는 것은 모두 DATA_DIR 의 SQLite 에 둔다.
"""

from __future__ import annotations

import json
import os
import random
import sqlite3
import time
from contextlib import contextmanager

from flask import Flask, jsonify, request

app = Flask(__name__)

DATA_DIR = os.environ.get("DATA_DIR", ".")
DB_NAME = "duel.sqlite3"

VALUES = (2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096)
BOARD_SIZES = (4, 5)
COUNTDOWN_MS = 3500          # '준비 완료' 두 번 → 3.5초 뒤 동시 출발
ROOM_TTL_S = 3 * 3600        # 3시간 지난 방은 잊는다
QUEUE_WINDOW_S = 15 * 60     # 빠른 대전 대기열에 남아 있는 시간
PRESENT_S = 25               # 이 시간 안에 폴링한 사람은 '접속 중'
CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 헷갈리는 0/O/1/I 제외
CODE_LEN = 5
MAX_SCORE = 100_000_000


class ApiError(Exception):
    def __init__(self, code: str, message: str, status: int = 409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# ---------------------------------------------------------------- storage
def connect() -> sqlite3.Connection:
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(os.path.join(DATA_DIR, DB_NAME), timeout=8, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=8000")
    return conn


def prepare(conn: sqlite3.Connection) -> None:
    conn.execute(
        """CREATE TABLE IF NOT EXISTS rooms (
               id          INTEGER PRIMARY KEY AUTOINCREMENT,
               code        TEXT NOT NULL UNIQUE,
               board       INTEGER NOT NULL,
               phase       TEXT NOT NULL,
               start_at    REAL,
               result      TEXT,
               created_at  REAL NOT NULL,
               updated_at  REAL NOT NULL)"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS players (
               room_id     INTEGER NOT NULL,
               seat        INTEGER NOT NULL,
               user        TEXT NOT NULL,
               ready       INTEGER NOT NULL DEFAULT 0,
               score       INTEGER NOT NULL DEFAULT 0,
               best        INTEGER NOT NULL DEFAULT 0,
               best_at     REAL,
               finished    INTEGER NOT NULL DEFAULT 0,
               seen_at     REAL NOT NULL,
               left_at     REAL,
               PRIMARY KEY (room_id, seat))"""
    )
    conn.execute("CREATE INDEX IF NOT EXISTS players_user ON players (user)")


@contextmanager
def transaction(conn: sqlite3.Connection):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise


# ---------------------------------------------------------------- people
def caller() -> str:
    user = (request.headers.get("X-User") or "").strip()
    if not user:
        raise ApiError("no_user", "사용자를 확인할 수 없어요.", 401)
    return user


def players_of(conn: sqlite3.Connection, room_id: int, include_left: bool = True) -> dict[int, sqlite3.Row]:
    """자리별 참가자. include_left=True 면 이미 나간 사람도 그때까지의 기록과 함께 남는다."""
    sql = "SELECT * FROM players WHERE room_id = ?"
    if not include_left:
        sql += " AND left_at IS NULL"
    rows = conn.execute(sql + " ORDER BY seat", (room_id,)).fetchall()
    return {int(r["seat"]): r for r in rows}


def find_room(conn: sqlite3.Connection, user: str):
    """내가 아직 나가지 않은 가장 최근 방."""
    return conn.execute(
        "SELECT r.* FROM rooms r JOIN players p ON p.room_id = r.id "
        "WHERE p.user = ? AND p.left_at IS NULL AND r.updated_at > ? "
        "ORDER BY r.updated_at DESC LIMIT 1",
        (user, time.time() - ROOM_TTL_S),
    ).fetchone()


def touch(conn: sqlite3.Connection, room_id: int) -> None:
    conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (time.time(), room_id))


def new_code(conn: sqlite3.Connection) -> str:
    for _ in range(60):
        code = "".join(random.choice(CODE_CHARS) for _ in range(CODE_LEN))
        if conn.execute("SELECT 1 FROM rooms WHERE code = ?", (code,)).fetchone() is None:
            return code
    raise ApiError("code_busy", "방 코드를 만들지 못했어요. 다시 해 주세요.", 503)


def create_room(conn: sqlite3.Connection, user: str, board: int) -> int:
    now = time.time()
    cur = conn.execute(
        "INSERT INTO rooms (code, board, phase, start_at, result, created_at, updated_at)"
        " VALUES (?, ?, 'waiting', NULL, NULL, ?, ?)",
        (new_code(conn), board, now, now),
    )
    room_id = int(cur.lastrowid)
    conn.execute(
        "INSERT INTO players (room_id, seat, user, ready, score, best, best_at, finished, seen_at)"
        " VALUES (?, 0, ?, 0, 0, 0, NULL, 0, ?)",
        (room_id, user, now),
    )
    return room_id


def seat_me(conn: sqlite3.Connection, room_id: int, user: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM players WHERE room_id = ? AND user = ? AND left_at IS NULL",
        (room_id, user),
    ).fetchone()
    if row is None:
        raise ApiError("not_seated", "그 방에 없어요.")
    return row


# ---------------------------------------------------------------- rules
def effective_phase(room: sqlite3.Row, now: float) -> str:
    phase = room["phase"]
    if phase == "countdown" and room["start_at"] is not None and now >= float(room["start_at"]):
        return "playing"
    return phase


def decide(me: sqlite3.Row, opp: sqlite3.Row) -> dict:
    """최고 동물 → 점수 → 먼저 만든 쪽. 반환: {'seat': 0|1|None, 'rule': ...}"""
    my_best = int(me["best"])
    op_best = int(opp["best"])
    if my_best != op_best:
        return {"seat": int(me["seat"]) if my_best > op_best else int(opp["seat"]), "rule": "best"}
    if int(me["score"]) != int(opp["score"]):
        return {"seat": int(me["seat"]) if int(me["score"]) > int(opp["score"]) else int(opp["seat"]), "rule": "score"}
    my_at = me["best_at"] if me["best_at"] is not None else float("inf")
    op_at = opp["best_at"] if opp["best_at"] is not None else float("inf")
    if my_at == op_at:
        return {"seat": None, "rule": "draw"}
    return {"seat": int(me["seat"]) if my_at < op_at else int(opp["seat"]), "rule": "first"}


def conclude(conn: sqlite3.Connection, room: sqlite3.Row) -> sqlite3.Row:
    """양쪽 다 끝났으면 승패를 확정한다 (한 번만)."""
    if room["phase"] == "over":
        return room
    players = players_of(conn, room["id"])
    if len(players) < 2 or not all(int(p["finished"]) for p in players.values()):
        return room
    me, opp = players[0], players[1]
    verdict = decide(me, opp)
    result = {
        "seat": verdict["seat"],
        "rule": verdict["rule"],
        "best": [int(me["best"]), int(opp["best"])],
        "score": [int(me["score"]), int(opp["score"])],
        "finished_at": time.time(),
    }
    conn.execute(
        "UPDATE rooms SET phase = 'over', result = ?, updated_at = ? WHERE id = ?",
        (json.dumps(result), time.time(), room["id"]),
    )
    return conn.execute("SELECT * FROM rooms WHERE id = ?", (room["id"],)).fetchone()


def leave_room(conn: sqlite3.Connection, room: sqlite3.Row, user: str, now: float) -> None:
    """한 사람이 방을 떠난다.

    시작 전이면 자리만 비우고(다른 사람은 다시 기다린다), 시작 뒤라면 그때까지의 기록을
    확정해 남은 사람이 끝냈을 때 승패를 낼 수 있게 한다.
    """
    row = seat_me(conn, room["id"], user)
    phase = effective_phase(room, now)
    if phase in ("waiting", "countdown") and (room["start_at"] is None or now < float(room["start_at"])):
        if phase == "countdown":
            # 한쪽이 시작 직전에 나가면 카운트다운을 무른다
            conn.execute(
                "UPDATE rooms SET phase = 'waiting', start_at = NULL, updated_at = ? WHERE id = ?",
                (now, room["id"]),
            )
            conn.execute(
                "UPDATE players SET ready = 0 WHERE room_id = ? AND seat != ?",
                (room["id"], int(row["seat"])),
            )
        conn.execute("DELETE FROM players WHERE room_id = ? AND user = ?", (room["id"], user))
        touch(conn, room["id"])
        return
    conn.execute(
        "UPDATE players SET left_at = ?, finished = 1, seen_at = ? WHERE room_id = ? AND user = ?",
        (now, now, room["id"], user),
    )
    conn.execute(
        "UPDATE rooms SET phase = 'playing' WHERE id = ? AND phase = 'countdown'",
        (room["id"],),
    )
    touch(conn, room["id"])
    conclude(conn, conn.execute("SELECT * FROM rooms WHERE id = ?", (room["id"],)).fetchone())


def abandon_if_idle(conn: sqlite3.Connection, user: str, now: float) -> sqlite3.Row | None:
    """기다리던 방·끝난 방은 정리하고, 진행 중인 대전이면 그 방을 돌려준다."""
    room = find_room(conn, user)
    if room is None:
        return None
    if effective_phase(room, now) in ("countdown", "playing"):
        return room
    leave_room(conn, room, user, now)
    return None


# ---------------------------------------------------------------- payload
def side(row: sqlite3.Row | None, now: float) -> dict | None:
    if row is None:
        return None
    return {
        "seat": int(row["seat"]),
        "ready": bool(row["ready"]),
        "score": int(row["score"]),
        "best": int(row["best"]),
        "finished": bool(row["finished"]),
        "left": row["left_at"] is not None,
        "present": (now - float(row["seen_at"])) < PRESENT_S,
    }


def payload(conn: sqlite3.Connection, user: str) -> dict:
    room = find_room(conn, user)
    if room is None:
        return {"ok": True, "room": None}
    now = time.time()
    players = players_of(conn, room["id"])
    mine = None
    for p in players.values():
        if p["user"] == user:
            mine = p
    if mine is None:
        return {"ok": True, "room": None}
    seat = int(mine["seat"])
    opp = players.get(1 - seat)
    phase = effective_phase(room, now)
    out = {
        "ok": True,
        "room": room["code"],
        "board": int(room["board"]),
        "phase": phase,
        "seats": len([p for p in players.values() if p["left_at"] is None]),
        "opp_here": opp is not None,
        "server_ms": int(now * 1000),
        "start_in_ms": (
            max(0, int((float(room["start_at"]) - now) * 1000)) if room["start_at"] is not None else None
        ),
        "me": side(mine, now),
        "opp": side(opp, now),
        "result": None,
    }
    if room["result"]:
        raw = json.loads(room["result"])
        winner = raw.get("seat")
        out["result"] = {
            "winner": "draw" if winner is None else ("me" if winner == seat else "opp"),
            "rule": raw.get("rule"),
            "my_best": raw["best"][seat],
            "opp_best": raw["best"][1 - seat],
            "my_score": raw["score"][seat],
            "opp_score": raw["score"][1 - seat],
        }
    return out


def run_write(user: str, action) -> tuple:
    """한 번의 쓰기 트랜잭션 안에서 action(conn) 을 실행하고 최신 상태를 돌려준다."""
    conn = connect()
    try:
        prepare(conn)
        try:
            with transaction(conn):
                action(conn)
        except ApiError as err:
            return jsonify(ok=False, code=err.code, message=err.message), err.status
        return jsonify(payload(conn, user))
    finally:
        conn.close()


# ---------------------------------------------------------------- routes
@app.get("/api/load")
def api_load():
    """페이지를 열 때마다 앱이 받아 간다. 실행마다 달라지는 값은 넣지 않는다."""
    return jsonify(
        ok=True,
        supports_duel=True,
        board=4,
        countdown_ms=COUNTDOWN_MS,
        poll_ms=1200,
        values=list(VALUES),
        version=2,
    )


@app.get("/api/duel")
def api_state():
    """대전 상태 폴링 — 내 방·양쪽 기록·시작까지 남은 시간."""
    user = caller()
    conn = connect()
    try:
        prepare(conn)
        with transaction(conn):
            room = find_room(conn, user)
            if room is not None:
                conn.execute(
                    "UPDATE players SET seen_at = ? WHERE room_id = ? AND user = ? AND left_at IS NULL",
                    (time.time(), room["id"], user),
                )
        return jsonify(payload(conn, user))
    finally:
        conn.close()


@app.post("/api/duel/quick")
def api_quick():
    """빠른 대전 — 기다리는 방에 들어가고, 없으면 새로 만든다."""
    user = caller()
    body = request.get_json(silent=True) or {}
    board = 4

    def action(conn):
        now = time.time()
        conn.execute("DELETE FROM rooms WHERE updated_at < ?", (now - ROOM_TTL_S,))
        have = find_room(conn, user)
        if have is not None:
            phase = effective_phase(have, now)
            alone_waiting = (
                phase == "waiting"
                and len(players_of(conn, have["id"])) == 1
                and float(have["created_at"]) < now - QUEUE_WINDOW_S
            )
            if phase != "over" and not alone_waiting:
                touch(conn, have["id"])
                return
            leave_room(conn, have, user, now)
        open_room = conn.execute(
            "SELECT r.* FROM rooms r WHERE r.phase = 'waiting' AND r.start_at IS NULL"
            " AND r.board = ? AND r.created_at > ?"
            " AND (SELECT COUNT(*) FROM players p WHERE p.room_id = r.id AND p.left_at IS NULL) = 1"
            " ORDER BY r.created_at ASC LIMIT 1",
            (board, now - QUEUE_WINDOW_S),
        ).fetchone()
        if open_room is not None:
            taken = {int(p["seat"]) for p in players_of(conn, open_room["id"]).values()}
            free = [s for s in (0, 1) if s not in taken]
            if free:
                conn.execute(
                    "INSERT INTO players (room_id, seat, user, ready, score, best, best_at,"
                    " finished, seen_at) VALUES (?, ?, ?, 0, 0, 0, NULL, 0, ?)",
                    (open_room["id"], free[0], user, now),
                )
                touch(conn, open_room["id"])
                return
        create_room(conn, user, board)

    return run_write(user, action)


@app.post("/api/duel/create")
def api_create():
    """방 만들기 — 코드를 불러 주고 상대를 기다린다."""
    user = caller()
    body = request.get_json(silent=True) or {}
    board = body.get("board", 4)
    board = board if board in BOARD_SIZES else 4

    def action(conn):
        now = time.time()
        have = abandon_if_idle(conn, user, now)
        if have is not None:
            touch(conn, have["id"])
            return
        create_room(conn, user, board)

    return run_write(user, action)


@app.post("/api/duel/join")
def api_join():
    """코드로 참가."""
    user = caller()
    body = request.get_json(silent=True) or {}
    raw = str(body.get("code") or "").upper().replace(" ", "").replace("-", "")
    if not raw or len(raw) > 8:
        raise ApiError("bad_code", "방 코드를 확인해 주세요.", 400)

    def action(conn):
        now = time.time()
        have = find_room(conn, user)
        if have is not None and have["code"] == raw:
            touch(conn, have["id"])
            return
        if have is not None:
            if effective_phase(have, now) in ("countdown", "playing"):
                touch(conn, have["id"])
                return          # 진행 중인 대전을 잃지 않는다
            leave_room(conn, have, user, now)
        room = conn.execute(
            "SELECT * FROM rooms WHERE code = ? AND updated_at > ?", (raw, now - ROOM_TTL_S)
        ).fetchone()
        if room is None:
            raise ApiError("no_room", "그 코드의 방이 없어요.", 404)
        players = players_of(conn, room["id"], include_left=False)
        if any(p["user"] == user for p in players.values()):
            touch(conn, room["id"])
            return
        phase = effective_phase(room, now)
        if phase != "waiting" or room["start_at"] is not None:
            raise ApiError("already_started", "이미 시작한 방이에요.", 409)
        taken = set(players.keys())
        free = [s for s in (0, 1) if s not in taken]
        if not free:
            raise ApiError("room_full", "이 방은 이미 두 명이에요.", 409)
        conn.execute(
            "INSERT INTO players (room_id, seat, user, ready, score, best, best_at, finished, seen_at)"
            " VALUES (?, ?, ?, 0, 0, 0, NULL, 0, ?)",
            (room["id"], free[0], user, now),
        )
        touch(conn, room["id"])

    return run_write(user, action)


@app.post("/api/duel/ready")
def api_ready():
    """준비 완료 — 양쪽 다 준비되면 서버가 같은 시작 시각을 정한다."""
    user = caller()
    body = request.get_json(silent=True) or {}
    ready = 1 if body.get("ready", True) else 0

    def action(conn):
        room = find_room(conn, user)
        if room is None:
            raise ApiError("no_room", "먼저 대전 방에 들어가 주세요.", 404)
        now = time.time()
        phase = effective_phase(room, now)
        if phase in ("countdown", "playing", "over"):
            return  # 이미 시작했으면 준비 상태는 건드리지 않는다
        conn.execute(
            "UPDATE players SET ready = ?, seen_at = ? WHERE room_id = ? AND user = ?",
            (ready, now, room["id"], user),
        )
        touch(conn, room["id"])
        players = players_of(conn, room["id"], include_left=False)
        if len(players) >= 2 and all(int(p["ready"]) for p in players.values()) \
                and room["start_at"] is None:
            start_at = now + COUNTDOWN_MS / 1000.0
            conn.execute(
                "UPDATE rooms SET phase = 'countdown', start_at = ?, result = NULL, updated_at = ?"
                " WHERE id = ?",
                (start_at, now, room["id"]),
            )
        elif room["start_at"] is None:
            conn.execute(
                "UPDATE rooms SET phase = 'waiting', updated_at = ? WHERE id = ?",
                (now, room["id"]),
            )

    return run_write(user, action)


@app.post("/api/duel/progress")
def api_progress():
    """내 최고 동물·점수·끝났는지 보고."""
    user = caller()
    body = request.get_json(silent=True) or {}
    try:
        best = int(body.get("best") or 0)
        score = int(body.get("score") or 0)
    except (TypeError, ValueError):
        raise ApiError("bad_number", "숫자가 아니에요.", 400)
    if best < 0 or best not in VALUES + (0,):
        raise ApiError("bad_best", "알 수 없는 동물이에요.", 400)
    score = max(0, min(MAX_SCORE, score))
    finished = 1 if body.get("finished") else 0

    def action(conn):
        room = find_room(conn, user)
        if room is None:
            raise ApiError("no_room", "대전 방이 없어요.", 404)
        now = time.time()
        row = seat_me(conn, room["id"], user)
        prev_best = int(row["best"])
        best_at = row["best_at"]
        value = best
        if value > prev_best:
            best_at = now
        if value < prev_best:
            value = prev_best          # 최고 기록은 내려가지 않는다
        conn.execute(
            "UPDATE players SET score = ?, best = ?, best_at = ?, finished = ?, seen_at = ?"
            " WHERE room_id = ? AND user = ?",
            (score, value, best_at, finished or int(row["finished"]), now, room["id"], user),
        )
        if effective_phase(room, now) == "countdown":
            conn.execute("UPDATE rooms SET phase = 'playing' WHERE id = ?", (room["id"],))
        touch(conn, room["id"])
        conclude(conn, conn.execute("SELECT * FROM rooms WHERE id = ?", (room["id"],)).fetchone())

    return run_write(user, action)


@app.post("/api/duel/rematch")
def api_rematch():
    """같은 상대와 다시 — 판을 비우고 다시 준비부터."""
    user = caller()

    def action(conn):
        room = find_room(conn, user)
        if room is None:
            raise ApiError("no_room", "대전 방이 없어요.", 404)
        now = time.time()
        conn.execute(
            "UPDATE players SET ready = 0, score = 0, best = 0, best_at = NULL, finished = 0,"
            " seen_at = ? WHERE room_id = ?",
            (now, room["id"]),
        )
        conn.execute(
            "UPDATE players SET ready = 1 WHERE room_id = ? AND user = ?", (room["id"], user)
        )
        conn.execute(
            "UPDATE rooms SET phase = 'waiting', start_at = NULL, result = NULL, updated_at = ?"
            " WHERE id = ?",
            (now, room["id"]),
        )

    return run_write(user, action)


@app.post("/api/duel/leave")
def api_leave():
    """방에서 나간다 (대전 중이면 그때까지 기록으로 확정)."""
    user = caller()

    def action(conn):
        room = find_room(conn, user)
        if room is None:
            return
        conn.execute("UPDATE players SET seen_at = ? WHERE room_id = ? AND user = ?",
                     (time.time(), room["id"], user))
        leave_room(conn, room, user, time.time())

    return run_write(user, action)


@app.errorhandler(ApiError)
def _api_error(err: ApiError):
    return jsonify(ok=False, code=err.code, message=err.message), err.status


if __name__ == "__main__":   # 로컬에서 backend 만 띄워 볼 때 (미니앱에서는 앱이 띄운다)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "8000")), debug=False)
