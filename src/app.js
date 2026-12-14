/* 동물 진화 2048 — 화면·조작·소리
 */
(function () {
  'use strict';

  var C = window.Animal2048;
  var ART = window.AnimalArt;
  var ORDER = ART.ORDER;

  /* ── 저장 ─────────────────────────────────────────────── */
  var KEY = {
    best: function (n) { return 'animal2048.best.' + n; },
    dex: function (v) { return 'animal2048.dex.' + v; },
    bgm: 'animal2048.bgm',
    sfx: 'animal2048.sfx',
    size: 'animal2048.size',
    save: 'animal2048.save'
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
  var btnNew = document.getElementById('btnNew');
  var modeBtns = Array.prototype.slice.call(document.querySelectorAll('.mode button'));

  /* ── 상태 ─────────────────────────────────────────────── */
  var game = null;
  var best = { 4: 0, 5: 0 };
  var dex = {};
  var history = [];
  var tileMap = new Map();
  var cellSize = 72;
  var gap = 8;
  var animTimer = null;
  var pendingMerges = [];
  var sheetMode = null;
  var pendingWin = false;
  var toastTimer = null;

  /* ── 소리 ─────────────────────────────────────────────── */
  var bgmEl = null;
  var pools = {};
  var poolIdx = { slide: 0, merge: 0, evolve: 0, win: 0 };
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

    ['slide', 'merge', 'evolve', 'win'].forEach(function (name) {
      var pool = [];
      for (var i = 0; i < 3; i++) {
        try {
          var a = new Audio('sounds/' + name + '.mp3');
          a.preload = 'auto';
          a.volume = name === 'slide' ? 0.42 : (name === 'win' ? 0.7 : 0.68);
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

  var sfxCount = { slide: 0, merge: 0, evolve: 0, win: 0 };

  function sfx(name) {
    if (!sfxOn || !audioUnlocked) return;
    if (sfxCount[name] !== undefined) sfxCount[name]++;
    var pool = pools[name];
    if (!pool || !pool.length) return;
    var a = pool[poolIdx[name]++ % pool.length];
    try {
      a.currentTime = 0;
      var p = a.play();
      if (p && p.catch) p.catch(function () {});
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
  function layout() {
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

  function createTile(tile, animate) {
    var el = document.createElement('div');
    el.className = 'tile v-' + tile.value + (animate ? ' spawn' : '');
    el.dataset.id = String(tile.id);
    paintTile(el, tile.value);
    el.innerHTML = tileHTML(tile.value);
    var rec = { el: el, r: tile.r, c: tile.c, value: tile.value };
    tileMap.set(tile.id, rec);
    tilesEl.appendChild(el);
    placeEl(el, tile.r, tile.c);
    discover(tile.value, true);
    return rec;
  }

  function setTileValue(rec, value) {
    rec.value = value;
    rec.el.className = 'tile v-' + value;
    paintTile(rec.el, value);
    var face = rec.el.querySelector('.face');
    var num = rec.el.querySelector('.num');
    if (face) face.innerHTML = ART.face(value);
    if (num) num.textContent = value;
  }

  function rebuildTiles() {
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
    if (animTimer) { clearTimeout(animTimer); animTimer = null; }
    pendingMerges = [];
    pendingWin = false;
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

  function move(dir) {
    if (!game || sheetMode) return;
    if (animTimer) finalize();
    if (sheetMode) return;   // 직전 이동이 승리·게임오버 시트를 띄웠으면 멈춘다
    var before = C.snapshot(game);
    var res = C.applyMove(game, dir);
    if (!res.moved) { bump(); return; }

    history.push(before);
    if (history.length > 30) history.shift();
    updateUndo();

    res.slides.forEach(function (s) {
      var rec = tileMap.get(s.id);
      if (!rec) return;
      rec.r = s.to.r;
      rec.c = s.to.c;
      placeEl(rec.el, s.to.r, s.to.c);
    });

    if (res.spawned) createTile(res.spawned, true);

    pendingMerges = res.merges;
    pendingWin = !!res.won;
    sfx('slide');

    updateScore(res.gained > 0);
    updateMoves();
    checkBest();

    animTimer = setTimeout(finalize, 130);
  }

  function finalize() {
    if (animTimer) { clearTimeout(animTimer); animTimer = null; }
    var merges = pendingMerges;
    pendingMerges = [];
    var evolved = 0;

    merges.forEach(function (m) {
      var dead = tileMap.get(m.absorbedId);
      if (dead) {
        var el = dead.el;
        el.classList.add('gone');
        tileMap.delete(m.absorbedId);
        setTimeout(function () {
          if (el.parentNode) el.parentNode.removeChild(el);
        }, 170);
      }
      var rec = tileMap.get(m.id);
      if (rec) {
        setTileValue(rec, m.value);
        rec.el.classList.remove('pop');
        void rec.el.offsetWidth;
        rec.el.classList.add('pop');
        if (discover(m.value)) evolved = m.value;
      }
    });

    if (merges.length) {
      if (evolved) {
        sfx('evolve');
        dexFlash('새 동물! ' + ART.name(evolved));
      } else {
        sfx('merge');
      }
    }

    updateBestLabel();
    saveGame();

    if (pendingWin) {
      pendingWin = false;
      showWin();
    } else if (game.over) {
      showGameOver();
    }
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
    if (animTimer) { clearTimeout(animTimer); animTimer = null; }
    pendingMerges = [];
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
        { label: '새 게임', onClick: function () { hideSheet(); newGame(game.size); } }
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
      text: '한 번 되돌리거나, 새 게임으로 다시 도전해 보세요.',
      buttons: (history.length ? [
        { label: '되돌리기', onClick: function () { hideSheet(); undo(); } }
      ] : []).concat([
        { label: '새 게임', kind: 'primary', onClick: function () { hideSheet(); newGame(game.size); } }
      ])
    });
  }

  function askNewGame(size) {
    if (!game) { newGame(size); return; }
    if (!history.length && game.moves === 0) { newGame(size); return; }
    showSheet({
      mode: 'confirm',
      title: '새로 시작할까요?',
      text: '지금 점수와 판이 사라져요.',
      buttons: [
        { label: '취소', onClick: hideSheet },
        { label: '새 게임', kind: 'primary', onClick: function () { hideSheet(); newGame(size); } }
      ]
    });
  }

  /* ── 저장/불러오기 ────────────────────────────────────── */
  function saveGame() {
    if (!game) return;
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
      if (!sheetMode) askNewGame(game.size);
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
      if (sfxOn) setTimeout(function () { sfx('merge'); }, 30);
    });
    btnUndo.addEventListener('click', function () { if (!sheetMode) undo(); });
    btnNew.addEventListener('click', function () { if (!sheetMode) askNewGame(game.size); });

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
        tiles: game.tiles.map(function (t) { return { r: t.r, c: t.c, value: t.value }; }),
        dex: Object.keys(dex).map(Number).sort(function (a, b) { return a - b; }),
        domTiles: tileMap.size,
        sheet: sheetMode
      };
    },
    move: move,
    undo: undo,
    newGame: newGame,
    setBoard: function (rows, score) {
      var size = rows.length;
      if (animTimer) { clearTimeout(animTimer); animTimer = null; }
      pendingMerges = [];
      pendingWin = false;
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
    counters: function () { return sfxCount; }
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
