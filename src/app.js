/* 동물 진화 2048 — 화면·조작·소리
 *
 * 타일 움직임은 오리지널 2048(Gabriele Cirulli)의 구조를 그대로 따른다.
 *   · 타일마다 고유 id 를 계속 들고 다니고, 이동할 때 previousPosition 이 생긴다.
 *   · 미끄러짐 = transform: translate3d(...) 을 목적지로 바꾸는 100ms ease-in-out 전환.
 *   · 합체 결과 타일은 미끄러지는 동안 scale(0) 로 숨고, 착지(100ms) 순간
 *     scale(0) → scale(1.2) → scale(1) 팝으로 나타난다.
 *   · 흡수된 타일은 목적지까지 같이 미끄러진 뒤 착지 순간 지운다(유령 타일).
 *   · 새로 생기는 타일은 착지 뒤에 scale(0) → scale(1) 로 톡 나타난다.
 * 그래서 손가락을 빠르게 연달아 밀어도 타일이 순간이동하지 않고,
 * 진행 중이던 미끄러짐에서 곧바로 다음 칸으로 방향만 꺾인다.
 */
(function () {
  'use strict';

  var C = window.Animal2048;
  var ART = window.AnimalArt;
  var ORDER = ART.ORDER;

  var SLIDE_MS = 100;      // 미끄러짐 시간 (오리지널과 같은 100ms)

  /* ── 저장 ─────────────────────────────────────────────── */
  var KEY = {
    best: function (n) { return 'animal2048.best.' + n; },
    dex: function (v) { return 'animal2048.dex.' + v; },
    bgm: 'animal2048.bgm',
    sfx: 'animal2048.sfx',
    size: 'animal2048.size',
    save: 'animal2048.save',
    duel: 'animal2048.duel'
  };

  function lsGet(key, def) {
    try {
      var v = window.localStorage.getItem(key);
      return v === null ? def : v;
    } catch (e) { return def; }
  }
  function lsSet(key, value) {
    try { window.localStorage.setItem(key, String(value)); } catch (e) {}
  }

  /* ── DOM ─────────────────────────────────────────────── */
  var board = document.getElementById('board');
  var boardWrap = document.getElementById('boardWrap');
  var boardSlot = document.getElementById('boardSlot');
  var gridEl = document.getElementById('grid');
  var tilesEl = document.getElementById('tiles');
  var scoreEl = document.getElementById('score');
  var bestEl = document.getElementById('best');
  var movesEl = document.getElementById('moves');
  var scoreBox = document.getElementById('scoreBox');
  var dexListEl = document.getElementById('dexList');
  var dexCountEl = document.getElementById('dexCount');
  var overlay = document.getElementById('overlay');
  var toastEl = document.getElementById('toast');
  var btnBgm = document.getElementById('btnBgm');
  var btnSfx = document.getElementById('btnSfx');
  var btnUndo = document.getElementById('btnUndo');
  var btnRestart = document.getElementById('btnRestart');
  var modeBtns = Array.prototype.slice.call(document.querySelectorAll('.mode button'));

  /* ── 상태 ─────────────────────────────────────────────── */
  var game = null;
  var best = { 4: 0, 5: 0 };
  var dex = {};
  var history = [];
  var cellSize = 72;
  var gap = 8;
  var sheetMode = null;
  var toastTimer = null;

  /* 대전 모드 (duel.js 가 켜고 끔다) */
  var duelMode = false;
  var inputLocked = false;
  var duelCode = '';
  var soloParked = null;
  var duelHook = null;

  /* 타일 레이어 */
  var tileMap = new Map();     // id -> { el, r, c, value, isNew, isPop, isMerging }
  var ghosts = [];             // 합체에 흡수되어 곧 사라질 타일 요소
  var settleTimer = null;      // 착지 후처리 예약
  var pendingLand = null;      // 착지 때 처리할 이동 결과

  /* ── 소리 ─────────────────────────────────────────────── */
  var bgmEl = null;
  var pools = {};
  var poolIdx = { slide: 0, merge: 0, evolve: 0, win: 0, alert: 0, tick: 0 };
  var bgmOn = true;
  var sfxOn = true;
  var audioUnlocked = false;

  function initAudio() {
    try {
      bgmEl = new Audio('sounds/bgm.mp3');
      bgmEl.loop = true;
      bgmEl.preload = 'auto';
      bgmEl.volume = 0.5;
    } catch (e) { bgmEl = null; }

    ['slide', 'merge', 'evolve', 'win', 'alert', 'tick'].forEach(function (name) {
      var pool = [];
      for (var i = 0; i < 3; i++) {
        try {
          var a = new Audio('sounds/' + name + '.mp3');
          a.preload = 'auto';
          a.volume = name === 'slide' ? 0.42
            : name === 'tick' ? 0.5
            : name === 'alert' ? 0.62
            : (name === 'win' ? 0.7 : 0.72);
          pool.push(a);
        } catch (e) { /* 소리 없이도 게임은 된다 */ }
      }
      pools[name] = pool;
    });
  }

  function unlockAudio() {
    if (audioUnlocked) return;
    audioUnlocked = true;
    if (bgmEl && bgmOn) {
      var p = bgmEl.play();
      if (p && p.catch) p.catch(function () {});
    }
    Object.keys(pools).forEach(function (name) {
      pools[name].forEach(function (a) {
        try {
          a.muted = true;
          var pr = a.play();
          if (pr && pr.then) {
            pr.then(function () {
              a.pause();
              a.currentTime = 0;
              a.muted = false;
            }).catch(function () { a.muted = false; });
          } else {
            a.pause();
            a.currentTime = 0;
            a.muted = false;
          }
        } catch (e) {}
      });
    });
  }

  var sfxCount = { slide: 0, merge: 0, evolve: 0, win: 0, alert: 0, tick: 0 };
  var lastSfx = null;      // 마지막 효과음이 실제로 울렸는지 확인용

  /* rate 를 주면 그만큼 빠르고 높게 재생한다 (합체 음을 값에 따라 올려 신나게) */
  function sfx(name, rate) {
    if (!sfxOn || !audioUnlocked) return;
    if (sfxCount[name] !== undefined) sfxCount[name]++;
    var pool = pools[name];
    if (!pool || !pool.length) return;
    var a = pool[poolIdx[name]++ % pool.length];
    try {
      a.currentTime = 0;
      var r = rate || 1;
      if (Math.abs(a.playbackRate - r) > 0.001) {
        // 음정도 같이 올라가도록 (보통은 pitch 보존이 기본)
        try { a.preservesPitch = false; } catch (e1) {}
        try { a.webkitPreservesPitch = false; } catch (e2) {}
        try { a.mozPreservesPitch = false; } catch (e3) {}
        a.playbackRate = r;
      }
      var p = a.play();
      if (p && p.then) {
        p.then(function () {
          lastSfx = { name: name, rate: a.playbackRate, at: a.currentTime, paused: a.paused };
        }).catch(function (err) {
          lastSfx = { name: name, error: String(err && err.name || err) };
        });
      }
    } catch (e) {}
  }

  function setBgm(on) {
    bgmOn = !!on;
    lsSet(KEY.bgm, bgmOn ? '1' : '0');
    btnBgm.setAttribute('aria-pressed', bgmOn ? 'true' : 'false');
    btnBgm.textContent = bgmOn ? '🎵' : '🔇';
    btnBgm.title = bgmOn ? '배경음악 끄기' : '배경음악 켜기';
    if (!bgmEl) return;
    if (bgmOn) {
      if (audioUnlocked) {
        var p = bgmEl.play();
        if (p && p.catch) p.catch(function () {});
      }
    } else {
      bgmEl.pause();
    }
  }

  function setSfx(on) {
    sfxOn = !!on;
    lsSet(KEY.sfx, sfxOn ? '1' : '0');
    btnSfx.setAttribute('aria-pressed', sfxOn ? 'true' : 'false');
    btnSfx.textContent = sfxOn ? '🔔' : '🔕';
    btnSfx.title = sfxOn ? '효과음 끄기' : '효과음 켜기';
  }

  /* ── 배치 ─────────────────────────────────────────────── */
  /* 폰 화면: 남는 세로 공간에 맞춰 판을 줄여, 아래 방향키까지 한 화면에 들어오게 */
  function fitBoard() {
    if (!boardWrap || !boardSlot) return;
    var phone = !window.matchMedia || window.matchMedia('(max-width: 859px)').matches;
    if (!phone || boardWrap.hidden) {
      boardWrap.style.width = '';
      return;
    }
    var w = boardSlot.clientWidth;
    var h = boardSlot.clientHeight;
    if (!w || !h) return;
    var size = Math.floor(Math.min(w, h));
    if (size > w) size = w;
    if (size < 120) size = Math.min(w, 120);
    boardWrap.style.width = size + 'px';
  }

  function layout() {
    fitBoard();
    if (!game) return;
    var w = board.clientWidth;
    if (!w) return;
    var n = game.size;
    gap = Math.max(6, Math.round(w * 0.021));
    cellSize = (w - gap * (n + 1)) / n;
    board.style.setProperty('--gap', gap + 'px');
    board.style.setProperty('--n', String(n));
    board.style.setProperty('--cell', cellSize + 'px');

    tilesEl.classList.add('noanim');
    tileMap.forEach(function (rec) { placeEl(rec.el, rec.r, rec.c); });
    ghosts.forEach(function (g) { placeEl(g.el, g.r, g.c); });
    void tilesEl.offsetWidth;
    tilesEl.classList.remove('noanim');
  }

  function placeEl(el, r, c) {
    var x = gap + c * (cellSize + gap);
    var y = gap + r * (cellSize + gap);
    el.style.width = cellSize + 'px';
    el.style.height = cellSize + 'px';
    el.style.transform = 'translate3d(' + x + 'px,' + y + 'px,0)';
  }

  function paintTile(el, value) {
    var a = ART.ART[value];
    if (!a) return;
    el.style.setProperty('--c1', a.c1);
    el.style.setProperty('--c2', a.c2);
    el.style.setProperty('--c3', a.c3);
  }

  function tileHTML(value) {
    return '<div class="tile-inner"><div class="face">' + ART.face(value) + '</div>' +
      '<span class="num">' + value + '</span></div>';
  }

  /* 타일 클래스: 값 + 이번 수에서의 연출 상태 */
  function classFor(rec) {
    return 'tile v-' + rec.value +
      (rec.isNew ? ' new' : '') +
      (rec.isPop ? ' pop' : '') +
      (rec.isMerging ? ' merging' : '');
  }

  function refreshClass(rec) {
    rec.el.className = classFor(rec);
  }

  function createTile(tile, isNew) {
    var el = document.createElement('div');
    var rec = {
      el: el, r: tile.r, c: tile.c, value: tile.value,
      isNew: !!isNew, isPop: false, isMerging: false
    };
    el.dataset.id = String(tile.id);
    el.className = classFor(rec);
    paintTile(el, tile.value);
    el.innerHTML = tileHTML(tile.value);
    tileMap.set(tile.id, rec);
    tilesEl.appendChild(el);
    placeEl(el, tile.r, tile.c);
    discover(tile.value, true);
    return rec;
  }

  function setTileValue(rec, value) {
    rec.value = value;
    paintTile(rec.el, value);
    var face = rec.el.querySelector('.face');
    var num = rec.el.querySelector('.num');
    if (face) face.innerHTML = ART.face(value);
    if (num) num.textContent = value;
  }

  function removeGhosts() {
    while (ghosts.length) {
      var g = ghosts.pop();
      if (g.el.parentNode) g.el.parentNode.removeChild(g.el);
    }
  }

  /* 이동 연출 없이 현재 상태 그대로 다시 그린다 (시작·되돌리기·새 게임) */
  function rebuildTiles() {
    if (settleTimer) { clearTimeout(settleTimer); settleTimer = null; }
    pendingLand = null;
    removeGhosts();
    tilesEl.innerHTML = '';
    tileMap.clear();
    game.tiles.forEach(function (t) { createTile(t, false); });
  }

  function renderGrid() {
    var n = game.size;
    var html = '';
    for (var i = 0; i < n * n; i++) html += '<div class="cell"></div>';
    gridEl.innerHTML = html;
    board.style.setProperty('--n', String(n));
  }

  /* ── 점수 ─────────────────────────────────────────────── */
  function updateScore(animate) {
    scoreEl.textContent = String(game.score);
    bestEl.textContent = String(best[game.size]);
    if (animate) {
      scoreBox.classList.remove('bump');
      void scoreBox.offsetWidth;
      scoreBox.classList.add('bump');
    }
  }

  function updateMoves() {
    movesEl.textContent = String(game.moves);
  }

  function updateBestLabel() {
    bestEl.textContent = String(best[game.size] || 0);
  }

  function checkBest() {
    if (game.score > (best[game.size] || 0)) {
      best[game.size] = game.score;
      lsSet(KEY.best(game.size), best[game.size]);
    }
  }

  /* ── 도감 ─────────────────────────────────────────────── */
  function discover(value, silent) {
    if (!value || !ART.ART[value] || dex[value]) return false;
    dex[value] = true;
    lsSet(KEY.dex(value), '1');
    renderDex(value);
    return true;
  }

  function renderDex(highlight) {
    var html = '';
    var count = 0;
    ORDER.forEach(function (v) {
      var a = ART.ART[v];
      var got = !!dex[v];
      if (got) count++;
      html += '<div class="chip' + (got ? '' : ' locked') + (v === highlight ? ' on' : '') + '">' +
        '<div class="mini" style="--c1:' + a.c1 + ';--c2:' + a.c2 + ';--c3:' + a.c3 + '">' +
        ART.face(v) + (got ? '' : '<span class="q">?</span>') +
        '</div>' +
        '<div class="lbl">' + (got ? a.name : '???') + '</div>' +
        '</div>';
    });
    dexListEl.innerHTML = html;
    dexCountEl.textContent = count + ' / ' + ORDER.length;
  }

  var dexFlashTimer = null;

  function dexFlash(text) {
    dexCountEl.textContent = text;
    dexCountEl.classList.add('flash');
    clearTimeout(dexFlashTimer);
    dexFlashTimer = setTimeout(function () {
      dexCountEl.classList.remove('flash');
      var count = ORDER.filter(function (v) { return !!dex[v]; }).length;
      dexCountEl.textContent = count + ' / ' + ORDER.length;
    }, 1700);
  }

  function toast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toastEl.classList.remove('show'); }, 1700);
  }

  /* ── 판 ───────────────────────────────────────────────── */
  function newGame(size) {
    size = (size === 5 || size === 4) ? size : (game ? game.size : 4);
    game = C.createState(size);
    history = [];
    hideSheet();
    lsSet(KEY.size, size);
    syncMode(size);
    layout();
    renderGrid();
    rebuildTiles();
    updateScore(false);
    updateMoves();
    updateBestLabel();
    updateUndo();
    saveGame();
  }

  /* 한 번의 이동: state 는 곧바로 확정하고, 화면은 100ms 미끄러짐 뒤 착지한다. */
  function move(dir) {
    if (!game || sheetMode || inputLocked) return;
    settle();                 // 직전 이동의 착지 처리가 남아 있으면 지금 끝낸다
    if (sheetMode) return;    // 그 처리에서 승리·게임오버 시트가 떴으면 멈춘다

    var before = C.snapshot(game);
    var res = C.applyMove(game, dir);
    if (!res.moved) { bump(); return; }

    history.push(before);
    if (history.length > 30) history.shift();
    updateUndo();

    slideInto(res);
    sfx('slide');

    updateScore(res.gained > 0);
    updateMoves();
    checkBest();
    saveGame();

    pendingLand = res;
    settleTimer = setTimeout(land, SLIDE_MS);
  }

  /* 미끄러짐 시작: 모든 타일을 previousPosition 에서 목적지로 옮긴다. */
  function slideInto(res) {
    var i;

    /* 지난 수의 연출 클래스 정리 (남아 있으면 애니메이션이 다시 돌아 보인다) */
    tileMap.forEach(function (rec) {
      if (rec.isNew || rec.isPop) {
        rec.isNew = false;
        rec.isPop = false;
        refreshClass(rec);
      }
    });

    /* 합체 결과 타일은 미끄러지는 동안 보이지 않는다 → 착지 때 팝 */
    for (i = 0; i < game.tiles.length; i++) {
      var t = game.tiles[i];
      if (!t.mergedFrom) continue;
      var mrec = tileMap.get(t.id);
      if (!mrec) continue;
      mrec.isMerging = true;
      refreshClass(mrec);
    }

    /* 흡수되는 타일 → 유령: 목적지까지 함께 미끄러졌다가 착지 때 사라진다 */
    for (i = 0; i < res.merges.length; i++) {
      var m = res.merges[i];
      var arec = tileMap.get(m.absorbedId);
      if (!arec) continue;
      tileMap.delete(m.absorbedId);
      arec.el.classList.add('ghost');
      ghosts.push({ el: arec.el, r: m.r, c: m.c });
      if (arec.r !== m.r || arec.c !== m.c) {
        arec.r = m.r;
        arec.c = m.c;
        placeEl(arec.el, m.r, m.c);
      }
    }

    /* 새 타일: 착지 뒤에 톡 나타난다 (CSS 지연 100ms) */
    if (res.spawned) createTile(res.spawned, true);

    /* 살아남은 타일 이동 */
    for (i = 0; i < res.slides.length; i++) {
      var s = res.slides[i];
      var rec = tileMap.get(s.id);
      if (!rec) continue;
      if (rec.r === s.to.r && rec.c === s.to.c) continue;
      rec.r = s.to.r;
      rec.c = s.to.c;
      placeEl(rec.el, s.to.r, s.to.c);
    }
  }

  /* 착지(100ms): 유령을 지우고 합체 결과를 팝시키며 소리·도감·시트를 처리한다. */
  function land() {
    if (settleTimer) { clearTimeout(settleTimer); settleTimer = null; }
    var res = pendingLand;
    pendingLand = null;
    if (!res) return;

    removeGhosts();

    var evolved = 0;
    for (var i = 0; i < res.merges.length; i++) {
      var m = res.merges[i];
      var rec = tileMap.get(m.id);
      if (!rec) continue;
      rec.isMerging = false;
      rec.isPop = true;
      setTileValue(rec, m.value);
      refreshClass(rec);           // v-<새 값> + pop → scale(0)→1.2→1
      if (discover(m.value)) evolved = Math.max(evolved, m.value);
    }

    if (res.merges.length) {
      if (evolved) {
        sfx('evolve');
        dexFlash('새 동물! ' + ART.name(evolved));
      } else {
        mergeSfx(res.merges);
      }
    }

    updateBestLabel();
    saveGame();

    if (res.won) {
      if (duelMode) toast('🦄 유니콘 달성!');
      else showWin();
    } else if (game.over) {
      if (duelMode) inputLocked = true;
      else showGameOver();
    }

    if (duelMode && typeof duelHook === 'function') {
      duelHook({ score: game.score, best: C.maxValue(game), over: game.over });
    }
  }

  /* 합체음: 합쳐진 동물이 클수록 음을 조금씩 올려 연달아 합칠수록 신나게 */
  function mergeSfx(merges) {
    var list = merges.slice().sort(function (a, b) { return a.value - b.value; });
    list.slice(0, 3).forEach(function (m, k) {
      var step = Math.max(0, Math.round(Math.log(m.value / 4) / Math.LN2));  // 4:0, 8:1, 16:2 …
      var rate = Math.min(1.34, 1 + step * 0.052 + k * 0.03);
      var jitter = 0.985 + Math.random() * 0.03;
      setTimeout(function () { sfx('merge', rate * jitter); }, k * 55);
    });
  }

  function settle() {
    if (settleTimer) { clearTimeout(settleTimer); settleTimer = null; }
    if (pendingLand) land();
  }

  function bump() {
    boardWrap.classList.remove('shake');
    void boardWrap.offsetWidth;
    boardWrap.classList.add('shake');
  }

  function undo() {
    if (!game || !history.length) {
      bump();
      return;
    }
    settle();                 // 진행 중이던 연출을 먼저 마무리
    var snap = history.pop();
    C.restore(game, snap);
    hideSheet();
    layout();
    renderGrid();
    rebuildTiles();
    updateScore(false);
    updateMoves();
    updateBestLabel();
    updateUndo();
    saveGame();
  }

  function updateUndo() {
    btnUndo.disabled = !history.length;
  }

  /* ── 처음부터 다시 (실수 방지 2단계) ─────────────────────
   * 플레이 화면의 리셋 버튼은 이 하나뿐이다. 결과·게임오버 안내창의
   * 버튼도 같은 restartNow() 로 이어져 이름과 동작이 하나로 맞는다. */
  var restartArmed = false;
  var restartTimer = null;

  function restartLabel(armed) {
    btnRestart.innerHTML = '<span class="rb-ico" aria-hidden="true">🔄</span> ' +
      (armed ? '한 번 더!' : '처음부터');
  }

  function armRestart() {
    restartArmed = true;
    btnRestart.classList.add('armed');
    restartLabel(true);
    clearTimeout(restartTimer);
    restartTimer = setTimeout(disarmRestart, 3400);
  }

  function disarmRestart() {
    restartArmed = false;
    btnRestart.classList.remove('armed');
    restartLabel(false);
  }

  function restartNow() {
    if (duelMode) return;
    disarmRestart();
    settle();
    hideSheet();
    newGame(game.size);
    toast('처음부터 다시 시작! 🐣');
  }

  function onRestart() {
    if (duelMode) return;
    if (!restartArmed) { armRestart(); return; }
    restartNow();
  }

  /* ── 대전 모드 ────────────────────────────────────────── */
  function renderAll() {
    layout();
    renderGrid();
    rebuildTiles();
    updateScore(false);
    updateMoves();
    updateBestLabel();
    updateUndo();
  }

  function enterDuel() {
    if (duelMode) return;
    settle();
    hideSheet();
    disarmRestart();
    soloParked = { game: game, history: history };
    duelMode = true;
    duelCode = '';
    document.body.classList.add('duel-mode');
    game = C.createState(4);
    history = [];
    inputLocked = true;
    renderAll();
  }

  function exitDuel() {
    if (!duelMode) return;
    duelMode = false;
    duelCode = '';
    document.body.classList.remove('duel-mode');
    var park = soloParked;
    soloParked = null;
    var size = game ? game.size : 4;
    var back = (park && park.game) || loadSaved(size) || C.createState(size);
    game = back;
    history = (park && park.history) || [];
    inputLocked = false;
    hideSheet();
    renderAll();
  }

  /* 대전 판 시작: 같은 방의 저장된 판이 있으면 이어서(새로고침 대비) */
  function startDuelBoard(code, size) {
    duelCode = code || '';
    var saved = null;
    try {
      var raw = lsGet(KEY.duel, null);
      if (raw) {
        var obj = JSON.parse(raw);
        if (obj && obj.code === duelCode && obj.state) saved = C.deserialize(obj.state);
      }
    } catch (e) { saved = null; }
    game = (saved && saved.tiles.length) ? saved : C.createState(size === 5 ? 5 : 4);
    history = [];
    hideSheet();
    renderAll();
  }

  function clearDuelSave() {
    try { window.localStorage.removeItem(KEY.duel); } catch (e) {}
  }

  /* ── 시트(안내창) ─────────────────────────────────────── */
  function showSheet(opts) {
    sheetMode = opts.mode || 'custom';
    var html = '<div class="sheet">';
    if (opts.value && ART.ART[opts.value]) {
      var a = ART.ART[opts.value];
      html += '<div class="big" style="--c1:' + a.c1 + ';--c2:' + a.c2 + ';--c3:' + a.c3 + '">' +
        ART.face(opts.value) + '</div>';
    }
    html += '<h3>' + opts.title + '</h3>';
    if (opts.nums) {
      html += '<div class="nums">';
      opts.nums.forEach(function (n) {
        html += '<div><span>' + n.k + '</span><b>' + n.v + '</b></div>';
      });
      html += '</div>';
    }
    if (opts.text) html += '<p>' + opts.text + '</p>';
    html += '<div class="btns">';
    opts.buttons.forEach(function (b, i) {
      html += '<button type="button" class="act ' + (b.kind || '') + '" data-i="' + i + '">' + b.label + '</button>';
    });
    html += '</div></div>';

    overlay.innerHTML = html;
    overlay.hidden = false;
    Array.prototype.forEach.call(overlay.querySelectorAll('button'), function (btn) {
      btn.addEventListener('click', function () {
        var b = opts.buttons[Number(btn.dataset.i)];
        if (b && b.onClick) b.onClick();
      });
    });
  }

  function hideSheet() {
    overlay.hidden = true;
    overlay.innerHTML = '';
    sheetMode = null;
  }

  function showWin() {
    sfx('win');
    showSheet({
      mode: 'win',
      value: 2048,
      title: '🎉 유니콘 탄생!',
      text: '2048을 완성했어요! 계속해서 <b>황금 용</b>에 도전해 볼까요?',
      buttons: [
        { label: '계속하기', kind: 'primary', onClick: function () { game.keepGoing = true; hideSheet(); saveGame(); } },
        { label: '🔄 처음부터', onClick: restartNow }
      ]
    });
  }

  function showGameOver() {
    var mx = C.maxValue(game);
    showSheet({
      mode: 'gameover',
      value: mx || 2,
      title: '더는 못 움직여요!',
      nums: [{ k: '점수', v: game.score }, { k: '최고', v: best[game.size] }],
      text: '한 번 되돌리거나, 처음부터 다시 도전해 보세요.',
      buttons: (history.length ? [
        { label: '되돌리기', onClick: function () { hideSheet(); undo(); } }
      ] : []).concat([
        { label: '🔄 처음부터', kind: 'primary', onClick: restartNow }
      ])
    });
  }

  function askNewGame(size) {
    if (duelMode) return;
    if (!game) { newGame(size); return; }
    if (!history.length && game.moves === 0) { newGame(size); return; }
    showSheet({
      mode: 'confirm',
      title: '새로 시작할까요?',
      text: '지금 점수와 판이 사라져요.',
      buttons: [
        { label: '취소', onClick: hideSheet },
        { label: '🔄 처음부터', kind: 'primary', onClick: function () { hideSheet(); newGame(size); } }
      ]
    });
  }

  /* ── 저장/불러오기 ────────────────────────────────────── */
  function saveGame() {
    if (!game) return;
    if (duelMode) {
      if (!duelCode) return;
      try { lsSet(KEY.duel, JSON.stringify({ code: duelCode, state: C.serialize(game) })); } catch (e) {}
      return;
    }
    try { lsSet(KEY.save, JSON.stringify(C.serialize(game))); } catch (e) {}
  }

  function loadSaved(size) {
    try {
      var raw = lsGet(KEY.save, null);
      if (!raw) return null;
      var obj = JSON.parse(raw);
      if (!obj || obj.size !== size) return null;
      var st = C.deserialize(obj);
      if (!st || !st.tiles.length) return null;
      return st;
    } catch (e) { return null; }
  }

  /* ── 모드 ─────────────────────────────────────────────── */
  function syncMode(size) {
    modeBtns.forEach(function (b) {
      var on = Number(b.dataset.size) === size;
      b.classList.toggle('on', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }

  /* ── 입력 ─────────────────────────────────────────────── */
  var swipeStart = null;

  function onTouchStart(e) {
    if (e.touches.length !== 1) { swipeStart = null; return; }
    var t = e.touches[0];
    swipeStart = { x: t.clientX, y: t.clientY, at: Date.now() };
    unlockAudio();
  }

  function onTouchMove(e) {
    if (swipeStart && e.cancelable) e.preventDefault();
  }

  function onTouchEnd(e) {
    if (!swipeStart) return;
    var t = e.changedTouches && e.changedTouches[0];
    if (!t) { swipeStart = null; return; }
    var dx = t.clientX - swipeStart.x;
    var dy = t.clientY - swipeStart.y;
    swipeStart = null;
    var ax = Math.abs(dx), ay = Math.abs(dy);
    if (Math.max(ax, ay) < 20) return;
    if (ax > ay) move(dx > 0 ? 'right' : 'left');
    else move(dy > 0 ? 'down' : 'up');
  }

  var KEYMAP = {
    ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down',
    a: 'left', d: 'right', w: 'up', s: 'down',
    A: 'left', D: 'right', W: 'up', S: 'down'
  };

  function onKeyDown(e) {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    // 코드 입력란 등에 글자를 치는 중이면 게임 키로 가로채지 않는다
    var t = e.target;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
    var dir = KEYMAP[e.key];
    if (dir) {
      e.preventDefault();
      unlockAudio();
      move(dir);
      return;
    }
    if (e.key === 'z' || e.key === 'Z' || e.key === 'Backspace') {
      e.preventDefault();
      if (!sheetMode) undo();
    } else if (e.key === 'n' || e.key === 'N') {
      if (!sheetMode) onRestart();
    } else if (e.key === 'Escape' && sheetMode === 'confirm') {
      hideSheet();
    }
  }

  function bindInput() {
    board.addEventListener('touchstart', onTouchStart, { passive: true });
    board.addEventListener('touchmove', onTouchMove, { passive: false });
    board.addEventListener('touchend', onTouchEnd, { passive: true });
    board.addEventListener('touchcancel', function () { swipeStart = null; }, { passive: true });

    window.addEventListener('keydown', onKeyDown);

    Array.prototype.forEach.call(document.querySelectorAll('.pad button[data-dir]'), function (b) {
      b.addEventListener('click', function () {
        unlockAudio();
        move(b.dataset.dir);
      });
    });

    btnBgm.addEventListener('click', function () { unlockAudio(); setBgm(!bgmOn); });
    btnSfx.addEventListener('click', function () {
      if (!audioUnlocked) unlockAudio();
      setSfx(!sfxOn);
      if (sfxOn) setTimeout(function () { sfx('merge', 1.06); }, 30);
    });
    btnUndo.addEventListener('click', function () { if (!sheetMode) undo(); });
    btnRestart.addEventListener('click', function () { if (!sheetMode) onRestart(); });

    modeBtns.forEach(function (b) {
      b.addEventListener('click', function () {
        var size = Number(b.dataset.size);
        if (size === game.size) return;
        if (!sheetMode) askNewGame(size);
      });
    });

    document.addEventListener('visibilitychange', function () {
      if (!bgmEl) return;
      if (document.hidden) {
        bgmEl.pause();
        saveGame();
      } else if (bgmOn && audioUnlocked) {
        var p = bgmEl.play();
        if (p && p.catch) p.catch(function () {});
      }
    });

    window.addEventListener('resize', function () { layout(); });
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () { layout(); });
      ro.observe(board);
      var roSlot = new ResizeObserver(function () { fitBoard(); });
      if (boardSlot) roSlot.observe(boardSlot);
    }
    window.addEventListener('orientationchange', function () { setTimeout(layout, 120); });

    // 첫 터치에서 소리 열기 (아이폰 정책)
    document.addEventListener('pointerdown', unlockAudio, { passive: true });
    document.addEventListener('keydown', unlockAudio);
  }

  /* ── 시작 ─────────────────────────────────────────────── */
  function init() {
    bgmOn = lsGet(KEY.bgm, '1') !== '0';
    sfxOn = lsGet(KEY.sfx, '1') !== '0';
    best[4] = Number(lsGet(KEY.best(4), '0')) || 0;
    best[5] = Number(lsGet(KEY.best(5), '0')) || 0;
    ORDER.forEach(function (v) {
      if (lsGet(KEY.dex(v), '') === '1') dex[v] = true;
    });

    var size = Number(lsGet(KEY.size, '4')) === 5 ? 5 : 4;
    game = loadSaved(size) || C.createState(size);

    initAudio();
    setBgm(bgmOn);
    setSfx(sfxOn);

    syncMode(game.size);
    layout();
    renderGrid();
    rebuildTiles();
    renderDex(0);
    updateScore(false);
    updateMoves();
    updateBestLabel();
    updateUndo();
    bindInput();

    if (!game.over && game.moves === 0 && !game.tiles.some(function (t) { return t.value > 4; })) {
      setTimeout(function () {
        if (!sheetMode && game.moves === 0) toast('화면을 밀어서 같은 동물을 합쳐 보세요!');
      }, 900);
    }

    if (game.over) {
      setTimeout(showGameOver, 320);
    } else if (game.won && !game.keepGoing) {
      setTimeout(showWin, 320);
    }
  }

  /* ── duel.js 가 쓰는 게임 조작 훅 ─────────────────────── */
  window.__animalGame = {
    enterDuel: enterDuel,
    exitDuel: exitDuel,
    startDuelBoard: startDuelBoard,
    clearDuelSave: clearDuelSave,
    fit: fitBoard,
    lock: function (on) { inputLocked = !!on; },
    progress: function () {
      return { score: game.score, best: C.maxValue(game), moves: game.moves, over: game.over };
    },
    toast: toast,
    sfx: sfx,
    unlockAudio: unlockAudio,
    set onProgress(fn) { duelHook = typeof fn === 'function' ? fn : null; }
  };

  /* ── 테스트용 API ─────────────────────────────────────── */
  window.__animal2048 = {
    state: function () {
      return {
        size: game.size,
        score: game.score,
        moves: game.moves,
        best: best[game.size],
        over: game.over,
        won: game.won,
        tiles: game.tiles.map(function (t) { return { r: t.r, c: t.c, value: t.value, id: t.id }; }),
        dex: Object.keys(dex).map(Number).sort(function (a, b) { return a - b; }),
        domTiles: tileMap.size,
        ghosts: ghosts.length,
        animating: !!pendingLand,
        sheet: sheetMode
      };
    },
    /* 화면 타일과 게임 상태가 어긋나지 않았는지 확인하기 위한 정보 */
    tileNodes: function () {
      var out = [];
      tileMap.forEach(function (rec, id) {
        var inner = rec.el.querySelector('.tile-inner');
        var expX = gap + rec.c * (cellSize + gap);
        var expY = gap + rec.r * (cellSize + gap);
        out.push({
          id: id,
          r: rec.r,
          c: rec.c,
          value: rec.value,
          cls: rec.el.className,
          tf: window.getComputedStyle(rec.el).transform,
          inner: inner ? window.getComputedStyle(inner).transform : '',
          innerOpacity: inner ? window.getComputedStyle(inner).opacity : '',
          ex: Math.round(expX * 100) / 100,
          ey: Math.round(expY * 100) / 100
        });
      });
      return out;
    },
    ghostCount: function () { return document.querySelectorAll('#tiles .tile.ghost').length; },
    geometry: function () { return { gap: gap, cell: cellSize }; },
    fit: fitBoard,
    move: move,
    undo: undo,
    newGame: newGame,
    land: land,
    mode: function () { return duelMode ? 'duel' : 'solo'; },
    locked: function () { return inputLocked; },
    restart: onRestart,
    armRestart: armRestart,
    duelCode: function () { return duelCode; },
    setBoard: function (rows, score) {
      var size = rows.length;
      hideSheet();
      game = {
        size: size, tiles: [], score: score || 0, moves: 0,
        won: false, over: false, keepGoing: false
      };
      history = [];
      rows.forEach(function (row, r) {
        row.forEach(function (v, c) {
          if (v) {
            var t = C.makeTile(r, c, v);
            game.tiles.push(t);
            discover(v, true);
          }
        });
      });
      syncMode(size);
      layout();
      renderGrid();
      rebuildTiles();
      updateScore(false);
      updateMoves();
      updateBestLabel();
      updateUndo();
      saveGame();
    },
    audio: function () {
      return {
        bgmOn: bgmOn, sfxOn: sfxOn, unlocked: audioUnlocked,
        bgm: bgmEl ? { paused: bgmEl.paused, currentTime: bgmEl.currentTime, ready: bgmEl.readyState } : null
      };
    },
    /** 효과음이 실제로 재생됐는지 확인하기 위한 계수 */
    counters: function () { return sfxCount; },
    /** 마지막 효과음의 실제 재생 상태 (재생 시작/속도/실패) */
    lastSfx: function () { return lastSfx; }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
