"""Procedural sound design for one 3D clip, per event (no samples, no copyright).
usage: sfx.py out.wav dur event p0 p1 [seed]
p0/p1: event progress at clip start/end (0 calm, 0.15 event starts, >0.92 aftermath), same as kit.js."""
import sys, wave
import numpy as np

SR = 44100
out_path, dur, event = sys.argv[1], float(sys.argv[2]), sys.argv[3]
p0, p1 = float(sys.argv[4]), float(sys.argv[5])
rng = np.random.default_rng(int(sys.argv[6]) if len(sys.argv) > 6 else 3)
n = int(SR * dur)
t = np.arange(n) / SR
p = p0 + (p1 - p0) * t / max(dur, 1e-3)
ON, OFF = 0.15, 0.92
noise = rng.standard_normal(n)


def lp(x, cutoff):
    """FFT low-pass (fast enough for a few seconds of audio)."""
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / (1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def hp(x, cutoff):
    return x - lp(x, cutoff)


def at(p_mark):
    """seconds into the clip where progress crosses p_mark (None if not in this clip)"""
    if p1 == p0 or not (min(p0, p1) <= p_mark <= max(p0, p1)):
        return None
    return (p_mark - p0) / (p1 - p0) * dur


def env(t0, a, d):
    x = t - t0
    return np.where(x < 0, 0, np.where(x < a, x / max(a, 1e-4), np.exp(-(x - a) / d)))


def boom(t0, f0=70, f1=30, d=0.9, amp=1.0):
    f = f1 + (f0 - f1) * np.exp(-np.clip(t - t0, 0, 99) * 4)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(t0, 0.005, d) * amp + lp(noise, 900) * env(t0, 0.002, d * 0.35) * amp * 0.8


def clicks(t0, t1, count, length=0.03, amp=0.3):
    y = np.zeros(n)
    for _ in range(count):
        s0 = t0 + rng.random() * (t1 - t0)
        i0, L = int(s0 * SR), int(length * SR)
        if 0 <= i0 and i0 + L < n:
            y[i0:i0 + L] += rng.standard_normal(L) * np.exp(-np.arange(L) / (L / 5)) * amp * (0.5 + rng.random())
    return y


k_on = np.clip((p - ON) / 0.2, 0, 1)          # event intensity ramp
calm = (p < ON).astype(float)
y = np.zeros(n)
# shared ambience: soft air + a few birds while calm
y += lp(noise, 400) * 0.08
for k in range(4):
    s0 = 0.15 + k * 0.23
    m = (t > s0) & (t < s0 + 0.08) & (p < ON)
    y[m] += np.sin(2 * np.pi * (3200 + 900 * np.sin(2 * np.pi * 30 * (t[m] - s0))) * t[m]) * 0.05
start, after = at(ON), at(OFF)

if event == 'gravity':
    if start is not None:
        y += boom(start, 110, 35, 0.8, 0.9)
    y += lp(noise, 600) * 0.3 * k_on * (p < OFF)
    y += (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.5 * t)) * 0.12 * k_on * (p < OFF)
    if after is not None:
        y += boom(after, 60, 28, 0.6, 1.3) + clicks(after + 0.05, after + 1.3, 60)
elif event == 'vanish':
    for _ in range(int(25 * max(0, min(p1, 0.7) - max(p0, ON)) / 0.55) + (1 if start is not None else 0)):
        s0 = rng.random() * dur
        if p[min(n - 1, int(s0 * SR))] > ON:
            y += np.sin(2 * np.pi * (900 + 1400 * np.exp(-np.clip(t - s0, 0, 9) * 30)) * t) * env(s0, 0.003, 0.08) * 0.35
    y += np.sin(2 * np.pi * 220 * t + 3 * np.sin(2 * np.pi * 0.3 * t)) * 0.06 * k_on
elif event == 'flood':
    y += (lp(noise, 300) * (1 - k_on) + lp(noise, 1800) * k_on) * 0.6 * k_on + clicks(0, dur, int(40 * dur * k_on.mean()), 0.02, 0.15)
elif event == 'quake':
    y += lp(noise, 90) * 3.0 * k_on * (p < OFF + 0.05) + boom(start, 50, 25, 1.5, 0.8) * (start is not None)
    y += clicks(0, dur, int(25 * dur * k_on.mean()), 0.05, 0.4)
elif event == 'meteor':
    for i in range(9):
        tm = at(ON + 0.04 + i * (0.7 / 9))
        if tm is not None:
            y += hp(lp(noise, 2500), 300) * env(max(0, tm - 0.6), 0.6, 0.05) * 0.4 + boom(tm + 0.35, 80, 30, 1.0, 1.2) + clicks(tm + 0.4, tm + 1.2, 25)
    y += lp(noise, 200) * 0.3 * k_on
elif event == 'darkness':
    y += (np.sin(2 * np.pi * 40 * t) + 0.6 * np.sin(2 * np.pi * 61 * t)) * 0.18 * k_on + lp(noise, 250) * 0.2 * k_on
    if start is not None:
        y += np.sin(2 * np.pi * np.cumsum(300 * np.exp(-np.clip(t - start, 0, 9) * 2) + 40) / SR) * env(start, 0.01, 1.2) * 0.6
elif event == 'freeze':
    y += hp(lp(noise, 3000), 800) * 0.15 * k_on + clicks(0, dur, int(30 * dur * k_on.mean()), 0.015, 0.35) + lp(noise, 500) * 0.25 * k_on
elif event == 'heat':
    y += lp(noise, 180) * 0.8 * k_on + clicks(0, dur, int(60 * dur * k_on.mean()), 0.01, 0.25)
elif event == 'storm':
    y += hp(lp(noise, 6000), 1500) * 0.35 * k_on + lp(noise, 300) * 0.5 * k_on
    for tm in np.arange(0, dur, 2.3 / 0.9):
        if p[min(n - 1, int(tm * SR))] > ON + 0.05:
            y += boom(tm + 0.05, 45, 25, 1.8, 1.0) + hp(noise, 2000) * env(tm, 0.002, 0.15) * 0.5
elif event == 'moon':
    y += (np.sin(2 * np.pi * (35 + 10 * k_on) * t) + 0.5 * np.sin(2 * np.pi * 52 * t)) * 0.22 * k_on + lp(noise, 120) * 0.6 * np.clip((p - 0.6) * 3, 0, 1)
elif event == 'giant':
    for tm in np.arange(0.3, dur, 0.66):
        if p[min(n - 1, int(tm * SR))] > ON + 0.1:
            y += boom(tm, 60, 30, 0.4, 0.7 * k_on[min(n - 1, int(tm * SR))])
elif event == 'shrink':
    if start is not None:
        f = 900 * np.exp(-np.clip(t - start, 0, 9) * 1.5) + 120
        y += np.sin(2 * np.pi * np.cumsum(f) / SR) * env(start, 0.05, 1.5) * 0.25
    y += lp(noise, 2000) * 0.1 * k_on

y = y / (np.max(np.abs(y)) + 1e-9) * 0.9
fade = np.minimum(1, np.minimum(t / 0.05, (dur - t) / 0.05))
pcm = (y * fade * 32767).astype(np.int16)
with wave.open(out_path, 'wb') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
