#!/usr/bin/env python3
"""동물 진화 2048 — BGM·효과음 합성기.

외부 음원 없이 numpy 로 오리지널 사운드를 만들고 ffmpeg 로 mp3 로 인코딩한다.

  sounds/bgm.mp3    112 BPM · 8마디(17.14초) · 이음매 없이 반복되는 루프
  sounds/slide.mp3  타일이 미끄러질 때 (부드러운 스와시)
  sounds/merge.mp3  같은 동물이 합쳐질 때 (귀여운 뽁)
  sounds/evolve.mp3 새 동물이 도감에 등록될 때 (반짝이는 아르페지오)
  sounds/win.mp3    2048 유니콘 탄생 (팡파레)
  sounds/tick.mp3   대전 3·2·1 카운트다운 (짧은 톡)
  sounds/alert.mp3  대전 중 상대가 더 높은 동물을 만들었을 때 (두 음 알림)

사용법: python3 tools/generate_sounds.py
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import wave

import numpy as np

SR = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sounds")
rng = np.random.default_rng(2048)


# ----------------------------------------------------------------- utilities
def midi(n: float) -> float:
    """MIDI 노트 번호 → Hz."""
    return 440.0 * 2 ** ((n - 69) / 12)


def stereo(buf_l: np.ndarray, buf_r: np.ndarray) -> np.ndarray:
    return np.stack([buf_l, buf_r], axis=1)


def write_mp3(samples: np.ndarray, name: str, bitrate: str = "160k") -> None:
    """float (-1..1) 배열을 mp3 로 저장. samples: (n,) 또는 (n,2)."""
    os.makedirs(OUT, exist_ok=True)
    data = np.asarray(samples, dtype=np.float64)
    channels = 1 if data.ndim == 1 else data.shape[1]
    pcm = np.clip(data, -1.0, 1.0).astype("<f4").tobytes()
    with tempfile.TemporaryDirectory() as tmp:
        raw_path = os.path.join(tmp, "in.f32")
        with open(raw_path, "wb") as f:
            f.write(pcm)
        mp3_path = os.path.join(OUT, name)
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "f32le", "-ar", str(SR), "-ac", str(channels),
                "-i", raw_path,
                "-codec:a", "libmp3lame", "-b:a", bitrate,
                "-ar", str(SR),
                mp3_path,
            ],
            check=True,
        )
    size = os.path.getsize(mp3_path) / 1024
    print(f"  ✔ sounds/{name}  ({size:.1f} KB)")


def attack(x: np.ndarray, a: float = 0.004) -> np.ndarray:
    n = max(1, int(a * SR))
    env = np.ones(len(x))
    env[:n] = np.linspace(0, 1, n) ** 0.6
    return x * env


def smooth_noise(n: int, k: int = 8) -> np.ndarray:
    """부드러운 노이즈(로우패스) — 셰이커/숨소리용."""
    raw = rng.standard_normal(n)
    kernel = np.hanning(k)
    kernel /= kernel.sum()
    return np.convolve(raw, kernel, mode="same")


def bright_noise(n: int) -> np.ndarray:
    """하이패스 성향의 노이즈 (한 번 더 미분해 더 밝게)."""
    raw = rng.standard_normal(n)
    hp = raw - smooth_noise(n, 24)
    return hp - np.concatenate([[hp[0]], hp[:-1]]) * 0.5


# ------------------------------------------------------------- instruments
def music_box(freq: float, dur: float, bright: float = 0.55) -> np.ndarray:
    """오르골/마림바: 배음이 빠르게 사라지는 맑은 소리."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = (
        np.sin(2 * np.pi * freq * t) * np.exp(-t * 4.2)
        + 0.42 * bright * np.sin(2 * np.pi * freq * 2.01 * t) * np.exp(-t * 9.0)
        + 0.18 * bright * np.sin(2 * np.pi * freq * 3.03 * t) * np.exp(-t * 14.0)
        + 0.07 * bright * np.sin(2 * np.pi * freq * 4.98 * t) * np.exp(-t * 20.0)
    )
    # 아주 살짝 비브라토 (오르골의 흔들림)
    vib = 1 + 0.0015 * np.sin(2 * np.pi * 5.5 * t)
    return attack(sig * vib, 0.003)


def soft_pluck(freq: float, dur: float, decay: float = 6.0) -> np.ndarray:
    """우쿨렐레/통기타 느낌의 둥근 플럭."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = (
        np.sin(2 * np.pi * freq * t)
        + 0.34 * np.sin(2 * np.pi * freq * 2 * t)
        + 0.14 * np.sin(2 * np.pi * freq * 3 * t)
        + 0.05 * np.sin(2 * np.pi * freq * 4 * t)
    ) * np.exp(-t * decay)
    # 픽 소리
    pick = bright_noise(n) * np.exp(-t * 90) * 0.05
    return attack(sig * 0.9 + pick, 0.002)


def triangle_bass(freq: float, dur: float) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    tri = 2 * np.abs(2 * ((freq * t) % 1.0) - 1) - 1
    sig = (tri * 0.85 + np.sin(2 * np.pi * freq * t) * 0.35) * np.exp(-t * 3.4)
    return attack(sig, 0.004)


def shaker(dur: float = 0.07, tone: float = 1.0) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = bright_noise(n) * np.exp(-t * (55 * tone))
    return attack(sig, 0.001)


def kick(dur: float = 0.16) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 118 * np.exp(-t * 26) + 46
    phase = 2 * np.pi * np.cumsum(f) / SR
    sig = np.sin(phase) * np.exp(-t * 15)
    click = bright_noise(n) * np.exp(-t * 220) * 0.15
    return attack(sig + click, 0.001)


def rim(dur: float = 0.09) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = (
        np.sin(2 * np.pi * 1750 * t) * 0.5
        + np.sin(2 * np.pi * 2600 * t) * 0.25
        + bright_noise(n) * 0.35
    ) * np.exp(-t * 45)
    return attack(sig, 0.001)


# --------------------------------------------------------------------- BGM
BPM = 112
BEAT = 60.0 / BPM
BAR = 4 * BEAT
BARS = 8
LOOP = BAR * BARS                      # 17.142857초
N = int(round(LOOP * SR))              # 정확히 한 루프 길이의 샘플 수
EIGHTH = BEAT / 2

# 코드 진행: C - G - Am - F - C - G - F - G  (밝고 귀여운 I-V-vi-IV 계열)
CHORDS = [
    ("C", [60, 64, 67], 48, 43),   # (이름, 3화음, 베이스근음, 베이스 2옥타브)
    ("G", [59, 62, 67], 43, 38),
    ("Am", [57, 60, 64], 45, 40),
    ("F", [57, 60, 65], 41, 36),
    ("C", [60, 64, 67], 48, 43),
    ("G", [59, 62, 67], 43, 38),
    ("F", [57, 60, 65], 41, 36),
    ("G", [59, 62, 67], 43, 38),
]

# 8분음표 격자의 멜로디 (0 = 쉼표)
MELODY = [
    [76, 79, 84, 79, 76, 74, 76, 79],   # C
    [74, 79, 83, 79, 74, 76, 74, 71],   # G
    [81, 84, 88, 84, 81, 79, 81, 84],   # Am
    [81, 77, 84, 81, 77, 79, 81, 0],    # F
    [76, 79, 84, 88, 86, 84, 79, 76],   # C
    [74, 79, 83, 86, 83, 79, 77, 74],   # G
    [77, 81, 84, 81, 79, 77, 76, 74],   # F
    [71, 74, 79, 83, 86, 83, 79, 74],   # G
]


def high_shelf(x: np.ndarray, fc: float, gain_db: float) -> np.ndarray:
    """루프 경계를 보존하는 원형(circular) 하이셸프."""
    n = len(x)
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    h = 1.0 + (10 ** (gain_db / 20) - 1) * (f / (f + fc)) ** 2
    return np.fft.irfft(spec * h, n)


def add_wrapped(buf: np.ndarray, start: int, sig: np.ndarray, gain: float = 1.0) -> None:
    """루프 경계를 넘는 꼬리를 앞머리로 감아 붙인다(이음매 없음)."""
    idx = (start + np.arange(len(sig))) % len(buf)
    np.add.at(buf, idx, sig * gain)


def build_bgm() -> np.ndarray:
    lead_l = np.zeros(N)
    lead_r = np.zeros(N)
    harm_l = np.zeros(N)
    harm_r = np.zeros(N)
    bass = np.zeros(N)
    perc_l = np.zeros(N)
    perc_r = np.zeros(N)

    for bar in range(BARS):
        name, chord, root, root_lo = CHORDS[bar]
        bar_start = bar * BAR

        # --- 멜로디 (오르골) -------------------------------------------
        for i, note in enumerate(MELODY[bar]):
            if not note:
                continue
            start = bar_start + i * EIGHTH
            dur = EIGHTH * (1.9 if i % 4 == 0 else 1.35)
            vel = 0.95 if i % 4 == 0 else (0.78 if i % 2 == 0 else 0.66)
            sig = music_box(midi(note), dur, bright=0.55)
            add_wrapped(lead_l, int(start * SR), sig, 0.155 * vel * 0.85)
            add_wrapped(lead_r, int(start * SR), sig, 0.155 * vel)
            # 한 옥타브 위의 작은 반짝임
            hi = music_box(midi(note + 12), dur * 0.55, bright=1.0)
            add_wrapped(lead_l, int(start * SR), hi, 0.040 * vel)
            add_wrapped(lead_r, int(start * SR), hi, 0.050 * vel)

        # --- 화음 스트럼 (우쿨렐레) ------------------------------------
        for beat in (0.0, 1.5, 2.0, 3.5):
            start = bar_start + beat * BEAT
            for k, note in enumerate(chord):
                d = 0.010 * k
                sig = soft_pluck(midi(note + 12), 0.62, decay=5.2)
                add_wrapped(harm_l, int((start + d) * SR), sig, 0.070)
                add_wrapped(harm_r, int((start + d) * SR), sig, 0.058)

        # --- 베이스 -----------------------------------------------------
        for beat in (0.0, 2.0):
            add_wrapped(bass, int((bar_start + beat * BEAT) * SR), triangle_bass(midi(root), 0.55), 0.20)
        # 3박 반 째의 통통 튀는 옥타브
        add_wrapped(bass, int((bar_start + 3.5 * BEAT) * SR), triangle_bass(midi(root_lo + 12), 0.24), 0.13)

        # --- 퍼커션 -----------------------------------------------------
        for i in range(8):
            start = bar_start + i * EIGHTH
            tone = 1.0 if i % 2 == 0 else 0.75
            add_wrapped(perc_l, int(start * SR), shaker(0.07, tone), 0.062 if i % 2 else 0.085)
            add_wrapped(perc_r, int(start * SR), shaker(0.07, tone), 0.078 if i % 2 else 0.055)
        for beat in (0.0, 2.0):
            add_wrapped(perc_l, int((bar_start + beat * BEAT) * SR), kick(), 0.13)
            add_wrapped(perc_r, int((bar_start + beat * BEAT) * SR), kick(), 0.13)
        for beat in (1.0, 3.0):
            add_wrapped(perc_l, int((bar_start + beat * BEAT) * SR), rim(), 0.045)
            add_wrapped(perc_r, int((bar_start + beat * BEAT) * SR), rim(), 0.045)

    # --- 마지막 마디 끝의 반짝이 (다음 루프 첫 마디로 이어짐) -----------
    sparkle_notes = [84, 88, 91, 96]
    for i, note in enumerate(sparkle_notes):
        start = 7 * BAR + 3.0 * BEAT + i * (BEAT / 4)
        sig = music_box(midi(note), 0.9, bright=0.8)
        add_wrapped(lead_l, int(start * SR), sig, 0.055)
        add_wrapped(lead_r, int(start * SR), sig, 0.070)

    # --- 살짝의 공간감 (짧은 지연) --------------------------------------
    delay = int(0.1875 * SR)  # 3/16 박
    lead_l = lead_l + 0.22 * np.roll(lead_r, delay)
    lead_r = lead_r + 0.22 * np.roll(lead_l, -delay)

    left = lead_l + harm_l + bass * 0.86 + perc_l
    right = lead_r + harm_r + bass * 0.86 + perc_r

    # 고역을 살짝 올려 오르골의 반짝임을 살린다 (루프가 유지되도록 FFT 로 처리)
    left = high_shelf(left, 2400, 3.2)
    right = high_shelf(right, 2400, 3.2)

    # 전체 레벨 정리 + 부드러운 리미팅
    peak = max(np.abs(left).max(), np.abs(right).max())
    gain = 0.80 / max(peak, 1e-9)
    left *= gain
    right *= gain
    left = np.tanh(left * 1.15) / 1.15
    right = np.tanh(right * 1.15) / 1.15

    # 루프 이음매 다듬기: 아주 짧은 크로스페이드(양 끝을 서로 섞음)
    xf = int(0.010 * SR)
    tail_l, tail_r = left[-xf:].copy(), right[-xf:].copy()
    fade = np.linspace(0, 1, xf)
    left[:xf] = left[:xf] * fade + tail_l * (1 - fade)
    right[:xf] = right[:xf] * fade + tail_r * (1 - fade)

    return stereo(left, right)


# --------------------------------------------------------------------- SFX
def sfx_slide() -> np.ndarray:
    """부드러운 미끄러짐: 아래로 살짝 내려가는 숨소리."""
    dur = 0.13
    n = int(dur * SR)
    t = np.arange(n) / SR
    base = bright_noise(n) * 0.6 + smooth_noise(n, 30) * 0.4
    # 주파수 느낌을 내려면 짧은 지연을 섞는다
    mod = base + 0.35 * np.roll(base, int(0.006 * SR))
    env = np.exp(-t * 26) * np.minimum(1, t / 0.006)
    sig = mod * env
    # 살짝 낮은 '톡'을 더해 타일 느낌
    sig += 0.25 * np.sin(2 * np.pi * 320 * t) * np.exp(-t * 40)
    return stereo(sig * 0.55, np.roll(sig, 12) * 0.5)


def sfx_merge() -> np.ndarray:
    """합체: 반짝이는 실로폰 화음 팝 + 올라가는 차임 (신나게!)

    "뽁" 하는 몸통 + 도-미-솔-도 종소리 화음 + G-A-C-E 상승 차임 + 별가루.
    app.js 가 합쳐진 동물이 클수록 playbackRate 를 올려 재생하므로,
    같은 소리도 단계가 올라갈수록 점점 높고 신나게 들린다.
    """
    total = 0.52
    n = int(total * SR)
    left = np.zeros(n)
    right = np.zeros(n)

    def put(sig: np.ndarray, start: float, gl: float, gr: float) -> None:
        i = int(start * SR)
        if i >= n:
            return
        m = min(n, i + len(sig))
        left[i:m] += sig[: m - i] * gl
        right[i:m] += sig[: m - i] * gr

    # 1) 몸통 — 살짝 올라가는 짧고 쫀득한 '뽁' ---------------------------------
    body_dur = 0.12
    bn = int(body_dur * SR)
    bt = np.arange(bn) / SR
    f = 320.0 * (640.0 / 320.0) ** ((bt / body_dur) ** 0.8)
    phase = 2 * np.pi * np.cumsum(f) / SR
    body = (
        np.sin(phase) * np.exp(-bt * 23)
        + 0.40 * np.sin(2.02 * phase) * np.exp(-bt * 30)
        + 0.15 * np.sin(3.01 * phase) * np.exp(-bt * 42)
    )
    put(attack(body, 0.002), 0.0, 0.62, 0.60)

    # 터지는 순간의 짧은 클릭 (아주 살짝 둥글게)
    cn = int(0.030 * SR)
    click = (bright_noise(cn) * 0.55 + smooth_noise(cn, 5) * 0.45) * np.exp(-np.arange(cn) / SR * 115)
    put(attack(click, 0.0015), 0.0, 0.12, 0.11)

    # 2) 반짝 화음 — 도-미-솔-도 (위 음이 아주 살짝 늦게, 반짝) -----------------
    for i, note in enumerate((84, 88, 91, 96)):
        start = 0.004 + i * 0.011
        put(music_box(midi(note), 0.44, bright=1.0), start, 0.21 - i * 0.022, 0.18 - i * 0.016)
        put(music_box(midi(note + 12), 0.22, bright=1.0), start, 0.062, 0.070)

    # 3) 올라가는 차임 — G6 A6 C7 E7 (신나는 상승) ----------------------------
    for i, note in enumerate((91, 93, 96, 100)):
        start = 0.052 + i * 0.040
        put(music_box(midi(note), 0.34, bright=0.95), start, 0.16, 0.14)
        put(music_box(midi(note + 12), 0.18, bright=1.0), start, 0.048, 0.058)

    # 4) 별가루 — 위에서 반짝반짝 흩어지는 고음 --------------------------------
    for i, start in enumerate((0.09, 0.13, 0.17, 0.22, 0.27, 0.32, 0.38, 0.44)):
        note = 100 + (i * 5) % 14
        sig = music_box(midi(note), 0.18, bright=1.0)
        put(sig, start, 0.055 + 0.02 * (i % 3), 0.075 + 0.015 * (i % 2))

    # 5) 살짝의 공간감 -------------------------------------------------------
    delay = int(0.017 * SR)
    left = left + 0.18 * np.roll(right, delay)
    right = right + 0.18 * np.roll(left, -delay)

    # 고역을 올려 종소리의 반짝임을 살린다
    left = high_shelf(left, 3600, 3.4)
    right = high_shelf(right, 3600, 3.4)

    # 끝이 뚝 끊기지 않게 짧은 페이드
    tail = int(0.05 * SR)
    fade = np.linspace(1, 0, tail) ** 1.5
    left[-tail:] *= fade
    right[-tail:] *= fade
    return stereo(left, right)


def sfx_evolve() -> np.ndarray:
    """새 동물 등장: 화려하게 올라가는 아르페지오 + 반짝이 폭죽 ------------------"""
    total = 1.25
    n = int(total * SR)
    left = np.zeros(n)
    right = np.zeros(n)

    def put(sig: np.ndarray, start: float, gl: float, gr: float) -> None:
        i = int(start * SR)
        if i >= n:
            return
        m = min(n, i + len(sig))
        left[i:m] += sig[: m - i] * gl
        right[i:m] += sig[: m - i] * gr

    # 올라가는 아르페지오 (도-미-솔-도-미-솔-도)
    arp = (72, 76, 79, 84, 88, 91, 96)
    for i, note in enumerate(arp):
        start = i * 0.072
        put(music_box(midi(note), 1.25 - start, bright=0.9), start, 0.26 - i * 0.012, 0.22 - i * 0.010)
        put(music_box(midi(note + 12), 0.5, bright=1.0), start, 0.070, 0.080)

    # 반짝이 폭죽: 위쪽으로 흩어지는 고음 종들
    rng2 = np.random.default_rng(7)
    for i in range(26):
        start = 0.10 + i * 0.036 + float(rng2.random() * 0.02)
        note = 96 + int(rng2.integers(0, 16))
        pan = 0.05 + 0.05 * float(rng2.random())
        sig = music_box(midi(note), 0.30, bright=1.0)
        put(sig, start, pan * 0.8, pan * 1.15)

    # 마지막을 장식하는 높은 반짝임 화음
    for k, note in enumerate((96, 100, 103, 108)):
        put(music_box(midi(note), 0.75, bright=1.0), 0.62 + 0.014 * k, 0.085, 0.10)

    # 살짝의 공간감 + 은은한 반짝임 잔향
    delay = int(0.021 * SR)
    left = left + 0.22 * np.roll(right, delay)
    right = right + 0.22 * np.roll(left, -delay)
    left = high_shelf(left, 3200, 3.6)
    right = high_shelf(right, 3200, 3.6)

    pad = bright_noise(n) * np.exp(-np.arange(n) / SR * 2.6) * 0.012
    left += pad
    right += np.roll(pad, 30)

    tail = int(0.14 * SR)
    fade = np.linspace(1, 0, tail) ** 1.4
    left[-tail:] *= fade
    right[-tail:] *= fade
    return stereo(left, right)


def sfx_win() -> np.ndarray:
    """팡파레: 도-미-솔-도 상승 + 밝은 마무리 화음."""
    total = 2.0
    n = int(total * SR)
    left = np.zeros(n)
    right = np.zeros(n)

    def put(sig: np.ndarray, start: float, gl: float, gr: float) -> None:
        i = int(start * SR)
        m = min(n, i + len(sig))
        left[i:m] += sig[: m - i] * gl
        right[i:m] += sig[: m - i] * gr

    seq = [(72, 0.00, 0.30), (76, 0.13, 0.30), (79, 0.26, 0.30), (84, 0.40, 0.85)]
    for note, start, dur in seq:
        put(music_box(midi(note), 0.5, 0.7), start, 0.30, 0.26)
        put(soft_pluck(midi(note + 12), 0.6, 4.5), start, 0.12, 0.14)

    # 마지막 화음 (C major add9)
    for k, note in enumerate([60, 64, 67, 72, 74]):
        put(music_box(midi(note), 1.5, 0.6), 0.62 + 0.012 * k, 0.20, 0.17)
        put(soft_pluck(midi(note + 12), 1.3, 2.6), 0.62 + 0.012 * k, 0.06, 0.07)

    # 반짝이는 별가루
    for i in range(18):
        start = 0.55 + i * 0.07
        f = midi(91 + (i * 3) % 12)
        put(music_box(f, 0.3, 1.0), start, 0.05, 0.065)

    # 부드러운 마무리 페이드
    fade = np.ones(n)
    tail = int(0.25 * SR)
    fade[-tail:] = np.linspace(1, 0, tail) ** 1.6
    return stereo(left * fade, right * fade)


def sfx_tick() -> np.ndarray:
    """카운트다운 3·2·1 — 나무뽕 소리 같은 짧고 또렷한 '톡'."""
    dur = 0.16
    n = int(dur * SR)
    t = np.arange(n) / SR
    body = (
        np.sin(2 * np.pi * 880 * t) * np.exp(-t * 42)
        + 0.35 * np.sin(2 * np.pi * 1760 * t) * np.exp(-t * 60)
        + 0.18 * np.sin(2 * np.pi * 2640 * t) * np.exp(-t * 80)
    )
    click = bright_noise(n) * np.exp(-t * 90) * 0.25
    sig = attack(body + click, 0.001)
    return stereo(sig * 0.62, np.roll(sig, 8) * 0.60)


def sfx_alert() -> np.ndarray:
    """상대가 더 높은 동물을 만들었을 때 — 가볍고 따뜻한 두 음 종소리."""
    total = 0.72
    n = int(total * SR)
    left = np.zeros(n)
    right = np.zeros(n)

    def put(sig: np.ndarray, start: float, gl: float, gr: float) -> None:
        i = int(start * SR)
        if i >= n:
            return
        m = min(n, i + len(sig))
        left[i:m] += sig[: m - i] * gl
        right[i:m] += sig[: m - i] * gr

    # 도 → 솔 (살짝 위로 올라가는 알림)
    put(music_box(midi(84), 0.55, bright=0.85), 0.0, 0.30, 0.26)
    put(music_box(midi(91), 0.62, bright=0.95), 0.135, 0.34, 0.30)
    put(music_box(midi(96), 0.30, bright=1.0), 0.135, 0.10, 0.12)

    # 잔잔한 잔향
    delay = int(0.016 * SR)
    left = left + 0.16 * np.roll(right, delay)
    right = right + 0.16 * np.roll(left, -delay)

    tail = int(0.12 * SR)
    fade = np.linspace(1, 0, tail) ** 1.5
    left[-tail:] *= fade
    right[-tail:] *= fade
    return stereo(left, right)


def normalize(x: np.ndarray, peak: float = 0.86) -> np.ndarray:
    m = np.abs(x).max()
    return x * (peak / max(m, 1e-9))


def main() -> None:
    print("🐾 동물 진화 2048 사운드 생성")
    write_mp3(normalize(build_bgm(), 0.60), "bgm.mp3", bitrate="160k")
    write_mp3(normalize(sfx_slide(), 0.46), "slide.mp3", bitrate="128k")
    write_mp3(normalize(sfx_merge(), 0.66), "merge.mp3", bitrate="160k")
    write_mp3(normalize(sfx_evolve(), 0.68), "evolve.mp3", bitrate="160k")
    write_mp3(normalize(sfx_win(), 0.62), "win.mp3", bitrate="128k")
    write_mp3(normalize(sfx_tick(), 0.58), "tick.mp3", bitrate="128k")
    write_mp3(normalize(sfx_alert(), 0.58), "alert.mp3", bitrate="128k")
    print(f"  → {OUT}")


if __name__ == "__main__":
    main()
