#!/usr/bin/env python3
# Монтаж урока (запись экрана): размытие, заставка, оранжевые субтитры по слову, плашка, щелчки, шумодав.
import json, os, subprocess, sys, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = "/home/user/montazh-start"
SRC = ROOT + "/1-исходник/video2.mp4"
WD = ROOT + "/.work/video2"
FD = ROOT + "/.claude/skills/montazh/fonts/"
W, H, FPS, SR = 882, 1920, 30, 48000
OR = (255, 138, 31)
END = 303.05
CUTS = json.load(open(WD + "/cuts.json"))
SEGS, t0 = [], 0.0
for a, b in CUTS:
    SEGS.append((t0, a)); t0 = b
SEGS.append((t0, END))
DUR = sum(b - a for a, b in SEGS)

def s2o(t):  # время исходника → время ролика
    acc = 0
    for a, b in SEGS:
        if t < a: return acc
        if t <= b: return acc + t - a
        acc += b - a
    return acc

def o2s(t):
    acc = 0
    for a, b in SEGS:
        if t < acc + (b - a): return a + t - acc
        acc += b - a
    return SEGS[-1][1]

def F(name, size): return ImageFont.truetype(FD + name + ".ttf", size)

# ---------- слова (написание исправлено, слова те же) ----------
FIX = {"clod": "Claude", "гитхаб": "GitHub", "apple": "Apple", "капкад": "CapCut", "max": "Max",
       "ультра": "Ultra", "про": "Pro", "деньги": "тенге", "default": "Default", "назимаете": "нажимаете",
       "репозаторий": "репозиторий", "скрип": "скрипт", "словно": "условно", "олд": "All", "селек": "select",
       "install": "Install", "шангас": "SHYNGYZ", "оплачивайте": "оплачиваете"}
words = json.load(open(WD + "/plan.json"))["words"]
ws = []
skip = set()
for i, w in enumerate(words):
    if i in skip: continue
    t = w["w"]
    if t == "он" and i + 2 < len(words) and words[i + 1]["w"] == "ли" and words[i + 2]["w"] == "селект":
        ws.append(dict(w="Only select", s=w["s"], e=words[i + 2]["e"])); skip |= {i + 1, i + 2}; continue
    t = FIX.get(t, t)
    ws.append(dict(w=t, s=w["s"], e=min(w["e"], w["s"] + 1.2)))
# убрать слова, попавшие в вырезки, перевести в время ролика
out = []
for w in ws:
    mid = w["s"] + 0.05
    if any(a <= mid < b for a, b in CUTS) or w["s"] >= END: continue
    out.append(dict(w=w["w"], s=s2o(w["s"]), e=s2o(min(w["e"], END))))
WS = out
INTRO = 4.3   # заставка, субтитры начинаются после
# группы по 2–4 слова, разрыв на паузе
CH, cur = [], []
for i, w in enumerate(WS):
    if w["s"] < INTRO: continue
    if cur and (w["s"] - WS[cur[-1]]["e"] > 0.45 or len(cur) >= 4 or
                sum(len(WS[k]["w"]) + 1 for k in cur) + len(w["w"]) > 24):
        CH.append(cur); cur = []
    cur.append(i)
if cur: CH.append(cur)

# ---------- субтитры ----------
SUBF = F("Montserrat-Bold", 34)
SUB_Y = 1590
_cache = {}
def sub_layer(ci, nvis, cur_k):
    key = (ci, nvis, cur_k)
    if key in _cache: return _cache[key]
    idx = CH[ci]; txt = [WS[k]["w"] for k in idx]
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    sp = 10
    wd = [d.textlength(t, font=SUBF) for t in txt]
    total = sum(wd) + sp * (len(txt) - 1)
    pw, ph = int(total + 44), 62
    im = Image.new("RGBA", (pw + 20, ph + 20), (0, 0, 0, 0))
    dd = ImageDraw.Draw(im)
    dd.rounded_rectangle((10, 10, 10 + pw, 10 + ph), radius=18, fill=(10, 10, 12, 240))
    x = 10 + 22
    for j, t in enumerate(txt):
        if j < nvis:
            col = OR + (255,) if j == cur_k else (255, 196, 140, 235)
            dd.text((x, 10 + ph / 2), t, font=SUBF, fill=col, anchor="lm")
        x += wd[j] + sp
    arr = np.array(im); _cache[key] = arr
    return arr

def sub_at(t):
    for ci, idx in enumerate(CH):
        s, e = WS[idx[0]]["s"], WS[idx[-1]]["e"] + 0.25
        nxt = WS[CH[ci + 1][0]]["s"] if ci + 1 < len(CH) else 1e9
        e = min(e, nxt)
        if s - 0.05 <= t < e:
            nvis = sum(1 for k in idx if WS[k]["s"] - 0.05 <= t)
            cur_k = max(0, nvis - 1)
            age = t - s
            return sub_layer(ci, max(1, nvis), cur_k), min(1, age / 0.12)
    return None, 0

# ---------- заставка ----------
def intro_layer(t):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    def ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
    fade_out = 1 - ease((t - (INTRO - 0.5)) / 0.5)
    a1 = ease((t - 0.15) / 0.5) * fade_out
    a2 = ease((t - 0.7) / 0.5) * fade_out
    a3 = ease((t - 1.1) / 0.5) * fade_out
    cy = 860
    # маленькая метка
    f0 = F("Montserrat-Bold", 28)
    lab = "КУРС · МОНТАЖ С ТЕЛЕФОНА"
    d.text((W / 2, cy - 120 + 20 * (1 - a1)), lab, font=f0, fill=OR + (int(255 * a1),), anchor="mm")
    f1 = F("Montserrat-Black", 92)
    y1 = cy + 30 * (1 - a2)
    d.text((W / 2, y1 - 50), "Второй", font=f1, fill=(255, 255, 255, int(255 * a2)), anchor="mm")
    d.text((W / 2, y1 + 50), "урок", font=f1, fill=(255, 255, 255, int(255 * a2)), anchor="mm")
    # оранжевая линия растёт
    lw = int(260 * ease((t - 0.9) / 0.6)) * (1 if fade_out > 0.02 else 0)
    if lw > 2:
        d.rounded_rectangle((W / 2 - lw / 2, cy + 128, W / 2 + lw / 2, cy + 136), radius=4,
                            fill=OR + (int(255 * fade_out),))
    f2 = F("Montserrat-Medium", 36)
    d.text((W / 2, cy + 190 + 20 * (1 - a3)), "Урок 2 · Регистрация в Claude", font=f2,
           fill=(235, 235, 235, int(255 * a3)), anchor="mm")
    return np.array(im)

# ---------- карточки на странице оплаты ----------
PANELS = [
    dict(s=63.3, e=100.15, title="ПОДПИСКА", items=[
        dict(t=63.7, kind="stat", big="11 тысяч тенге", small="25 долларов"),
        dict(t=83.6, kind="x", small="руками · ролик 2–3 минуты", big="больше 3 часов"),
        dict(t=97.3, kind="x", small="через CapCut · минутный ролик", big="час времени")]),
    dict(s=101.0, e=146.2, title="С CLAUDE", items=[
        dict(t=106.7, kind="ok", big="монтаж за 2–3 минуты"),
        dict(t=113.3, kind="ok", big="каждые 5 часов", small="один ролик"),
        dict(t=123.4, kind="ok", big="4 роликов одновременно", small="в 4 разных чатах"),
        dict(t=133.0, kind="ok", big="достаточно тарифа Pro", small="дальше — Max или Ultra", t2=136.3)]),
]
for P in PANELS:
    P["so"], P["eo"] = s2o(P["s"]), s2o(P["e"])
    for it in P["items"]:
        it["to"] = s2o(it["t"]); it["t2o"] = s2o(it.get("t2", it["t"]))
PX0, PX1, PY0 = 50, 832, 600
HH = dict(stat=176, x=150, ok=134)
def _ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def card_img(it, show2):
    cw, ch = PX1 - PX0 - 60, HH[it["kind"]] - 16
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, cw - 1, ch - 1), radius=24, fill=(30, 30, 36, 255),
                        outline=(OR + (255,)) if it["kind"] != "x" else (70, 70, 78, 255), width=2)
    cx, cy = 62, ch // 2
    if it["kind"] == "stat":
        d.text((36, cy - 22), it["big"], font=F("Montserrat-ExtraBold", 54), fill=OR + (255,), anchor="lm")
        d.text((38, cy + 36), it["small"], font=F("Montserrat-Medium", 30), fill=(220, 220, 220, 255), anchor="lm")
        return im
    if it["kind"] == "x":
        d.ellipse((cx - 30, cy - 30, cx + 30, cy + 30), fill=(60, 60, 68, 255))
        d.line((cx - 12, cy - 12, cx + 12, cy + 12), fill=(235, 235, 235, 255), width=6)
        d.line((cx - 12, cy + 12, cx + 12, cy - 12), fill=(235, 235, 235, 255), width=6)
        d.text((120, cy - 24), it["small"], font=F("Montserrat-Medium", 27), fill=(185, 185, 190, 255), anchor="lm")
        d.text((120, cy + 22), it["big"], font=F("Montserrat-Bold", 40), fill=(255, 255, 255, 255), anchor="lm")
        return im
    d.ellipse((cx - 30, cy - 30, cx + 30, cy + 30), fill=OR + (255,))
    d.line((cx - 14, cy + 1, cx - 4, cy + 12, cx + 15, cy - 11), fill=(20, 20, 24, 255), width=7, joint="curve")
    if it.get("small") and show2:
        d.text((120, cy - 20), it["big"], font=F("Montserrat-Bold", 38), fill=(255, 255, 255, 255), anchor="lm")
        d.text((120, cy + 26), it["small"], font=F("Montserrat-Medium", 28), fill=(255, 196, 140, 255), anchor="lm")
    else:
        d.text((120, cy), it["big"], font=F("Montserrat-Bold", 38), fill=(255, 255, 255, 255), anchor="lm")
    return im
_cc = {}
def panel_draw(fr, t):
    for P in PANELS:
        if not (P["so"] <= t <= P["eo"]): continue
        a = min(_ease((t - P["so"]) / 0.3), _ease((P["eo"] - t) / 0.3))
        y = PY0
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        n = sum(1 for it in P["items"] if it["to"] - 0.05 <= t)
        hgt = 80 + sum(HH[it["kind"]] * _ease((t - it["to"] + 0.05) / 0.3) for it in P["items"] if it["to"] - 0.05 <= t) + 6
        hgt = int(max(hgt, 96))
        d.rounded_rectangle((PX0, y, PX1, y + hgt), radius=34, fill=(14, 14, 18, 238))
        d.text((PX0 + 32, y + 50), P["title"], font=F("Montserrat-Bold", 28), fill=OR + (255,), anchor="lm")
        yy = y + 84
        for it in P["items"]:
            hh = HH[it["kind"]]
            if it["to"] - 0.05 <= t:
                k = _ease((t - it["to"] + 0.05) / 0.3)
                show2 = t >= it["t2o"] - 0.05
                key = (id(it), show2)
                if key not in _cc: _cc[key] = card_img(it, show2)
                c = _cc[key]
                if k < 1: c = Image.blend(Image.new("RGBA", c.size, (0, 0, 0, 0)), c, k)
                lay.alpha_composite(c, (PX0 + 30 + int(40 * (1 - k)), yy))
            yy += hh
        blend(fr, np.array(lay)[y:y + hgt + 4], 0, y, a)

# ---------- размытие домашнего экрана ----------
CLAUDE = (355, 620, 525, 828)
def keep_rects(ts):
    if ts < 7.3: return []                 # домашний экран — всё размыто
    if ts < 8.35: return [CLAUDE]          # папка: виден только Claude
    return None
DET = {int(k): v for k, v in json.load(open(WD + "/det.json")).items()}
NEAR = set()
for f in DET:
    for d_ in range(-4, 5): NEAR.add(f + d_)
NOTIF = (51.2, 57.1)
def priv_rects(ts):
    f = int(round(ts * 30)); v = DET.get(f)
    if v is None:
        if f in NEAR: return "ALL"
        return [(0, 100, W, 340)] if NOTIF[0] <= ts < NOTIF[1] else []
    r = []
    for k, (x, y, _) in v.items():
        dx = x - 120
        if k in ("brak", "tekst"): r.append((dx, y - 26, dx + 760, y + 74))
        elif k == "block": r.append((dx, y - 30, dx + 760, H))
        elif k == "greet": r.append((x - 30, y - 15, x + 810, y + 95))
        elif k == "email": r.append((x - 15, y - 10, x + 670, y + 70))
    if NOTIF[0] <= ts < NOTIF[1]: r.append((0, 100, W, 340))
    return r

_mk = {}
def mask_for(keep):
    if keep not in _mk:
        m = np.zeros((H, W), np.uint8)
        for (x0, y0, x1, y1) in keep: cv2.rectangle(m, (x0 + 8, y0 + 8), (x1 - 8, y1 - 8), 255, -1)
        m = cv2.GaussianBlur(m, (0, 0), 7).astype(np.float32) / 255
        _mk[keep] = m[..., None]
    return _mk[keep]

def process(fr, t):
    ts = o2s(t)
    keep = keep_rects(ts)
    pr = priv_rects(ts)
    if pr == "ALL": keep = []; pr = []
    if keep is not None or t < INTRO or pr:
        small = cv2.resize(fr, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        bl = cv2.resize(cv2.GaussianBlur(small, (0, 0), 9), (W, H), interpolation=cv2.INTER_LINEAR)
        base = fr
        if keep is not None:
            m = mask_for(tuple(keep))
            base = (fr.astype(np.float32) * m + bl.astype(np.float32) * (1 - m)).astype(np.uint8)
        if pr:
            base = base.copy()
            for (x0, y0, x1, y1) in pr:
                x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
                if x1 > x0 and y1 > y0: base[y0:y1, x0:x1] = bl[y0:y1, x0:x1]
        if t < INTRO:
            k = 1.0 if t < INTRO - 0.5 else (INTRO - t) / 0.5
            base = (base.astype(np.float32) * (1 - k) + bl.astype(np.float32) * 0.45 * k).clip(0, 255).astype(np.uint8)
        fr = base
    if t < INTRO: blend(fr, intro_layer(t), 0, 0, 1)
    panel_draw(fr, t)
    lay, a = sub_at(t)
    if lay is not None:
        blend(fr, lay, (W - lay.shape[1]) // 2, SUB_Y - lay.shape[0] // 2 + int(8 * (1 - a)), a)
    return fr

def blend(fr, lay, x, y, a):
    h, w = lay.shape[:2]
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    L = lay[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32)
    al = L[..., 3:4] / 255 * a
    R = fr[y0:y1, x0:x1].astype(np.float32)
    fr[y0:y1, x0:x1] = (R * (1 - al) + L[..., :3] * al).astype(np.uint8)

def grab(ts):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % ts, "-i", SRC, "-frames:v", "1", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(H, W, 3).copy()

# ---------- звук ----------
def clicks():
    d = np.load(WD + "/diff.npy"); ev, last = [], -9
    for i, v in enumerate(d):
        ts = i / 30
        if v > 6 and ts - last > 1.2 and not any(a <= ts < b for a, b in CUTS) and ts < END and ts > 6:
            ev.append(s2o(ts) - 0.04); last = ts
    return ev

def tick_snd():
    n = int(.05 * SR); t = np.arange(n) / SR
    env = np.minimum(t / .0008, 1) * np.exp(-t / .009)
    rng = np.random.default_rng(3); nz = np.convolve(rng.standard_normal(n), [1, -1], "same")
    return (np.sin(2 * np.pi * 3400 * t) * .5 + nz * .25) * env

def swish_snd(L=.5):
    n = int(L * SR); rng = np.random.default_rng(1); x = rng.standard_normal(n)
    y = np.convolve(x, np.ones(25) / 25, "same"); return y / np.abs(y).max() * np.sin(np.pi * np.arange(n) / n) ** 2

def audio(wd):
    parts, lab = [], []
    for i, (a, b) in enumerate(SEGS):
        parts.append("[0:a]atrim=%.3f:%.3f,asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st=%.3f:d=0.03[a%d]"
                     % (a, b, b - a - 0.03, i)); lab.append("[a%d]" % i)
    fc = ";".join(parts) + ";" + "".join(lab) + \
        "concat=n=%d:v=0:a=1,highpass=f=80,afftdn=nf=-30:nr=18:tn=1,lowpass=f=12000[ao]" % len(lab)
    vw = wd + "/voice.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, "-filter_complex", fc, "-map", "[ao]", "-ac", "1",
                    "-ar", str(SR), "-c:a", "pcm_s16le", vw], check=True)
    with wave.open(vw) as w:
        v = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    L = int(DUR * SR); voice = np.zeros(L, np.float32); voice[:min(L, len(v))] = v[:L]
    # дыхание между словами: глушим всё, что вне слов, на −20 дБ с мягкими краями
    g = np.full(L, 0.1, np.float32)
    for w in WS:
        a = max(0, int((w["s"] - 0.06) * SR)); b = min(L, int((w["e"] + 0.08) * SR)); g[a:b] = 1
    k = int(0.04 * SR); g = np.convolve(g, np.ones(k) / k, "same")
    voice *= g
    pk = np.abs(voice).max() + 1e-6
    mix = voice.copy()
    T = tick_snd()
    for c in clicks():
        i = int(max(0, c) * SR); mix[i:i + len(T)] += T[:max(0, L - i)] * .22 * pk
    S = swish_snd(.6); mix[int(.1 * SR):int(.1 * SR) + len(S)] += S * .10 * pk
    for tt in (0.7, 1.1): i = int(tt * SR); mix[i:i + len(T)] += T * .2 * pk
    S2 = swish_snd(.3)
    for P in PANELS:
        i = int(P["so"] * SR); mix[i:i + len(S2)] += S2 * .06 * pk
        for it in P["items"]:
            for tt in sorted({it["to"], it["t2o"]}):
                i = int(tt * SR); mix[i:i + len(T)] += T * .25 * pk
    mix = np.clip(mix, -.98, .98)
    mw = wd + "/mix.wav"
    with wave.open(mw, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", mw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1]); mn = wd + "/mixn.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mw, "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
                    % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"]),
                    "-ar", str(SR), "-c:a", "pcm_s16le", mn], check=True)
    return mn

def render(out, max_mb=90):
    wd = WD
    mn = audio(wd)
    N = int(round(DUR * FPS))
    kbps = int(min(10000, (max_mb * 8 * 1024 * 0.92) / DUR - 192))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-vf", "fps=30", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                            "-r", str(FPS), "-i", "-", "-i", mn, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                            "-preset", "medium", "-b:v", "%dk" % kbps, "-maxrate", "%dk" % int(kbps * 1.5),
                            "-bufsize", "%dk" % (kbps * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    n = 0; si = -1; b = None
    while n < N:
        want = int(round(o2s(n / FPS) * FPS))
        while si < want:
            b = dec.stdout.read(W * H * 3); si += 1
            if len(b) < W * H * 3: break
        if len(b) < W * H * 3: break
        fr = np.frombuffer(b, np.uint8).reshape(H, W, 3).copy()
        enc.stdin.write(process(fr, n / FPS).tobytes()); n += 1
        if n % 600 == 0: print("кадров", n, "/", N, flush=True)
    enc.stdin.close(); enc.wait(); dec.terminate()
    print("ГОТОВО", out, "%.1f с" % DUR)

def sketch(out):
    shots = [(0.9, "заставка"), (2.2, "заставка"), (7.8, "в папке виден только Claude"),
             (12.0, "имя размыто"), (19.5, "история: видны только монтажи"), (28.0, "история: видны только монтажи"),
             (41.5, "почта размыта"), (53.0, "сообщение размыто"), (90.0, "пункты: подписка"),
             (138.0, "пункты: с Claude"), (153.0, "сессии монтажа"), (200.0, "субтитры")]
    tiles = []
    fl = F("Montserrat-Bold", 30)
    for ts, lab in shots:
        t = s2o(ts)
        if ts < 4.3: t = ts
        fr = process(grab(o2s(t)), t)
        im = Image.fromarray(fr).resize((W // 2, H // 2))
        c = Image.new("RGB", (W // 2, H // 2 + 60), (20, 20, 20)); c.paste(im, (0, 60))
        ImageDraw.Draw(c).text((10, 30), "%d:%02d %s" % (t // 60, t % 60, lab), font=F("Montserrat-Bold", 20),
                               fill=(255, 200, 120), anchor="lm")
        tiles.append(c)
    cols = 6; tw, th = tiles[0].size
    S = Image.new("RGB", (cols * tw + (cols + 1) * 10, 2 * th + 30), (10, 10, 10))
    for i, c in enumerate(tiles): S.paste(c, (10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 10)))
    S.save(out, quality=88); print("длина ролика %.1f с, клики: %d" % (DUR, len(clicks())), out)

if __name__ == "__main__":
    if sys.argv[1] == "sketch": sketch(sys.argv[2])
    else: render(sys.argv[2])
