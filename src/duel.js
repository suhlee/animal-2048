/* 동물 진화 2048 — ⚔️ 피클 대전 (두 사람 실시간 대전)
 *
 * 서버(app.py)가 방과 시작 시각을 들고 있고, 이 화면은
 *   · 방 만들기 / 코드로 참가 / 빠른 대전
 *   · 양쪽 준비 완료 → 서버가 정한 start_at 까지 3 → 2 → 1 → 출발! (양쪽 동시)
 *   · 대전 중 1.2초 폴링으로 내 최고 동물·점수를 올리고 상대 것을 받아 온다
 *   · 상대 최고 동물이 올라가면 알림 배너 + 알림음
 *   · 양쪽 다 끝나면 최고 동물 → 점수 → 먼저 만든 쪽 순서로 승패 카드
 * 을 맡는다. 혼자 하기 판은 app.js 가 그대로 들고 있고, 이 모듈은 그 판을 잠시 빌려 쓴다.
 */
(function () {
  'use strict';

  var ART = window.AnimalArt;
  var G = window.__animalGame;
  if (!ART || !G) return;

  var POLL_IDLE = 800;     // 로비·대기·준비
  var POLL_FAST = 450;     // 카운트다운
  var POLL_PLAY = 1200;    // 대전 중
  var REPORT_MIN_MS = 650; // 기록 올리기 최소 간격

  var S = {
    active: false,
    room: null,
    phase: 'lobby',        // lobby | waiting | countdown | playing | over
    board: 4,
    seats: 0,
    me: null,
    opp: null,
    result: null,
    startAt: 0,            // 이 기기 시계 기준 시작 시각
    cdShown: null,
    lastOppBest: 0,
    lastReportAt: 0,
    reportedBest: -1,
    reportedScore: -1,
    finishedSent: false,
    roundOpen: false,
    oppLeftNoted: false,
    pollTimer: null,
    cdTimer: null,
    busy: false,
    joinOpen: false       // '코드로 참가' 입력줄을 펼쳐 두었는지 (폴링이 닫지 않게)
  };

  var el = {};

  /* ── DOM ─────────────────────────────────────────────── */
  function grab() {
    el.tabSolo = document.getElementById('tabSolo');
    el.tabDuel = document.getElementById('tabDuel');
    el.boardWrap = document.getElementById('boardWrap');
    el.pad = document.querySelector('.pad');
    el.pane = document.getElementById('duelPane');
    el.lobby = document.getElementById('duelLobby');
    el.wait = document.getElementById('duelWait');
    el.note = document.getElementById('lobbyNote');
    el.quick = document.getElementById('btnQuick');
    el.make = document.getElementById('btnMake');
    el.joinToggle = document.getElementById('btnJoinToggle');
    el.joinRow = document.getElementById('joinRow');
    el.joinCode = document.getElementById('joinCode');
    el.join = document.getElementById('btnJoin');
    el.roomCode = document.getElementById('roomCode');
    el.waitNote = document.getElementById('waitNote');
    el.waitOppName = document.getElementById('waitOppName');
    el.ready = document.getElementById('btnReady');
    el.versus = document.getElementById('versus');
    el.myFace = document.getElementById('myFace');
    el.myAnimal = document.getElementById('myAnimal');
    el.myScore = document.getElementById('myDuelScore');
    el.oppCard = document.getElementById('oppCard');
    el.oppFace = document.getElementById('oppFace');
    el.oppAnimal = document.getElementById('oppAnimal');
    el.oppScore = document.getElementById('oppDuelScore');
    el.status = document.getElementById('duelStatus');
    el.countdown = document.getElementById('countdown');
    el.cdNum = document.getElementById('cdNum');
    el.cdTip = document.getElementById('cdTip');
    el.actions = document.getElementById('duelActions');
    el.forfeit = document.getElementById('btnForfeit');
    el.leave = document.getElementById('btnLeaveRoom');
    el.over = document.getElementById('duelOver');
    el.resFace = document.getElementById('resFace');
    el.resTitle = document.getElementById('resTitle');
    el.resMyBest = document.getElementById('resMyBest');
    el.resOppBest = document.getElementById('resOppBest');
    el.resMyScore = document.getElementById('resMyScore');
    el.resOppScore = document.getElementById('resOppScore');
    el.resRule = document.getElementById('resRule');
    el.rematch = document.getElementById('btnRematch');
    el.exitDuel = document.getElementById('btnExitDuel');
  }

  /* ── 서버 ─────────────────────────────────────────────── */
  function api(path, body) {
    var opt = { method: body === undefined ? 'GET' : 'POST', headers: {}, cache: 'no-store' };
    if (body !== undefined) {
      opt.headers['Content-Type'] = 'application/json';
      opt.body = JSON.stringify(body);
    }
    return fetch('api/' + path, opt).then(function (res) {
      return res.json().then(function (json) {
        if (!json || json.ok !== true) {
          var err = new Error((json && json.message) || '요청을 처리하지 못했어요.');
          err.code = json && json.code;
          throw err;
        }
        return json;
      }, function () {
        throw new Error('서버 응답을 읽지 못했어요.');
      });
    });
  }

  function note(text) {
    if (el.note) el.note.textContent = text;
  }

  var HINT_LOBBY = '상대도 이 미니앱을 열고 [빠른 대전]을 누르면 자동으로 만나요.';

  /* 코드 입력란에 커서가 있을 때는 포커스를 건드리지 않는다.
   * (아이폰은 포커스를 잃거나 입력란이 숨어지면 가상 키보드를 바로 닫는다) */
  function typingCode() {
    return !!(el.joinCode && document.activeElement === el.joinCode);
  }

  /* 폴링이 다시 그릴 때 쓰는 안내 문구 — 입력 중이면 그대로 둔다 */
  function idleNote(text) {
    if (!el.note || typingCode()) return;
    if (el.note.textContent !== text) el.note.textContent = text;
  }

  /* ── 폴링 ─────────────────────────────────────────────── */
  function schedule(ms) {
    clearTimeout(S.pollTimer);
    if (!S.active) return;
    S.pollTimer = setTimeout(poll, ms);
  }

  function poll() {
    if (!S.active || document.hidden) { schedule(POLL_IDLE); return; }
    api('duel').then(function (p) {
      apply(p);
    }).catch(function (err) {
      offline(err);
      if (S.room) schedule(POLL_PLAY * 2);   // 대전 중일 때만 계속 시도
    });
  }

  function offline(err) {
    if (!S.room) note('대전 서버에 연결할 수 없어요. 잠시 뒤 다시 시도할게요. (' + (err.message || '') + ')');
    if (el.ready) el.ready.disabled = true;
  }

  /* ── 상태 반영 ─────────────────────────────────────────── */
  function apply(p) {
    if (!S.active) return;
    if (!p || !p.room) {
      var was = S.phase;
      var hadRoom = !!S.room;
      S.room = null;
      S.phase = 'lobby';
      S.me = null; S.opp = null; S.result = null; S.startAt = 0; S.roundOpen = false;
      stopCountdown();
      if (hadRoom) G.clearDuelSave();
      if (was !== 'lobby' || hadRoom) {
        // 로비로 새로 돌아온 때만 화면을 다시 그린다
        S.joinOpen = false;
        showLobby();
        if (was === 'countdown' || was === 'playing') note('방이 정리됐어요. 다시 대전을 시작해 보세요.');
      } else {
        keepLobby();   // 이미 로비 — 폴링마다 DOM 을 갈아엎지 않는다
      }
      schedule(POLL_IDLE);
      return;
    }

    if (S.room !== p.room) {
      S.room = p.room;
      S.board = p.board || 4;
      S.lastOppBest = 0;
      S.reportedBest = -1;
      S.reportedScore = -1;
      S.finishedSent = false;
    }
    S.me = p.me;
    S.opp = p.opp;
    S.seats = p.seats || 0;
    S.result = p.result || null;

    if (p.phase === 'countdown' && p.start_in_ms !== null && p.start_in_ms !== undefined) {
      var want = Date.now() + Number(p.start_in_ms);
      if (!S.startAt || Math.abs(want - S.startAt) > 450) S.startAt = want;
    }

    enterPhase(p.phase);
    checkOpp();
    render();
    schedule(p.phase === 'playing' ? POLL_PLAY : (p.phase === 'countdown' ? POLL_FAST : POLL_IDLE));
  }

  function enterPhase(phase) {
    var prev = S.phase;
    if (phase === prev) return;
    S.phase = phase;

    if (phase === 'waiting') {
      stopCountdown();
      S.roundOpen = false;
      S.startAt = 0;
      S.finishedSent = false;
      S.lastOppBest = 0;
      S.oppLeftNoted = false;
      G.clearDuelSave();
      G.lock(true);
      el.over.hidden = true;
      el.versus.hidden = true;
      el.countdown.hidden = true;
      G.toast('다시 준비해 주세요!');
    } else if (phase === 'countdown') {
      S.roundOpen = true;
      S.finishedSent = false;
      S.reportedBest = -1;
      S.reportedScore = -1;
      S.oppLeftNoted = false;
      el.boardWrap.hidden = false;
      if (el.pad) el.pad.hidden = false;
      G.startDuelBoard(S.room, S.board);   // 이전 판이 있으면 이어서, 없으면 새 판
      G.lock(true);
      el.over.hidden = true;
      el.pane.hidden = true;
      el.wait.hidden = true;
      el.lobby.hidden = true;
      el.versus.hidden = false;
      el.actions.hidden = false;
      el.forfeit.hidden = true;
      el.leave.hidden = true;
      el.status.hidden = true;
      startCountdown();
    } else if (phase === 'playing') {
      stopCountdown();
      el.countdown.hidden = true;
      if (!S.roundOpen) {
        // 새로고침·화면 복귀 등으로 곧바로 진행 중을 만난 경우
        S.roundOpen = true;
        G.startDuelBoard(S.room, S.board);
      }
      el.versus.hidden = false;
      el.actions.hidden = false;
      el.forfeit.hidden = false;
      el.leave.hidden = true;
      el.over.hidden = true;
      el.boardWrap.hidden = false;
      if (el.pad) el.pad.hidden = false;
      if (!S.finishedSent) G.lock(false);
      S.lastOppBest = S.opp ? Number(S.opp.best) || 0 : 0;
      if (!S.finishedSent) sendProgress(false);
    } else if (phase === 'over') {
      stopCountdown();
      S.roundOpen = false;
      el.countdown.hidden = true;
      G.lock(true);
      el.forfeit.hidden = true;
      /* 결과 카드에 '다시 대전하기·나가기'가 있으니 아래 버튼줄은 감춘다 (나가기 중복 방지) */
      el.leave.hidden = true;
      el.actions.hidden = true;
      if (el.pad) el.pad.hidden = true;
      renderResult();
      G.fit();
    }
  }

  /* ── 카운트다운 ───────────────────────────────────────── */
  function startCountdown() {
    stopCountdown();
    S.cdShown = null;
    el.countdown.hidden = false;
    el.cdNum.className = 'cd-num';
    el.cdTip.textContent = '동시에 시작!';
    tick();
    S.cdTimer = setInterval(tick, 120);
  }

  function stopCountdown() {
    if (S.cdTimer) clearInterval(S.cdTimer);
    S.cdTimer = null;
  }

  function tick() {
    var left = S.startAt - Date.now();
    if (left <= 0) {
      if (S.cdShown !== 0) {
        S.cdShown = 0;
        el.cdNum.textContent = '출발!';
        el.cdNum.className = 'cd-num go';
        el.cdTip.textContent = '지금 시작!';
        G.sfx('evolve', 1);
        setTimeout(function () {
          if (S.cdShown !== 0) return;
          stopCountdown();
          el.countdown.hidden = true;
          if (S.phase === 'countdown') {
            S.phase = 'playing';
            el.forfeit.hidden = false;
            G.lock(false);
            S.lastOppBest = S.opp ? Number(S.opp.best) || 0 : 0;
            sendProgress(false);      // 시작 상태(병아리·토끼 0점)를 먼저 알린다
            schedule(200);
          }
          G.toast('같이 시작! 🐾');
        }, 430);
      }
      return;
    }
    var n = Math.min(3, Math.ceil(left / 1000));
    if (S.cdShown !== n) {
      S.cdShown = n;
      el.cdNum.textContent = String(n);
      el.cdNum.className = 'cd-num';
      void el.cdNum.offsetWidth;
      el.cdNum.classList.add('pop');
      G.sfx('tick', 1 + (3 - n) * 0.06);
    }
  }

  /* ── 화면 ─────────────────────────────────────────────── */
  function showLobby() {
    el.pane.hidden = false;
    el.lobby.hidden = false;
    el.wait.hidden = true;
    el.versus.hidden = true;
    el.countdown.hidden = true;
    el.actions.hidden = true;
    el.over.hidden = true;
    el.joinRow.hidden = !S.joinOpen;
    el.status.hidden = true;
    el.boardWrap.hidden = true;
    if (el.pad) el.pad.hidden = true;
    idleNote(HINT_LOBBY);
    G.lock(S.active);
    G.fit();
  }

  /* 폴링 응답이 방 없음일 때: 화면 그대로, 상태 문구만 필요하면 맞춘다 */
  function keepLobby() {
    if (!S.active) return;
    if (el.pane.hidden) el.pane.hidden = false;
    if (el.lobby.hidden) el.lobby.hidden = false;
    if (el.joinRow.hidden !== !S.joinOpen) el.joinRow.hidden = !S.joinOpen;
    idleNote(HINT_LOBBY);
  }

  function showWait() {
    el.pane.hidden = false;
    el.lobby.hidden = true;
    el.wait.hidden = false;
    el.versus.hidden = true;
    el.countdown.hidden = true;
    el.over.hidden = true;
    el.status.hidden = true;
    el.actions.hidden = false;
    el.forfeit.hidden = true;
    el.leave.hidden = false;
    el.boardWrap.hidden = true;
    if (el.pad) el.pad.hidden = true;
    G.lock(S.active);
    G.fit();
  }

  function hideDuelUi() {
    el.pane.hidden = true;
    el.versus.hidden = true;
    el.countdown.hidden = true;
    el.over.hidden = true;
    el.status.hidden = true;
    el.actions.hidden = true;
    el.boardWrap.hidden = false;
    if (el.pad) el.pad.hidden = false;
    stopCountdown();
    G.fit();
  }

  function render() {
    if (!S.room) return;
    if (S.phase === 'waiting') {
      showWait();
      el.roomCode.textContent = S.room;
      var here = !!S.opp && !S.opp.left;
      el.waitOppName.textContent = here ? (S.opp.present ? '접속 중' : '자리 비움') : '기다리는 중';
      el.ready.disabled = !here || S.busy;
      el.ready.textContent = S.me && S.me.ready ? '✓ 준비 완료 (누르면 취소)' : '✋ 준비 완료';
      el.ready.classList.toggle('ready-on', !!(S.me && S.me.ready));
      if (!here) {
        el.waitNote.textContent = '상대를 기다리는 중… 방 코드 ' + S.room + ' 를 알려 주세요.';
      } else if (S.me && S.me.ready) {
        el.waitNote.textContent = '상대가 준비를 누르면 바로 3·2·1로 시작해요!';
      } else if (S.opp && S.opp.ready) {
        el.waitNote.textContent = '상대는 준비 완료! 준비를 누르면 시작해요.';
      } else {
        el.waitNote.textContent = '둘 다 준비를 누르면 동시에 시작해요.';
      }
    }
    renderMine();
    renderOpp();
    renderStatus();
  }

  function animalOf(value) {
    return ART.ART[value] ? ART.ART[value] : null;
  }

  function paintFace(box, value) {
    var a = animalOf(value);
    if (!box) return;
    if (!a) { box.innerHTML = '<span class="vq">?</span>'; return; }
    box.style.setProperty('--c1', a.c1);
    box.style.setProperty('--c2', a.c2);
    box.style.setProperty('--c3', a.c3);
    box.innerHTML = ART.face(value);
  }

  function renderMine(info) {
    var p = info || G.progress();
    var a = animalOf(p.best);
    el.myAnimal.textContent = a ? a.name : '—';
    el.myScore.textContent = p.score + '점';
    paintFace(el.myFace, p.best || 2);
  }

  function renderOpp() {
    if (!S.opp) return;
    var v = Number(S.opp.best) || 0;
    var a = animalOf(v);
    el.oppAnimal.textContent = a ? a.name : (S.opp.left ? '나감' : '—');
    el.oppScore.textContent = (S.opp.score || 0) + '점';
    paintFace(el.oppFace, v || 2);
  }

  function renderStatus() {
    if (S.phase !== 'playing') { el.status.hidden = true; return; }
    if (S.me && S.me.finished) {
      el.status.hidden = false;
      el.status.textContent = S.opp && S.opp.left
        ? '내 기록 확정 · 상대가 나갔어요'
        : '내 기록 확정 · 상대 진행 중…';
      // 끝난 뒤에는 그만하기 대신 나가기를 보여 준다 (상대를 기다리지 않아도 되게)
      el.forfeit.hidden = true;
      el.leave.hidden = false;
    } else {
      el.status.hidden = true;
      el.forfeit.hidden = false;
      el.leave.hidden = true;
    }
  }

  function renderResult() {
    var r = S.result;
    if (!r) return;
    el.over.hidden = false;
    var champ = Math.max(r.my_best || 0, r.opp_best || 0);
    paintFace(el.resFace, champ || 2);
    el.resFace.classList.add('champ');
    el.resTitle.textContent = r.winner === 'me' ? '🏆 이겼어요!' : (r.winner === 'opp' ? '😅 아쉬워요' : '🤝 비겼어요');
    el.resMyBest.textContent = nameOf(r.my_best);
    el.resOppBest.textContent = nameOf(r.opp_best);
    el.resMyScore.textContent = String(r.my_score);
    el.resOppScore.textContent = String(r.opp_score);
    el.resRule.textContent = ruleText(r);
  }

  function nameOf(v) {
    var a = animalOf(v);
    return a ? a.name : String(v || 0);
  }

  function ruleText(r) {
    if (r.rule === 'score') return '같은 동물까지 갔지만 점수가 더 높은 쪽이 이겨요.';
    if (r.rule === 'first') return '동물도 점수도 같아서, 먼저 그 동물을 만든 쪽이 이겨요.';
    if (r.rule === 'draw') return '완벽하게 똑같아서 무승부예요.';
    return '더 높은 동물을 만든 사람이 이겨요.';
  }

  /* ── 진행 보고 / 상대 알림 ────────────────────────────── */
  function onProgress(info) {
    if (!S.active || S.phase !== 'playing') return;
    renderMine(info);
    if (info.over) { finishMatch(); return; }
    var now = Date.now();
    if (info.best > S.reportedBest ||
        (info.score !== S.reportedScore && now - S.lastReportAt > REPORT_MIN_MS)) {
      sendProgress(false);
    }
  }

  function sendProgress(finished) {
    if (!S.roundOpen && S.phase !== 'playing') return;
    var info = G.progress();
    S.reportedBest = info.best;
    S.reportedScore = info.score;
    S.lastReportAt = Date.now();
    api('duel/progress', { score: info.score, best: info.best, finished: finished ? 1 : 0 })
      .then(apply)
      .catch(function () { /* 다음 폴링이 따라잡는다 */ });
  }

  function finishMatch() {
    if (S.finishedSent) return;
    S.finishedSent = true;
    G.lock(true);
    var info = G.progress();
    S.reportedBest = info.best;
    S.reportedScore = info.score;
    el.status.hidden = false;
    el.status.textContent = '내 기록 확정 · 상대 진행 중…';
    api('duel/progress', { score: info.score, best: info.best, finished: 1 })
      .then(apply)
      .catch(function () { schedule(POLL_PLAY); });
  }

  function checkOpp() {
    if (!S.opp) return;
    if (S.opp.left && !S.oppLeftNoted) {
      S.oppLeftNoted = true;
      G.toast('상대가 나갔어요');
      el.status.hidden = false;
      el.status.textContent = '상대가 나갔어요 · 내 기록으로 마무리돼요';
    }
    var best = Number(S.opp.best) || 0;
    if (S.phase === 'playing' && best > S.lastOppBest && best >= 8) {
      var a = animalOf(best);
      if (a) {
        G.toast('상대가 ' + a.name + josa(a.name, '을', '를') + ' 만들었어요!');
        G.sfx('alert', best >= 512 ? 1.12 : 1);
        flashOpp();
      }
    }
    if (best > S.lastOppBest) S.lastOppBest = best;
  }

  function flashOpp() {
    if (!el.oppCard) return;
    el.oppCard.classList.remove('flash');
    void el.oppCard.offsetWidth;
    el.oppCard.classList.add('flash');
  }

  /* 받침 유무에 따라 조사를 고른다: 사자+를, 유니콘+을 */
  function josa(word, withJong, withoutJong) {
    var code = (word || '').charCodeAt((word || '').length - 1);
    if (!code) return withoutJong;
    if (code < 0xac00 || code > 0xd7a3) return withJong;
    return (code - 0xac00) % 28 > 0 ? withJong : withoutJong;
  }

  /* ── 모드 전환 ────────────────────────────────────────── */
  function setMode(mode) {
    var duel = mode === 'duel';
    el.tabDuel.classList.toggle('on', duel);
    el.tabSolo.classList.toggle('on', !duel);
    el.tabDuel.setAttribute('aria-selected', duel ? 'true' : 'false');
    el.tabSolo.setAttribute('aria-selected', duel ? 'false' : 'true');
    if (duel === S.active) return;
    S.active = duel;
    if (duel) {
      G.enterDuel();
      S.phase = 'lobby';
      showLobby();
      note('상대를 찾는 중…');
      poll();
    } else {
      clearTimeout(S.pollTimer);
      stopCountdown();
      S.phase = 'lobby';
      S.room = null;
      G.exitDuel();
      hideDuelUi();
    }
  }

  /* ── 버튼 ─────────────────────────────────────────────── */
  function call(path, body, okText) {
    if (S.busy) return;
    S.busy = true;
    setBusyUi();
    api(path, body).then(function (p) {
      S.busy = false;
      setBusyUi();
      if (okText) note(okText);
      apply(p);
    }).catch(function (err) {
      S.busy = false;
      setBusyUi();
      note(err.message || '요청을 처리하지 못했어요.');
      if (err.code === 'no_room' || err.code === 'not_seated') {
        S.room = null;
        showLobby();
      }
    });
  }

  function setBusyUi() {
    el.quick.disabled = S.busy;
    el.make.disabled = S.busy;
    el.join.disabled = S.busy;
    el.ready.disabled = S.busy || !(S.opp && !S.opp.left);
  }

  var forfeitArmed = false;
  var forfeitTimer = null;

  function bind() {
    el.tabSolo.addEventListener('click', function () { setMode('solo'); });
    el.tabDuel.addEventListener('click', function () { setMode('duel'); });

    el.quick.addEventListener('click', function () {
      G.unlockAudio();
      call('duel/quick', { board: 4 }, '상대를 찾고 있어요…');
    });

    el.make.addEventListener('click', function () {
      G.unlockAudio();
      call('duel/create', { board: 4 }, '방을 만들었어요. 코드를 상대에게 알려 주세요!');
    });

    el.joinToggle.addEventListener('click', function () {
      S.joinOpen = !S.joinOpen;
      el.joinRow.hidden = !S.joinOpen;
      if (S.joinOpen) {
        try { el.joinCode.focus({ preventScroll: true }); } catch (e) { el.joinCode.focus(); }
      }
    });

    el.join.addEventListener('click', function () {
      var code = (el.joinCode.value || '').trim().toUpperCase();
      if (!code) { note('방 코드를 입력해 주세요.'); el.joinCode.focus(); return; }
      G.unlockAudio();
      call('duel/join', { code: code }, '방에 들어갔어요!');
    });

    el.joinCode.addEventListener('keydown', function (ev) {
      if (ev.key === 'Enter') { el.join.click(); }
    });

    el.ready.addEventListener('click', function () {
      G.unlockAudio();
      var next = !(S.me && S.me.ready);
      call('duel/ready', { ready: next ? 1 : 0 }, next ? '준비 완료! 상대를 기다리는 중…' : '준비를 취소했어요.');
    });

    el.forfeit.addEventListener('click', function () {
      if (!forfeitArmed) {
        forfeitArmed = true;
        el.forfeit.textContent = '한 번 더 누르면 끝!';
        el.forfeit.classList.add('armed');
        clearTimeout(forfeitTimer);
        forfeitTimer = setTimeout(function () {
          forfeitArmed = false;
          el.forfeit.textContent = '🏳️ 그만하기';
          el.forfeit.classList.remove('armed');
        }, 3200);
        return;
      }
      forfeitArmed = false;
      el.forfeit.textContent = '🏳️ 그만하기';
      el.forfeit.classList.remove('armed');
      finishMatch();
    });

    el.leave.addEventListener('click', function () {
      call('duel/leave', {}, '방에서 나왔어요.');
    });

    el.rematch.addEventListener('click', function () {
      el.over.hidden = true;
      G.clearDuelSave();
      call('duel/rematch', {}, '다시 대전! 준비를 눌러 주세요.');
    });

    el.exitDuel.addEventListener('click', function () {
      el.over.hidden = true;
      call('duel/leave', {}, '방에서 나왔어요.');
    });

    document.addEventListener('visibilitychange', function () {
      if (document.hidden || !S.active) return;
      poll();
    });

    G.onProgress = onProgress;
  }

  function init() {
    grab();
    if (!el.tabDuel) return;
    bind();
    // 혼자 하기로 시작: 대전 화면은 감추고 판·사방향키는 그대로 보여 준다
    el.pane.hidden = true;
    el.boardWrap.hidden = false;
    if (el.pad) el.pad.hidden = false;
    G.fit();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  /* 테스트용 */
  window.__duel = {
    state: function () {
      return {
        active: S.active, room: S.room, phase: S.phase, seats: S.seats,
        me: S.me, opp: S.opp, result: S.result,
        startAt: S.startAt, cd: S.cdShown, finishedSent: S.finishedSent,
        joinOpen: S.joinOpen, joinCode: el.joinCode ? el.joinCode.value : null,
        focusId: document.activeElement ? document.activeElement.id : null
      };
    },
    setMode: setMode,
    poll: poll,
    countdownNumber: function () { return el.cdNum ? el.cdNum.textContent : null; }
  };
})();
