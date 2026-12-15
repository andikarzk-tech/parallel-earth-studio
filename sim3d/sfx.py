"""Procedural sound design for the gravity clip: calm ambience, whoomp + rising whoosh when gravity goes,
eerie floating hum and wind, then a huge impact with debris clatter when everything lands."""
import numpy as np, wave, sys
SR = 44100
dur, t_off, t_back = float(sys.argv[2]), 1.0, 5.6
n = int(SR * dur); t = np.arange(n) / SR
rng = np.random.default_rng(3)
def lp(x, a):  # one-pole low-pass, a in (0,1): smaller = darker
    y = np.empty_like(x); acc = 0.0
    for i in range(len(x)):
        acc += a * (x[i] - acc); y[i] = acc
    return y
def env(t0, a, d):  # attack/decay envelope starting at t0
    x = t - t0; return np.where(x < 0, 0, np.where(x < a, x / a, np.exp(-(x - a) / d)))
out = np.zeros(n)
noise = rng.standard_normal(n)
wind = lp(noise, 0.02)
out += wind * 0.25 * (0.4 + 0.6 * np.clip((t - t_off) / 3, 0, 1)) * (t < t_back + 0.3)        # wind swells while floating
birds = np.zeros(n)
for k in range(5):
    s0 = 0.1 + k * 0.17; m = (t > s0) & (t < s0 + 0.08)
    birds[m] = np.sin(2 * np.pi * (3200 + 900 * np.sin(2 * np.pi * 30 * (t[m] - s0))) * t[m]) * 0.06
out += birds * (t < t_off)
f = 110 * np.exp(-np.clip(t - t_off, 0, 9) * 1.8) + 35                                        # whoomp: falling sine sweep
out += np.sin(2 * np.pi * np.cumsum(f) / SR) * env(t_off, 0.02, 0.6) * 0.9
whoosh = lp(noise * np.clip((t - t_off) / 0.8, 0, 1), 0.08) * env(t_off, 0.6, 0.9) * 0.6
out += whoosh
hum = (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.5 * t + 0.3 * np.sin(2 * np.pi * 0.5 * t))) * 0.12
out += hum * np.clip((t - t_off - 0.3) / 1, 0, 1) * (t < t_back)
out += np.sin(2 * np.pi * (60 * np.exp(-np.clip(t - t_back, 0, 9) * 3) + 28) * t) * env(t_back, 0.005, 0.5) * 1.2   # impact thud
out += lp(noise, 0.25) * env(t_back, 0.003, 0.25) * 1.0                                         # crash
for k in range(60):                                                                             # debris clatter
    s0 = t_back + 0.05 + rng.random() * 1.2; i0 = int(s0 * SR); L = int(0.03 * SR)
    if i0 + L < n: out[i0:i0 + L] += rng.standard_normal(L) * np.exp(-np.arange(L) / (L / 5)) * (0.25 + rng.random() * 0.3)
out /= np.max(np.abs(out)) * 1.05
pcm = (out * 32767).astype(np.int16)
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
