/* 동물 진화 2048 — 게임 규칙 (DOM 없이 동작하는 순수 로직)
 * 브라우저에서는 window.Animal2048, 테스트에서는 전역 객체로 쓴다.
 */
(function (global) {
  'use strict';

  var VALUES = [2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096];
  var WIN_VALUE = 2048;

  var uid = 1;

  function nextId() {
    return uid++;
  }

  function setIdFloor(n) {
    if (typeof n === 'number' && n >= uid) uid = n + 1;
  }

  /* 타일 한 장. 오리지널 2048 처럼 previousPosition(직전 칸)과
   * mergedFrom(합쳐진 두 타일)을 함께 들고 다녀 화면이 미끄러짐을 그릴 수 있게 한다. */
  function makeTile(r, c, value) {
    return { id: nextId(), r: r, c: c, value: value, previousPosition: null, mergedFrom: null };
  }

  function createState(size) {
    var s = {
      size: size === 5 ? 5 : 4,
      tiles: [],
      score: 0,
      moves: 0,
      won: false,
      over: false,
      keepGoing: false
    };
    addRandomTile(s);
    addRandomTile(s);
    return s;
  }

  function emptyCells(state) {
    var taken = {}, out = [], i, t;
    for (i = 0; i < state.tiles.length; i++) {
      t = state.tiles[i];
      taken[t.r + ',' + t.c] = true;
    }
    for (var r = 0; r < state.size; r++) {
      for (var c = 0; c < state.size; c++) {
        if (!taken[r + ',' + c]) out.push({ r: r, c: c });
      }
    }
    return out;
  }

  function addRandomTile(state, rng) {
    var rand = typeof rng === 'function' ? rng : Math.random;
    var cells = emptyCells(state);
    if (!cells.length) return null;
    var pick = cells[Math.floor(rand() * cells.length)];
    var value = rand() < 0.9 ? 2 : 4;
    var tile = makeTile(pick.r, pick.c, value);
    state.tiles.push(tile);
    return tile;
  }

  function lineCoords(size, dir) {
    var lines = [], i, k;
    if (dir === 'left' || dir === 'right') {
      for (i = 0; i < size; i++) {
        var row = [];
        for (k = 0; k < size; k++) row.push({ r: i, c: k });
        if (dir === 'right') row.reverse();
        lines.push(row);
      }
    } else {
      for (i = 0; i < size; i++) {
        var col = [];
        for (k = 0; k < size; k++) col.push({ r: k, c: i });
        if (dir === 'down') col.reverse();
        lines.push(col);
      }
    }
    return lines;
  }

  /* 한 번의 이동. state 를 직접 갱신하고 애니메이션 정보를 돌려준다.
   * state.tiles 의 각 타일은 { id, r, c, value, previousPosition, mergedFrom } 를 갖는다.
   * 반환: { moved, slides:[{id,from:{r,c},to:{r,c}}],
   *         merges:[{id,absorbedId,r,c,value,from}], gained, spawned, won, over } */
  function applyMove(state, dir, rng) {
    if (!state || state.over) return { moved: false };
    if (!lineCoords(state.size, dir)) return { moved: false };

    var byPos = {}, i, t;
    for (i = 0; i < state.tiles.length; i++) {
      t = state.tiles[i];
      byPos[t.r + ',' + t.c] = t;
    }

    var slides = [], merges = [], survivors = [], gained = 0;
    var lines = lineCoords(state.size, dir);

    for (var li = 0; li < lines.length; li++) {
      var line = lines[li];
      var items = [];
      for (i = 0; i < line.length; i++) {
        var at = byPos[line[i].r + ',' + line[i].c];
        if (at) items.push(at);
      }
      var groups = [];
      for (i = 0; i < items.length; i++) {
        t = items[i];
        var last = groups[groups.length - 1];
        if (last && !last.merged && last.value === t.value) {
          last.merged = true;
          last.absorbed = t;
          last.next = t.value * 2;
        } else {
          groups.push({ value: t.value, next: t.value, first: t, merged: false, absorbed: null });
        }
      }
      for (i = 0; i < groups.length; i++) {
        var g = groups[i];
        var pos = line[i];
        var from = { r: g.first.r, c: g.first.c };
        var to = { r: pos.r, c: pos.c };
        var tile = {
          id: g.first.id, r: to.r, c: to.c, value: g.next,
          previousPosition: from,
          mergedFrom: null
        };
        slides.push({ id: g.first.id, from: from, to: to });
        if (g.merged) {
          var srcFrom = { r: g.absorbed.r, c: g.absorbed.c };
          tile.mergedFrom = [
            { id: g.first.id, value: g.value, previousPosition: from },
            { id: g.absorbed.id, value: g.absorbed.value, previousPosition: srcFrom }
          ];
          slides.push({ id: g.absorbed.id, from: srcFrom, to: to });
          merges.push({
            id: g.first.id, absorbedId: g.absorbed.id,
            r: to.r, c: to.c, value: g.next, from: g.value
          });
          gained += g.next;
        }
        survivors.push(tile);
      }
    }

    var moved = merges.length > 0;
    for (i = 0; i < slides.length; i++) {
      if (slides[i].from.r !== slides[i].to.r || slides[i].from.c !== slides[i].to.c) { moved = true; break; }
    }
    if (!moved) return { moved: false };

    state.tiles = survivors;
    state.score += gained;
    state.moves += 1;

    var spawned = addRandomTile(state, rng);
    var justWon = false;
    if (!state.won && maxValue(state) >= WIN_VALUE) {
      state.won = true;
      justWon = true;
    }
    state.over = !canMove(state);

    return {
      moved: true,
      slides: slides,
      merges: merges,
      gained: gained,
      spawned: spawned,
      won: justWon,
      over: state.over
    };
  }

  function canMove(state) {
    if (!state) return false;
    if (state.tiles.length < state.size * state.size) return true;
    var map = {}, i, t;
    for (i = 0; i < state.tiles.length; i++) {
      t = state.tiles[i];
      map[t.r + ',' + t.c] = t.value;
    }
    for (i = 0; i < state.tiles.length; i++) {
      t = state.tiles[i];
      if (map[t.r + ',' + (t.c + 1)] === t.value) return true;
      if (map[(t.r + 1) + ',' + t.c] === t.value) return true;
    }
    return false;
  }

  function maxValue(state) {
    var m = 0;
    for (var i = 0; i < state.tiles.length; i++) if (state.tiles[i].value > m) m = state.tiles[i].value;
    return m;
  }

  function hasValue(state, value) {
    for (var i = 0; i < state.tiles.length; i++) if (state.tiles[i].value === value) return true;
    return false;
  }

  function snapshot(state) {
    return {
      size: state.size,
      score: state.score,
      moves: state.moves,
      won: state.won,
      over: state.over,
      keepGoing: state.keepGoing,
      tiles: state.tiles.map(function (t) { return { id: t.id, r: t.r, c: t.c, value: t.value }; })
    };
  }

  function restore(state, snap) {
    state.size = snap.size;
    state.score = snap.score;
    state.moves = snap.moves;
    state.won = snap.won;
    state.over = snap.over;
    state.keepGoing = !!snap.keepGoing;
    state.tiles = snap.tiles.map(function (t) { return { id: t.id, r: t.r, c: t.c, value: t.value }; });
    return state;
  }

  function serialize(state) {
    var maxId = 0;
    var tiles = state.tiles.map(function (t) {
      if (t.id > maxId) maxId = t.id;
      return [t.r, t.c, t.value, t.id];
    });
    return {
      v: 1,
      size: state.size,
      score: state.score,
      moves: state.moves,
      won: state.won,
      over: state.over,
      keepGoing: state.keepGoing,
      maxId: maxId,
      tiles: tiles
    };
  }

  function deserialize(obj) {
    if (!obj || obj.v !== 1 || (obj.size !== 4 && obj.size !== 5) || !Array.isArray(obj.tiles)) return null;
    var state = {
      size: obj.size,
      score: Math.max(0, obj.score | 0),
      moves: Math.max(0, obj.moves | 0),
      won: !!obj.won,
      over: !!obj.over,
      keepGoing: !!obj.keepGoing,
      tiles: []
    };
    for (var i = 0; i < obj.tiles.length; i++) {
      var t = obj.tiles[i];
      if (!t || t.length < 3) continue;
      var value = t[2];
      if (VALUES.indexOf(value) === -1) continue;
      var r = t[0], c = t[1];
      if (r < 0 || c < 0 || r >= state.size || c >= state.size) continue;
      var id = t.length > 3 ? t[3] : nextId();
      if (id >= uid) uid = id + 1;
      state.tiles.push({ id: id, r: r, c: c, value: value, previousPosition: null, mergedFrom: null });
    }
    return state;
  }

  var api = {
    VALUES: VALUES,
    WIN_VALUE: WIN_VALUE,
    nextId: nextId,
    setIdFloor: setIdFloor,
    makeTile: makeTile,
    createState: createState,
    addRandomTile: addRandomTile,
    applyMove: applyMove,
    canMove: canMove,
    emptyCells: emptyCells,
    maxValue: maxValue,
    hasValue: hasValue,
    lineCoords: lineCoords,
    snapshot: snapshot,
    restore: restore,
    serialize: serialize,
    deserialize: deserialize
  };

  global.Animal2048 = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
