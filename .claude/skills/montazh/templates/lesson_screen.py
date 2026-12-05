#!/usr/bin/env python3
# Монтаж урока (запись экрана): размытие, заставка, оранжевые субтитры по слову, плашка, щелчки, шумодав.
import json, os, subprocess, sys, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = "/home/user/montazh-start"
SRC = ROOT + "/1-исходник/video1.mp4"
FD = ROOT + "/.claude/skills/montazh/fonts/"
W, H, FPS, SR = 882, 1920, 30, 48000
OR = (255, 138, 31)
END = 159.3
CUTS = [[6.19, 6.86], [14.5, 16.86], [40.53, 41.34], [52.76, 54.3], [56.62, 60.15], [90.32, 92.22],
        [117.0, 125.7], [132.35, 132.79], [135.52, 136.34], [150.46, 151.0]]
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
FIX = {"clod": "Claude", "гитхаб": "GitHub", "safari": "Safari", "сафари": "Safari", "google": "Google",
       "apple": "Apple", "приват": "Private", "крейте": "Create", "abc": "A, B, C", "тех": "TECH",
       "репозитары": "репозитории", "репозитария": "репозитория", "репозитарий": "репозиторий",
       "телеграме": "Телеграме", "самоавтоматически": "само автоматически"}
words = json.load(open(ROOT + "/.work/video1/plan.json"))["words"]
ws = []
skip = set()
for i, w in enumerate(words):
    if i in skip: continue
    t = w["w"]
    if t == "не" and i + 1 < len(words) and words[i + 1]["w"] == "он" and 139 < w["s"] < 140:
        ws.append(dict(w="неон", s=w["s"], e=words[i + 1]["e"])); skip.add(i + 1); continue
    if t in ("пол", "след"): continue          # запинки
    t = FIX.get(t, t)
    ws.append(dict(w=t, s=w["s"], e=min(w["e"], w["s"] + 1.2)))
# убрать слова, попавшие в вырезки, перевести в время ролика
out = []
for w in ws:
    mid = w["s"] + 0.05
    if any(a <= mid < b for a, b in CUTS) or w["s"] >= END: continue
    out.append(dict(w=w["w"], s=s2o(w["s"]), e=s2o(min(w["e"], END))))
WS = out
INTRO = 4.0   # заставка, субтитры начинаются после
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
    d.text((W / 2, y1 - 50), "Добро", font=f1, fill=(255, 255, 255, int(255 * a2)), anchor="mm")
    d.text((W / 2, y1 + 50), "пожаловать", font=f1, fill=(255, 255, 255, int(255 * a2)), anchor="mm")
    # оранжевая линия растёт
    lw = int(260 * ease((t - 0.9) / 0.6)) * (1 if fade_out > 0.02 else 0)
    if lw > 2:
        d.rounded_rectangle((W / 2 - lw / 2, cy + 128, W / 2 + lw / 2, cy + 136), radius=4,
                            fill=OR + (int(255 * fade_out),))
    f2 = F("Montserrat-Medium", 36)
    d.text((W / 2, cy + 190 + 20 * (1 - a3)), "Урок 1 · Регистрация в GitHub", font=f2,
           fill=(235, 235, 235, int(255 * a3)), anchor="mm")
    return np.array(im)

# ---------- плашка Telegram ----------
TG_S, TG_E = s2o(76.6), s2o(83.2)
def tg_layer(t):
    a = min(1, (t - TG_S) / 0.25, (TG_E - t) / 0.25)
    if a <= 0: return None, 0
    pw, ph = 720, 190
    im = Image.new("RGBA", (pw + 40, ph + 40), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle((20, 20, 20 + pw, 20 + ph), radius=28, fill=(18, 18, 22, 225), outline=OR + (255,), width=3)
    # замок
    cx, cy = 20 + 70, 20 + ph / 2
    d.rounded_rectangle((cx - 26, cy - 6, cx + 26, cy + 34), radius=7, fill=OR + (255,))
    d.arc((cx - 18, cy - 38, cx + 18, cy + 6), 180, 360, fill=OR + (255,), width=7)
    d.line((cx - 18, cy - 16, cx - 18, cy - 4), fill=OR + (255,), width=7)
    d.line((cx + 18, cy - 16, cx + 18, cy - 4), fill=OR + (255,), width=7)
    d.ellipse((cx - 6, cy + 6, cx + 6, cy + 18), fill=(18, 18, 22, 255))
    fb = F("Montserrat-Bold", 34); fm = F("Montserrat-Medium", 28)
    d.text((20 + 135, cy - 30), "Канал кажется пустым", font=fb, fill=(255, 255, 255, 255), anchor="lm")
    d.text((20 + 135, cy + 22), "стоит запрет копирования", font=fm, fill=(255, 196, 140, 255), anchor="lm")
    d.text((20 + 135, cy + 58), "внутри всё есть", font=F("Montserrat-Medium", 24), fill=(190, 190, 190, 255), anchor="lm")
    return np.array(im), a

# ---------- размытие домашнего экрана ----------
DISK = (655, 395, 840, 610); SAFARI = (355, 1685, 525, 1855)
CLAUDE = (345, 610, 535, 820); CLAUDE_MENU = (165, 790, 720, 1765)
def keep_rects(ts):
    if ts < 7.85: return [DISK]                      # домашний экран
    if ts < 11.25: return [DISK]                     # меню Диска (файлы размыть)
    if ts < 12.45: return []                         # открывается папка
    if ts < 14.3: return [CLAUDE]                    # папка
    if ts < 16.4: return [CLAUDE] if ts < 14.35 else []       # меню Claude
    if ts < 19.85: return [SAFARI]                   # домашний экран → Safari
    return None                                      # дальше без размытия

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
    if keep is not None or t < INTRO:
        small = cv2.resize(fr, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        bl = cv2.resize(cv2.GaussianBlur(small, (0, 0), 9), (W, H), interpolation=cv2.INTER_LINEAR)
        base = fr
        if keep is not None:
            m = mask_for(tuple(keep))
            base = (fr.astype(np.float32) * m + bl.astype(np.float32) * (1 - m)).astype(np.uint8)
        if t < INTRO:
            k = 1.0 if t < INTRO - 0.5 else (INTRO - t) / 0.5
            base = (base.astype(np.float32) * (1 - k) + bl.astype(np.float32) * 0.45 * k).clip(0, 255).astype(np.uint8)
        fr = base
    if t < INTRO: blend(fr, intro_layer(t), 0, 0, 1)
    if TG_S <= t <= TG_E:
        lay, a = tg_layer(t)
        if lay is not None:
            y = int(840 + 20 * (1 - a)); blend(fr, lay, (W - lay.shape[1]) // 2, y, a)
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
    d = np.load(ROOT + "/.work/video1/diff.npy"); ev, last = [], -9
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
    i = int(TG_S * SR); mix[i:i + len(T)] += T * .25 * pk; S2 = swish_snd(.3); mix[i:i + len(S2)] += S2 * .06 * pk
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
    wd = ROOT + "/.work/video1"
    mn = audio(wd)
    vp, vl = [], []
    for i, (a, b) in enumerate(SEGS):
        vp.append("[0:v]trim=%.4f:%.4f,setpts=PTS-STARTPTS[v%d]" % (a, b, i)); vl.append("[v%d]" % i)
    vfc = ";".join(vp) + ";" + "".join(vl) + "concat=n=%d:v=1:a=0,fps=30,format=rgb24[vo]" % len(vl)
    N = int(round(DUR * FPS))
    kbps = int(min(10000, (max_mb * 8 * 1024 * 0.92) / DUR - 192))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-filter_complex", vfc, "-map", "[vo]",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                            "-r", str(FPS), "-i", "-", "-i", mn, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                            "-preset", "medium", "-b:v", "%dk" % kbps, "-maxrate", "%dk" % int(kbps * 1.5),
                            "-bufsize", "%dk" % (kbps * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    n = 0
    while n < N:
        b = dec.stdout.read(W * H * 3)
        if len(b) < W * H * 3: break
        fr = np.frombuffer(b, np.uint8).reshape(H, W, 3).copy()
        enc.stdin.write(process(fr, n / FPS).tobytes()); n += 1
        if n % 600 == 0: print("кадров", n, "/", N, flush=True)
    enc.stdin.close(); enc.wait(); dec.terminate()
    print("ГОТОВО", out, "%.1f с" % DUR)

def sketch(out):
    shots = [(0.9, "заставка"), (2.2, "заставка"), (5.0, "размытие: виден только Диск"),
             (9.0, "меню Диска размыто"), (13.0, "в папке виден только Claude"), (18.6, "виден только Safari"),
             (30.0, "субтитры"), (79.0, "плашка на канале"), (110.0, "субтитры над клавиатурой"), (146.0, "субтитры")]
    tiles = []
    fl = F("Montserrat-Bold", 30)
    for ts, lab in shots:
        t = s2o(ts)
        if ts < 4: t = ts
        fr = process(grab(o2s(t)), t)
        im = Image.fromarray(fr).resize((W // 2, H // 2))
        c = Image.new("RGB", (W // 2, H // 2 + 60), (20, 20, 20)); c.paste(im, (0, 60))
        ImageDraw.Draw(c).text((10, 30), "%d:%02d %s" % (t // 60, t % 60, lab), font=F("Montserrat-Bold", 20),
                               fill=(255, 200, 120), anchor="lm")
        tiles.append(c)
    cols = 5; tw, th = tiles[0].size
    S = Image.new("RGB", (cols * tw + (cols + 1) * 10, 2 * th + 30), (10, 10, 10))
    for i, c in enumerate(tiles): S.paste(c, (10 + (i % cols) * (tw + 10), 10 + (i // cols) * (th + 10)))
    S.save(out, quality=88); print("длина ролика %.1f с, клики: %d" % (DUR, len(clicks())), out)

if __name__ == "__main__":
    if sys.argv[1] == "sketch": sketch(sys.argv[2])
    else: render(sys.argv[2])
