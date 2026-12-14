/* 동물 진화 2048 — 게임 규칙 단위 테스트 (quickjs 에서 실행)
 * tests/run.py 가 이 파일을 src/animal-core.js 와 함께 실행한다.
 */
(function () {
  'use strict';
  var C = globalThis.Animal2048;
  var cases = [];
  var passed = 0;

  function eq(actual, expected, label) {
    var a = JSON.stringify(actual);
    var e = JSON.stringify(expected);
    if (a === e) { passed++; cases.push('PASS ' + label); }
    else { cases.push('FAIL ' + label + ' (기대 ' + e + ', 실제 ' + a + ')'); }
  }

  function ok(cond, label) { eq(!!cond, true, label); }

  /** 보드를 값 배열로 채운 상태를 만든다 (테스트용, id 는 순서대로) */
  function board(rows, score) {
    var size = 4;
    var s = { size: size, tiles: [], score: score || 0, moves: 0, won: false, over: false, keepGoing: false };
    for (var r = 0; r < Math.min(size, rows.length); r++) {
      for (var c = 0; c < Math.min(size, rows[r].length); c++) {
        if (rows[r][c]) s.tiles.push(C.makeTile(r, c, rows[r][c]));
      }
    }
    return s;
  }

  function values(state) {
    var g = [];
    for (var r = 0; r < state.size; r++) {
      g.push([]);
      for (var c = 0; c < state.size; c++) g[r].push(0);
    }
    for (var i = 0; i < state.tiles.length; i++) {
      var t = state.tiles[i];
      g[t.r][t.c] = t.value;
    }
    return g;
  }

  var fixed = function () { return 0.5; };  // 항상 같은 칸·2 생성

  // ---------------------------------------------------------------- 시작
  var g = C.createState(4);
  eq(g.size, 4, '기본 판은 4×4');
  eq(g.tiles.length, 2, '시작 타일 2개');
  ok(g.tiles[0].value === 2 || g.tiles[0].value === 4, '시작 타일 값은 2 또는 4');
  ok(g.tiles[0].id !== g.tiles[1].id, '타일 id 는 서로 다르다');
  eq(values(g).length, 4, '보드 행 4개');

  var g5 = C.createState(5);
  eq(g5.size, 5, '5×5 판 생성');
  eq(C.createState(3).size, 4, '이상한 크기는 4×4 로');

  // ---------------------------------------------------------------- 이동/합체
  var s = board([[2, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]);
  var res = C.applyMove(s, 'left', fixed);
  ok(res.moved, '합체 가능하면 moved');
  eq(values(s)[0][0], 4, '2+2 → 4');
  eq(s.score, 4, '합체 점수 4');
  eq(s.tiles.length, 2, '합체 1 + 새 타일 1 = 2개');
  eq(res.merges.length, 1, '합체 정보 1건');
  eq(res.slides.length >= 2, true, '미끄러짐 정보가 있다');

  s = board([[2, 2, 2, 2]]);
  C.applyMove(s, 'left', fixed);
  eq(values(s)[0].slice(0, 2), [4, 4], '2 2 2 2 → 4 4 (한 번에 한 번만)');
  eq(s.score, 8, '점수 4+4');

  s = board([[4, 2, 2, 0]]);
  C.applyMove(s, 'left', fixed);
  eq(values(s)[0].slice(0, 2), [4, 4], '4 2 2 → 4 4');

  s = board([[2, 0, 0, 2]]);
  C.applyMove(s, 'left', fixed);
  eq(values(s)[0][0], 4, '떨어진 2 2 도 합체');

  s = board([[2, 4, 2, 4]]);
  var before = s.tiles.map(function (t) { return t.value; });
  res = C.applyMove(s, 'right', fixed);
  eq(res.moved, false, '움직일 수 없으면 moved=false');
  eq(s.tiles.map(function (t) { return t.value; }).sort(), before.sort(), '판이 그대로');

  // 방향
  s = board([[0, 0, 0, 0], [0, 0, 0, 2], [0, 0, 0, 0], [0, 0, 0, 0]]);
  C.applyMove(s, 'right', fixed);
  eq(values(s)[1][3], 2, '오른쪽 끝에 그대로');
  s = board([[0, 0, 0, 0], [0, 0, 0, 2], [0, 0, 0, 0], [0, 0, 0, 0]]);
  C.applyMove(s, 'up', fixed);
  ok(values(s)[0].indexOf(2) >= 0, '위로 올라간다');
  s = board([[0, 0, 0, 0], [2, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]);
  C.applyMove(s, 'down', fixed);
  ok(values(s)[3].indexOf(2) >= 0, '아래로 내려간다');

  // 병합 뒤 점수 합
  s = board([[8, 8, 16, 16]]);
  C.applyMove(s, 'left', fixed);
  eq(s.score, 16 + 32, '여러 합체 점수 합산');
  eq(values(s)[0].slice(0, 2), [16, 32], '8 8 16 16 → 16 32');

  // 새 타일은 빈 칸에만
  s = board([[2, 4, 8, 0], [32, 64, 128, 0], [0, 0, 0, 0], [0, 0, 0, 0]]);
  res = C.applyMove(s, 'right', fixed);
  eq(s.tiles.length, 7, '이동 후 타일 1개 추가');
  var spawned = res.spawned;
  ok(spawned && values(s)[spawned.r][spawned.c] === spawned.value, '새 타일이 빈 칸에 놓임');
  eq(spawned ? (spawned.value === 2 || spawned.value === 4) : false, true, '새 타일 값 2 또는 4');

  // ---------------------------------------------------------------- 이전 위치·합체 정보 (연출용)
  s = board([[4, 2, 2, 0]]);
  res = C.applyMove(s, 'left', fixed);
  var merged = null, stay = null;
  for (var q = 0; q < s.tiles.length; q++) {
    if (s.tiles[q].mergedFrom) merged = s.tiles[q];
    else if (s.tiles[q].value === 4) stay = s.tiles[q];
  }
  ok(!!merged, '합체 결과 타일에 mergedFrom 이 있다');
  eq(merged ? merged.mergedFrom.length : 0, 2, 'mergedFrom 은 두 타일');
  eq(merged ? merged.mergedFrom.map(function (m) { return m.value; }) : null, [2, 2], 'mergedFrom 은 합쳐지기 전 값을 들고 있다');
  eq(merged ? merged.mergedFrom.map(function (m) { return m.previousPosition.c; }) : null, [1, 2], 'mergedFrom 은 각자의 이전 칸을 들고 있다');
  eq(merged ? merged.previousPosition : null, { r: 0, c: 1 }, '결과 타일도 previousPosition 을 갖는다');
  eq(res.merges.length ? res.merges[0].from : null, 2, '합체 정보에 합쳐지기 전 값');
  var absorbedId = merged ? merged.mergedFrom[1].id : -1;
  ok(res.slides.some(function (sl) { return sl.id === absorbedId && sl.to.c === 1; }), '흡수된 타일도 목적지까지 미끄러진다');
  ok(stay && stay.previousPosition.r === stay.r && stay.previousPosition.c === stay.c, '움직이지 않은 타일은 previousPosition 이 제자리');
  ok(res.spawned && res.spawned.previousPosition === null, '이동 뒤 생긴 타일은 previousPosition 이 없다');
  eq(C.makeTile(0, 0, 2).previousPosition, null, '새로 만든 타일은 previousPosition 이 null');

  // 합체가 여러 건이면 각각 정보가 남는다
  s = board([[2, 2, 8, 8], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]);
  res = C.applyMove(s, 'left', fixed);
  eq(res.merges.length, 2, '한 번에 두 건 합체');
  eq(res.merges.map(function (m) { return m.value; }).sort(function (a, b) { return a - b; }), [4, 16], '합체별 결과 값');
  eq(values(s)[0].slice(0, 2), [4, 16], '두 합체 결과가 나란히');

  // ---------------------------------------------------------------- 판 종료
  var stuck = board([[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 2]]);
  eq(C.canMove(stuck), false, '빈 칸 없고 합체 불가 → 이동 불가');
  var open = board([[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 2, 4, 0]]);
  eq(C.canMove(open), true, '빈 칸이 있으면 이동 가능');
  var mergeable = board([[2, 2, 4, 8], [4, 8, 16, 32], [8, 16, 32, 64], [16, 32, 64, 128]]);
  eq(C.canMove(mergeable), true, '붙은 같은 값이 있으면 이동 가능');

  var over = board([[2, 4, 2, 4], [4, 2, 4, 2], [2, 4, 2, 4], [4, 4, 2, 4]]);
  over.over = false;
  C.applyMove(over, 'left', fixed);
  eq(over.over, true, '마지막 칸이 차면 게임 오버');

  // ---------------------------------------------------------------- 최고 동물·승리
  s = board([[1024, 1024, 0, 0]]);
  res = C.applyMove(s, 'left', fixed);
  eq(C.maxValue(s), 2048, '1024+1024 → 2048');
  eq(res.won, true, '2048 달성 표시');
  eq(s.won, true, '상태에 승리 기록');

  s = board([[512, 512, 0, 0]]);
  res = C.applyMove(s, 'left', fixed);
  eq(res.won, false, '1024 까지는 승리 아님');

  s = board([[2048, 2048, 0, 0]]);
  res = C.applyMove(s, 'left', fixed);
  eq(C.maxValue(s), 4096, '2048+2048 → 4096 황금 용');

  // ---------------------------------------------------------------- 저장/복원
  s = board([[2, 4, 0, 0], [0, 0, 8, 0], [0, 0, 0, 16], [0, 0, 0, 0]], 120);
  s.moves = 7;
  var snap = C.snapshot(s);
  C.applyMove(s, 'left', fixed);
  C.restore(s, snap);
  eq(s.score, 120, '되돌리기: 점수 복원');
  eq(s.moves, 7, '되돌리기: 이동 수 복원');
  eq(values(s)[0][0], 2, '되돌리기: 판 복원');

  var ser = C.serialize(s);
  var back = C.deserialize(JSON.parse(JSON.stringify(ser)));
  ok(!!back, '저장 데이터 복원');
  eq(back.score, s.score, '저장: 점수');
  eq(values(back), values(s), '저장: 판');
  eq(C.deserialize(null), null, '잘못된 저장 데이터는 null');
  eq(C.deserialize({ v: 1, size: 9, tiles: [] }), null, '이상한 크기는 거부');
  eq(C.deserialize({ v: 1, size: 4, tiles: [[0, 0, 7, 1]] }).tiles.length, 0, '잘못된 타일 값은 건너뛴다');

  // ---------------------------------------------------------------- 빈 칸 계산
  s = board([[2, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]);
  eq(C.emptyCells(s).length, 15, '빈 칸 15개');

  // ---------------------------------------------------------------- 결과
  globalThis.__TEST_RESULT__ = { passed: passed, cases: cases };
})();
