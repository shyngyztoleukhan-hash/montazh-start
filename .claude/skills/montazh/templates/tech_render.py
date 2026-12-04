import sys, subprocess, wave, time
sys.path.insert(0, '.')
import numpy as np
import reel
from PIL import Image
OUT = sys.argv[1]
words, chunks = reel.setup()
W_, T = reel.W_, reel.T
SR = 48000
N = int(round(reel.DUR * reel.FPS))

# ---------- голос ----------
parts, lab = [], []
for i, (a, b) in enumerate(reel.SEGS):
    d = b - a
    parts.append("[0:a]atrim=%.3f:%.3f,asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st=%.3f:d=0.03[a%d]" % (a, b, d - 0.03, i))
    lab.append("[a%d]" % i)
fc = ";".join(parts) + ";" + "".join(lab) + "concat=n=%d:v=0:a=1,highpass=f=70,afftdn=nf=-32:nr=10,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[ao]" % len(lab)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", reel.SRC, "-filter_complex", fc, "-map", "[ao]", "-ac", "1", "-ar", "48000",
                "-c:a", "pcm_s16le", "voice.wav"], check=True)
with wave.open("voice.wav") as w:
    voice = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
L = int(reel.DUR * SR) + SR
mix = np.zeros(L, np.float32); mix[:len(voice)] = voice[:L]

# ---------- SFX (синтез, тихо) ----------
rng = np.random.default_rng(1)
def env(n, a=0.003, dec=0.05):
    t = np.arange(n) / SR
    return np.minimum(t / a, 1) * np.exp(-t / dec)
def tick():
    n = int(0.09 * SR); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 2200 * t) * 0.6 + np.sin(2 * np.pi * 3300 * t) * 0.3) * env(n, 0.001, 0.018)
def pop():
    n = int(0.14 * SR); t = np.arange(n) / SR
    f = 700 * np.exp(-t * 12) + 220
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.002, 0.05)
def whoosh(d=0.4):
    n = int(d * SR); x = rng.standard_normal(n)
    k = np.linspace(0.02, 0.25, n); y = np.zeros(n); lp = 0
    for i in range(n):
        lp += k[i] * (x[i] - lp); y[i] = lp
    e = np.sin(np.pi * np.arange(n) / n) ** 2
    return y / (np.abs(y).max() + 1e-9) * e
def scratch():
    n = int(0.22 * SR); x = rng.standard_normal(n)
    y = np.diff(x, prepend=0) * 0.5
    return y / np.abs(y).max() * env(n, 0.01, 0.07)
def boom():
    n = int(0.5 * SR); t = np.arange(n) / SR
    f = 120 * np.exp(-t * 6) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.003, 0.16)
ev = [(0.08, boom(), 0.30), (0.08, whoosh(0.35), 0.10),
      (T["pip_in"] - 0.05, whoosh(), 0.10), (T["full_back"] - 0.05, whoosh(), 0.10), (T["cta_in"] - 0.05, whoosh(), 0.10)]
for ts in (W_["pauzy"], W_["subt"], W_["post"] + 0.15):
    ev.append((ts + 0.12, tick(), 0.16))
for tx in (W_["syomki"] + 0.2, W_["opazd"] + 0.3, W_["gorit"] + 0.15):
    ev.append((tx, scratch(), 0.08))
for ts in (W_["sotni"], W_["montazher"], W_["zapusk"]):
    ev.append((ts, tick(), 0.08))
ev += [(W_["montazh1"] - 0.05, pop(), 0.22), (W_["uroki"] - 0.1, pop(), 0.14), (W_["price"] - 0.05, pop(), 0.24),
       (W_["price"] - 0.05, boom(), 0.18)]
for ts, snd, g in ev:
    i = int(ts * SR); mix[i:i + len(snd)] += snd[:L - i] * g
mix = np.clip(mix[:int(reel.DUR * SR)], -0.98, 0.98)
with wave.open("mix.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())

import json as _j
m = subprocess.run(["ffmpeg", "-hide_banner", "-i", "mix.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True).stderr
m = _j.loads(m[m.rindex("{"):m.rindex("}") + 1])
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "mix.wav", "-af",
                "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true,aresample=48000"
                % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"]),
                "-ar", "48000", "-c:a", "pcm_s16le", "mixn.wav"], check=True)
# ---------- видео ----------
vp, vl = [], []
for i, (a, b) in enumerate(reel.SEGS):
    vp.append("[0:v]trim=%.4f:%.4f,setpts=PTS-STARTPTS[v%d]" % (a, b, i)); vl.append("[v%d]" % i)
vfc = ";".join(vp) + ";" + "".join(vl) + "concat=n=%d:v=1:a=0,fps=30,%s[vo]" % (len(vl), reel.VF_HDR)
dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", reel.SRC, "-filter_complex", vfc, "-map", "[vo]",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", "30",
                        "-i", "-", "-i", "mixn.wav", "-map", "0:v", "-map", "1:a",
                        "-vf", "scale=out_color_matrix=bt709:in_range=full:out_range=tv,format=yuv420p",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-profile:v", "high",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", "%.3f" % reel.DUR,
                        "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
FS = 1080 * 1920 * 3
last = None; t0 = time.time()
for i in range(N):
    buf = dec.stdout.read(FS)
    if len(buf) == FS:
        last = Image.frombytes("RGB", (1080, 1920), buf)
    im = reel.compose(last, i / reel.FPS, chunks)
    enc.stdin.write(im.tobytes())
    if i % 90 == 0:
        print("кадр %d/%d  %.0f с" % (i, N, time.time() - t0), flush=True)
enc.stdin.close(); enc.wait(); dec.kill()
print("ГОТОВО", OUT)
