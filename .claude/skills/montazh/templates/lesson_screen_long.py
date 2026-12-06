#!/usr/bin/env python3
# Урок 3 (запись экрана): паузы → вырезаны, долгие ожидания → ускорены (×N), размытие личного,
# заставка, оранжевые субтитры по слову, плашки, щелчки, шумодав.
import json, os, subprocess, sys, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = "/home/user/montazh-start"
SRC = ROOT + "/1-исходник/video3.mp4"
WD = ROOT + "/.work/video3"
FD = ROOT + "/.claude/skills/montazh/fonts/"
W, H, FPS, SR = 882, 1920, 30, 48000
OR = (255, 138, 31)
END = 821.2
NORMAL_GAPS = [(784.0, 815.0)]       # показ готового ролика — без ускорения

def F(name, size): return ImageFont.truetype(FD + name + ".ttf", size)

# ---------- слова ----------
FIX = {"google": "Google", "disk": "Диск", "кло": "Claude", "клад": "Claude", "кладом": "Claude", "капкад": "CapCut",
       "водопленку": "фотоплёнку", "словно": "условно", "закрусился": "загрузился", "расходировку": "раскадровку",
       "релса": "рилса", "рассветка": "подсветка", "пром": "промпт"}
DROP = {215, 216, 217, 218, 219, 481, 482, 483, 280, 411, 412}   # повтор, запинки
raw = json.load(open(WD + "/plan.json"))["words"]
words, skip = [], set()
for i, w in enumerate(raw):
    if i in skip or i in DROP or w["s"] >= END: continue
    t = w["w"]
    if t == "не" and i + 1 < len(raw) and raw[i + 1]["w"] == "он":
        words.append(dict(w="неон", s=w["s"], e=raw[i + 1]["e"])); skip.add(i + 1); continue
    words.append(dict(w=FIX.get(t, t), s=w["s"], e=min(w["e"], w["s"] + 1.2)))

# ---------- таймлайн: (a, b, скорость) ----------
SEGS = []
def add(a, b, sp):
    if b - a > 0.02: SEGS.append((a, b, sp))
cur = 0.0
for i, w in enumerate(words):
    s = w["s"]
    g0, g1 = cur, s
    gap = g1 - g0
    if i == 0: add(0, s, 1)
    elif gap > 3.0 and any(a <= g0 + 0.5 and g1 - 0.5 <= b for a, b in NORMAL_GAPS): add(g0, g0 + 12.0, 1); add(g1 - 0.3, g1, 1)
    elif gap <= 0.6: add(g0, g1, 1)
    elif gap <= 3.0: add(g0, g0 + 0.18, 1); add(g1 - 0.17, g1, 1)
    else:
        mid = gap - 0.6
        target = min(3.5, max(1.2, mid / 10))
        add(g0, g0 + 0.3, 1); add(g1 - 0.3, g1, 1)          # ожидание вырезано целиком
    add(s, w["e"], 1); cur = w["e"]
add(cur, END, 1)
# склеить соседние с одной скоростью
M = []
for a, b, sp in SEGS:
    if M and abs(M[-1][1] - a) < 1e-6 and M[-1][2] == sp == 1: M[-1] = (M[-1][0], b, 1)
    else: M.append((a, b, sp))
SEGS = M
DUR = sum((b - a) / sp for a, b, sp in SEGS)

def s2o(t):
    acc = 0
    for a, b, sp in SEGS:
        if t < a: return acc
        if t <= b: return acc + (t - a) / sp
        acc += (b - a) / sp
    return acc

def o2s(t):
    acc = 0
    for a, b, sp in SEGS:
        d = (b - a) / sp
        if t < acc + d: return a + (t - acc) * sp
        acc += d
    return SEGS[-1][1]

def speed_at_o(t):
    acc = 0
    for a, b, sp in SEGS:
        d = (b - a) / sp
        if t < acc + d: return sp, acc, acc + d
        acc += d
    return 1, 0, 0

WS = [dict(w=w["w"], s=s2o(w["s"]), e=s2o(w["e"])) for w in words]
INTRO = 4.3
CH, cur_ = [], []
for i, w in enumerate(WS):
    if w["s"] < INTRO: continue
    if cur_ and (w["s"] - WS[cur_[-1]]["e"] > 0.45 or len(cur_) >= 4 or
                 sum(len(WS[k]["w"]) + 1 for k in cur_) + len(w["w"]) > 24):
        CH.append(cur_); cur_ = []
    cur_.append(i)
if cur_: CH.append(cur_)

# ---------- субтитры ----------
SUBF = F("Montserrat-Bold", 34); SUB_Y = 1590
_cache = {}
def sub_layer(ci, nvis, cur_k):
    key = (ci, nvis, cur_k)
    if key in _cache: return _cache[key]
    txt = [WS[k]["w"] for k in CH[ci]]
    d = ImageDraw.Draw(Image.new("RGB", (1, 1))); sp = 10
    wd = [d.textlength(t, font=SUBF) for t in txt]
    pw, ph = int(sum(wd) + sp * (len(txt) - 1) + 44), 62
    im = Image.new("RGBA", (pw + 20, ph + 20), (0, 0, 0, 0)); dd = ImageDraw.Draw(im)
    dd.rounded_rectangle((10, 10, 10 + pw, 10 + ph), radius=18, fill=(10, 10, 12, 240))
    x = 32
    for j, t in enumerate(txt):
        if j < nvis:
            dd.text((x, 10 + ph / 2), t, font=SUBF, fill=OR + (255,) if j == cur_k else (255, 196, 140, 235), anchor="lm")
        x += wd[j] + sp
    _cache[key] = np.array(im); return _cache[key]

def sub_at(t):
    for ci, idx in enumerate(CH):
        s, e = WS[idx[0]]["s"], WS[idx[-1]]["e"] + 0.25
        if ci + 1 < len(CH): e = min(e, WS[CH[ci + 1][0]]["s"])
        if s - 0.05 <= t < e:
            nvis = sum(1 for k in idx if WS[k]["s"] - 0.05 <= t)
            return sub_layer(ci, max(1, nvis), max(0, nvis - 1)), min(1, (t - s) / 0.12)
    return None, 0

# ---------- заставка ----------
def _ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def intro_layer(t):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    fo = 1 - _ease((t - (INTRO - 0.5)) / 0.5)
    a1, a2, a3 = (_ease((t - x) / 0.5) * fo for x in (0.15, 0.7, 1.1))
    cy = 860
    d.text((W / 2, cy - 120 + 20 * (1 - a1)), "КУРС · МОНТАЖ С ТЕЛЕФОНА", font=F("Montserrat-Bold", 28),
           fill=OR + (int(255 * a1),), anchor="mm")
    f1 = F("Montserrat-Black", 92); y1 = cy + 30 * (1 - a2)
    d.text((W / 2, y1 - 50), "Третий", font=f1, fill=(255, 255, 255, int(255 * a2)), anchor="mm")
    d.text((W / 2, y1 + 50), "урок", font=f1, fill=(255, 255, 255, int(255 * a2)), anchor="mm")
    lw = int(260 * _ease((t - 0.9) / 0.6)) * (1 if fo > 0.02 else 0)
    if lw > 2:
        d.rounded_rectangle((W / 2 - lw / 2, cy + 128, W / 2 + lw / 2, cy + 136), radius=4, fill=OR + (int(255 * fo),))
    d.text((W / 2, cy + 190 + 20 * (1 - a3)), "Урок 3 · Монтаж на практике", font=F("Montserrat-Medium", 36),
           fill=(235, 235, 235, int(255 * a3)), anchor="mm")
    return np.array(im)

# ---------- плашки ----------
PLAQ = [dict(s=93.6, e=101.8, big="CapCut · сразу экспорт", small="ролик на 10–20 раз меньше", icon="tip"),
        dict(s=239.4, e=244.4, big="Все, у кого есть ссылка", small="открытый доступ", icon="link"),
        dict(s=394.3, e=399.6, big="весь монтаж — за 2–3 минуты", small=None, icon="clock")]
for P in PLAQ: P["so"], P["eo"] = s2o(P["s"]), s2o(P["e"])
_pc = {}
def plaque_img(P):
    if id(P) in _pc: return _pc[id(P)]
    pw, ph = 760, 150 if P["small"] else 120
    im = Image.new("RGBA", (pw, ph), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=28, fill=(18, 18, 22, 235), outline=OR + (255,), width=3)
    cx, cy = 66, ph // 2
    d.ellipse((cx - 32, cy - 32, cx + 32, cy + 32), fill=OR + (255,))
    k = (20, 20, 24, 255)
    if P["icon"] == "clock":
        d.ellipse((cx - 18, cy - 18, cx + 18, cy + 18), outline=k, width=5)
        d.line((cx, cy, cx, cy - 11), fill=k, width=5); d.line((cx, cy, cx + 9, cy + 4), fill=k, width=5)
    elif P["icon"] == "link":
        d.rounded_rectangle((cx - 22, cy - 9, cx + 2, cy + 9), radius=9, outline=k, width=5)
        d.rounded_rectangle((cx - 2, cy - 9, cx + 22, cy + 9), radius=9, outline=k, width=5)
    else:
        d.text((cx, cy + 2), "!", font=F("Montserrat-Black", 40), fill=k, anchor="mm")
    if P["small"]:
        d.text((128, cy - 22), P["big"], font=F("Montserrat-Bold", 36), fill=(255, 255, 255, 255), anchor="lm")
        d.text((128, cy + 26), P["small"], font=F("Montserrat-Medium", 28), fill=(255, 196, 140, 255), anchor="lm")
    else:
        d.text((128, cy), P["big"], font=F("Montserrat-Bold", 36), fill=(255, 255, 255, 255), anchor="lm")
    _pc[id(P)] = np.array(im); return _pc[id(P)]

# ---------- метка ускорения ----------
_sc = {}
def speed_img(n):
    if n in _sc: return _sc[n]
    im = Image.new("RGBA", (190, 64), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, 189, 63), radius=22, fill=(10, 10, 12, 225), outline=OR + (255,), width=2)
    for x in (22, 42):
        d.polygon([(x, 18), (x, 46), (x + 20, 32)], fill=OR + (255,))
    d.text((76, 33), "×%d" % n, font=F("Montserrat-Bold", 32), fill=(255, 255, 255, 255), anchor="lm")
    _sc[n] = np.array(im); return _sc[n]

# ---------- размытие ----------
DISK = (655, 395, 840, 610); CLAUDE = (355, 620, 525, 828); CAPCUT = (160, 1045, 335, 1235)
LIST = (0, 485, 700, 1740)
PRIV = [  # (от, до, "ALL" | keep-список (всё прочее размыто) | rect-список (только эти размыты))
    (0.0, 29.6, ("keep", [DISK])),
    (29.6, 31.55, ("rect", [LIST])),
    (31.55, 33.45, ("rect", [(0, 485, W, 778)])),     # открыто меню «Создать» — видно
    (33.45, 35.4, ("rect", [(0, 485, 700, 1440)])),   # меню «Загрузить» внизу — видно
    (35.4, 54.0, ("keep", [])),            # альбомы и фотоплёнка
    (54.0, 54.45, ("rect", [LIST])),
    (57.0, 83.0, ("rect", [LIST])),
    (83.0, 84.85, ("keep", [])),
    (84.85, 85.4, ("keep", [CAPCUT])),
    (88.0, 90.7, ("keep", [])),            # галерея в CapCut
    (95.2, 96.4, ("keep", [])),            # переключатель приложений
    (96.4, 235.9, ("rect", [LIST])),
    (235.9, 238.1, ("rect", [(0, 660, W, 870)])),   # «Управление доступом»: имя и почта
    (242.95, 244.55, ("keep", [])),
    (244.55, 244.88, ("keep", [CLAUDE])),
    (244.88, 245.0, ("keep", [])),
    (678.6, 682.7, ("rect", [(0, 90, W, 350)])),    # сообщение сверху
]
def priv(ts):
    for a, b, v in PRIV:
        if a <= ts < b: return v
    return None

_mk = {}
def mask_for(keep):
    if keep not in _mk:
        m = np.zeros((H, W), np.uint8)
        for (x0, y0, x1, y1) in keep: cv2.rectangle(m, (x0 + 8, y0 + 8), (x1 - 8, y1 - 8), 255, -1)
        _mk[keep] = (cv2.GaussianBlur(m, (0, 0), 7).astype(np.float32) / 255)[..., None]
    return _mk[keep]

def blend(fr, lay, x, y, a):
    h, w = lay.shape[:2]
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    L = lay[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32); al = L[..., 3:4] / 255 * a
    R = fr[y0:y1, x0:x1].astype(np.float32)
    fr[y0:y1, x0:x1] = (R * (1 - al) + L[..., :3] * al).astype(np.uint8)

def process(fr, t):
    ts = o2s(t); pv = priv(ts)
    if pv is not None or t < INTRO:
        small = cv2.resize(fr, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        bl = cv2.resize(cv2.GaussianBlur(small, (0, 0), 9), (W, H), interpolation=cv2.INTER_LINEAR)
        base = fr
        if pv is not None and pv[0] == "keep":
            m = mask_for(tuple(pv[1])); base = (fr.astype(np.float32) * m + bl.astype(np.float32) * (1 - m)).astype(np.uint8)
        elif pv is not None:
            base = fr.copy()
            for (x0, y0, x1, y1) in pv[1]: base[y0:y1, x0:x1] = bl[y0:y1, x0:x1]
        if t < INTRO:
            k = 1.0 if t < INTRO - 0.5 else (INTRO - t) / 0.5
            base = (base.astype(np.float32) * (1 - k) + bl.astype(np.float32) * 0.45 * k).clip(0, 255).astype(np.uint8)
        fr = base
    if t < INTRO: blend(fr, intro_layer(t), 0, 0, 1)
    sp, a0, a1 = speed_at_o(t)
    if sp > 1.5:
        a = min(1, (t - a0) / 0.15, (a1 - t) / 0.15)
        blend(fr, speed_img(int(round(sp))), W - 190 - 36, 150, max(0, a))
    for P in PLAQ:
        if P["so"] <= t <= P["eo"]:
            a = min(1, (t - P["so"]) / 0.25, (P["eo"] - t) / 0.25)
            lay = plaque_img(P); blend(fr, lay, (W - lay.shape[1]) // 2, int(1330 + 20 * (1 - a)), a)
    lay, a = sub_at(t)
    if lay is not None:
        blend(fr, lay, (W - lay.shape[1]) // 2, SUB_Y - lay.shape[0] // 2 + int(8 * (1 - a)), a)
    return fr

def grab(ts):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % ts, "-i", SRC, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy()

# ---------- звук ----------
def clicks():
    d = np.load(WD + "/diff.npy"); ev, last = [], -9
    for i, v in enumerate(d):
        ts = i / 30
        if v > 6 and ts - last > 1.2 and 6 < ts < END:
            seg = next(((a, b, sp) for a, b, sp in SEGS if a <= ts < b), None)
            if seg and seg[2] == 1: ev.append(s2o(ts) - 0.04); last = ts
    return ev

def tick_snd():
    n = int(.05 * SR); t = np.arange(n) / SR
    env = np.minimum(t / .0008, 1) * np.exp(-t / .009)
    nz = np.convolve(np.random.default_rng(3).standard_normal(n), [1, -1], "same")
    return (np.sin(2 * np.pi * 3400 * t) * .5 + nz * .25) * env

def swish_snd(L=.5):
    n = int(L * SR); x = np.random.default_rng(1).standard_normal(n)
    y = np.convolve(x, np.ones(25) / 25, "same"); return y / np.abs(y).max() * np.sin(np.pi * np.arange(n) / n) ** 2

def audio(wd):
    full = wd + "/full.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, "-af", "highpass=f=80,afftdn=nf=-30:nr=18:tn=1,lowpass=f=12000",
                    "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", full], check=True)
    with wave.open(full) as w:
        src = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    L = int(DUR * SR) + 1; voice = np.zeros(L, np.float32); fade = int(0.02 * SR)
    for a, b, sp in SEGS:
        o = int(s2o(a) * SR)
        if sp != 1: continue
        x = src[int(a * SR):int(b * SR)].copy()
        n = min(len(x), L - o)
        if n <= 0: continue
        x = x[:n]; f = min(fade, n // 2)
        if f > 0: x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
        voice[o:o + n] += x
    g = np.full(L, 0.1, np.float32)
    for w in WS:
        g[max(0, int((w["s"] - 0.06) * SR)):min(L, int((w["e"] + 0.08) * SR))] = 1
    k = int(0.04 * SR); voice *= np.convolve(g, np.ones(k) / k, "same")
    pk = np.abs(voice).max() + 1e-6; mix = voice.copy()
    T = tick_snd(); S = swish_snd(.6); S2 = swish_snd(.3)
    def put(snd, tt, gain):
        i = int(max(0, tt) * SR); n = max(0, min(len(snd), L - i)); mix[i:i + n] += snd[:n] * gain * pk
    for c in clicks(): put(T, c, .22)
    put(S, 0.1, .10); put(T, 0.7, .2); put(T, 1.1, .2)
    for P in PLAQ: put(T, P["so"], .25); put(S2, P["so"], .06)
    acc = 0
    for a, b, sp in SEGS:                                   # мягкий «вжух» на ускорении
        if sp > 1.5: put(S2, acc, .05)
        acc += (b - a) / sp
    mix = np.clip(mix, -.98, .98); mw = wd + "/mix.wav"
    with wave.open(mw, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", mw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1]); mn = wd + "/mixn.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mw, "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
                    % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"]),
                    "-ar", str(SR), "-c:a", "pcm_s16le", mn], check=True)
    os.remove(full)
    return mn

def render(out, max_mb=90):
    mn = audio(WD)
    N = int(round(DUR * FPS))
    kbps = int(min(10000, (max_mb * 8 * 1024 * 0.92) / DUR - 192))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-vf", "fps=30", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                            "-r", str(FPS), "-i", "-", "-i", mn, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                            "-preset", "medium", "-b:v", "%dk" % kbps, "-maxrate", "%dk" % int(kbps * 1.5),
                            "-bufsize", "%dk" % (kbps * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                            "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    n = 0; si = -1; b = b""
    while n < N:
        want = int(round(o2s(n / FPS) * FPS))
        while si < want:
            b = dec.stdout.read(W * H * 3); si += 1
            if len(b) < W * H * 3: break
        if len(b) < W * H * 3: break
        enc.stdin.write(process(np.frombuffer(b, np.uint8).reshape(H, W, 3).copy(), n / FPS).tobytes()); n += 1
        if n % 1500 == 0: print("кадров", n, "/", N, flush=True)
    enc.stdin.close(); enc.wait(); dec.terminate()
    print("ГОТОВО", out, "%.1f с" % DUR)

def sketch(out):
    shots = [(1.0, "заставка"), (12.0, "виден только Диск"), (32.5, "список размыт, меню видно"),
             (44.0, "фотоплёнка размыта"), (99.0, "плашка CapCut"), (170.0, "ускорено ×N"),
             (237.0, "имя и почта размыты"), (241.5, "плашка доступа"), (396.0, "плашка «2–3 минуты»"),
             (500.0, "ускорено ×N"), (680.5, "сообщение размыто"), (795.0, "готовый ролик")]
    tiles = []
    for ts, lab in shots:
        t = ts if ts < 4.3 else s2o(ts)
        fr = process(grab(o2s(t)), t)
        im = Image.fromarray(fr).resize((W // 2, H // 2))
        c = Image.new("RGB", (W // 2, H // 2 + 60), (20, 20, 20)); c.paste(im, (0, 60))
        ImageDraw.Draw(c).text((10, 30), "%d:%02d %s" % (t // 60, t % 60, lab), font=F("Montserrat-Bold", 20),
                               fill=(255, 200, 120), anchor="lm")
        tiles.append(c)
    cols = 6; tw, th = tiles[0].size
    S = Image.new("RGB", (cols * tw + (cols + 1) * 10, 2 * th + 30), (10, 10, 10))
    for i, c in enumerate(tiles): S.paste(c, (10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 10)))
    S.save(out, quality=88)
    fast = [(round(a, 1), round(b, 1), round(sp, 1)) for a, b, sp in SEGS if sp > 1]
    print("длина %.1f с; ускорений %d; клики %d" % (DUR, len(fast), len(clicks())), out)
    print(fast)

if __name__ == "__main__":
    if sys.argv[1] == "sketch": sketch(sys.argv[2])
    else: render(sys.argv[2])
