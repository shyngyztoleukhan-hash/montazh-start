#!/usr/bin/env python3
# Ролик-промо 40–50 с из записи экрана: лучшие куски, размытие личного, оранжевые субтитры,
# заголовок-крючок, два призыва «4 990 · пишите МОНТАЖ» на размытом экране, щелчки, шумодав.
import json, os, re, subprocess, sys, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

ROOT = "/home/user/montazh-start"
SRC = ROOT + "/1-исходник/video4.mp4"
WD = ROOT + "/.work/video4"
FD = ROOT + "/.claude/skills/montazh/fonts/"
W, H, FPS, SR = 882, 1920, 30, 48000
OR = (255, 138, 31)
def F(name, size): return ImageFont.truetype(FD + name + ".ttf", size)

# куски исходника (слова — индексы; границы берутся по словам)
PIECES = [(0, 7), (8, 15),            # хук
          (64, 67),                   # «Четыре вида шаблона монтажа»
          (111, 115), (116, 121), (124, 127),   # «я могу зайти в Инстаграм. Например, я скачал пару роликов людей, видео, которые мне понравились»
          (142, 147), (148, 153),     # «Я беру этот ролик, скачиваю. Потом условно скачиваю в Google Диск»
          (154, 172),                 # «И потом даю команду … сохрани себе этот стиль монтажа»
          (234, 247),                 # «Он вначале отправляет раскадровку … потом он тебе делает»
          (273, 287),                 # «Просто вот, видите, пиши OK, я запущу раскадровку … раскадровку отправляет»
          (297, 301), (303, 306), (308, 311), (312, 318),   # «вот здесь я ролик загрузил, открывая доступ к нему, и вот прошу сделать: Сохрани стиль монтажа для показа кейсов учеников»
          (320, 324),                 # «и он это себе сохранит»
          (333, 346),                 # призыв 1
          (403, 408),                 # «Он уже сохраняет стиль этого рилса»
          (437, 445),                 # «Я могу монтаж делать 3-4 рилса в день»
          (475, 477),                 # «Сейчас ждём монтаж»
          (479, 499),                 # «наш рилс готов» + сам рилс + «Классный, да, монтаж? …»
          (503, 512)]                 # призыв 2
NOTRIM = {(479, 499)}                 # рилс играет целиком, без вырезки пауз
NOSUB = set(range(482, 489))          # звук самого рилса — свои субтитры не ставим
TAIL = 1.6                            # держим последний кадр призыва
FIX = {"клоде": "Claude", "клод": "Claude", "кладе": "Claude", "словно": "условно", "disk": "Диск",
       "наша": "наш", "запирается": "забирается", "490": "4990", "все": "всю", "пополняет": "выполняет"}
SKIP = {146, 238, 281, 284}   # «да»
raw = json.load(open(WD + "/plan.json"))["words"]
raw[480]["w"] = "рилс"; raw[408]["w"] = "рилса"; raw[443]["w"] = "рилса"; raw[441]["w"] = "3-4"; raw[442]["w"] = ""
def clean(t):
    t = re.sub(r"[«».,!?…:;]", "", t).strip()
    return FIX.get(t.lower(), t)

# ---------- таймлайн ----------
SEGS, WSRC = [], []
for a, b in PIECES:
    ws = [raw[i] for i in range(a, b + 1) if i not in SKIP]
    s0 = max(0, ws[0]["s"] - 0.08)
    for i, w in enumerate(ws):
        e = min(w["e"], w["s"] + 1.0)
        nxt = ws[i + 1]["s"] if i + 1 < len(ws) else None
        if (a, b) not in NOTRIM and nxt is not None and (nxt - e > 0.4 or raw.index(ws[i + 1]) - raw.index(w) > 1):   # пауза / выкинутое слово
            g = 0.1 if nxt - e > 0.4 else 0.03
            SEGS.append((s0, e + g)); s0 = nxt - g
        if raw.index(w) not in NOSUB: WSRC.append(dict(w=clean(w["w"]), s=w["s"], e=e))
    SEGS.append((s0, ws[-1]["e"] + (TAIL if (a, b) == PIECES[-1] else 0.12)))
WSRC = [w for w in WSRC if w["w"]]
# правки по смыслу распознавания: «все работу» → «всю работу»
for i, w in enumerate(WSRC):
    if w["w"] == "всю" and not (i + 1 < len(WSRC) and WSRC[i + 1]["w"] == "работу"): w["w"] = "все"
DUR = sum(b - a for a, b in SEGS)

def s2o(t):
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
JOINS = []
acc = 0
for i, (a, b) in enumerate(SEGS):
    if i and abs(SEGS[i - 1][1] - a) > 2: JOINS.append(acc)   # склейка разных кусков
    acc += b - a

WS = [dict(w=w["w"], s=s2o(w["s"]), e=s2o(w["e"])) for w in WSRC]
CH, cur = [], []
for i, w in enumerate(WS):
    if cur and (w["s"] - WS[cur[-1]]["e"] > 0.35 or len(cur) >= 4 or
                sum(len(WS[k]["w"]) + 1 for k in cur) + len(w["w"]) > 22):
        CH.append(cur); cur = []
    cur.append(i)
if cur: CH.append(cur)

# ---------- субтитры ----------
SUBF = F("Montserrat-Bold", 36); SUB_Y = 1590
_c = {}
def sub_layer(ci, nvis):
    key = (ci, nvis)
    if key in _c: return _c[key]
    txt = [WS[k]["w"] for k in CH[ci]]
    d = ImageDraw.Draw(Image.new("RGB", (1, 1))); sp = 11
    wd = [d.textlength(t, font=SUBF) for t in txt]
    pw, ph = int(sum(wd) + sp * (len(txt) - 1) + 46), 64
    im = Image.new("RGBA", (pw + 20, ph + 20), (0, 0, 0, 0)); dd = ImageDraw.Draw(im)
    dd.rounded_rectangle((10, 10, 10 + pw, 10 + ph), radius=18, fill=(10, 10, 12, 240))
    x = 33
    for j, t in enumerate(txt):
        if j < nvis:
            dd.text((x, 10 + ph / 2), t, font=SUBF, fill=OR + (255,) if j == nvis - 1 else (255, 196, 140, 235), anchor="lm")
        x += wd[j] + sp
    _c[key] = np.array(im); return _c[key]
def sub_at(t):
    for ci, idx in enumerate(CH):
        s, e = WS[idx[0]]["s"], WS[idx[-1]]["e"] + 0.2
        if ci + 1 < len(CH): e = min(e, WS[CH[ci + 1][0]]["s"])
        if s - 0.05 <= t < e:
            nvis = max(1, sum(1 for k in idx if WS[k]["s"] - 0.05 <= t))
            return sub_layer(ci, nvis), min(1, (t - s) / 0.1)
    return None, 0

def _ease(x): x = max(0, min(1, x)); return 1 - (1 - x) ** 3
def _back(x):
    x = max(0, min(1, x)); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2

# ---------- крючок сверху (его слова) ----------
HOOK_E = s2o(raw[7]["e"]) + 0.3
def hook_layer(t):
    a = min(_ease(t / 0.35), _ease((HOOK_E - t) / 0.3))
    if a <= 0: return None
    im = Image.new("RGBA", (W, 330), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    s = _back(t / 0.45)
    f1 = F("Montserrat-Black", int(64 * (0.85 + 0.15 * s)))
    d.rounded_rectangle((60, 40, W - 60, 300), radius=36, fill=(10, 10, 12, int(225 * a)))
    d.text((W / 2, 120), "Как я делаю", font=f1, fill=(255, 255, 255, int(255 * a)), anchor="mm")
    d.text((W / 2, 205), "монтаж в Claude", font=f1, fill=OR + (int(255 * a),), anchor="mm")
    d.text((W / 2, 268), "с телефона", font=F("Montserrat-Medium", 30), fill=(220, 220, 220, int(255 * a)), anchor="mm")
    return np.array(im)

# ---------- призывы ----------
def wt(i): return s2o(raw[i]["s"])
CTAS = [dict(s=wt(333) - 0.1, e=s2o(raw[346]["e"]) + 0.15,
             items=[("price", wt(336)), ("word", wt(337)), ("extra", wt(342))]),
        dict(s=wt(503) - 0.1, e=DUR + 1,
             items=[("word", wt(503)), ("learn", wt(509)), ("price", wt(512))])]
def cta_draw(fr, t, C):
    a = min(_ease((t - C["s"]) / 0.3), _ease((C["e"] - t) / 0.3))
    if a <= 0: return fr
    small = cv2.resize(fr, (W // 6, H // 6), interpolation=cv2.INTER_AREA)
    bl = cv2.resize(cv2.GaussianBlur(small, (0, 0), 6), (W, H), interpolation=cv2.INTER_LINEAR).astype(np.float32) * 0.42
    fr = (fr.astype(np.float32) * (1 - a) + bl * a).astype(np.uint8)
    im = Image.new("RGBA", (W, 900), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    def k(tt): return _back((t - tt) / 0.4) if t >= tt else 0
    y = 40
    d.text((W / 2, y + 20), "ОБУЧЕНИЕ МОНТАЖУ В CLAUDE", font=F("Montserrat-Bold", 30), fill=OR + (int(255 * a),), anchor="mm")
    for kind, tt in C["items"]:
        s = k(tt)
        if s <= 0: continue
        al = int(255 * a * min(1, (t - tt) / 0.15))
        if kind == "price":
            d.text((W / 2, 200), "4 990 ₸", font=F("Montserrat-Black", int(150 * (0.6 + 0.4 * s))),
                   fill=(255, 255, 255, al), anchor="mm")
        elif kind == "word":
            d.text((W / 2, 340), "пишите в директ слово", font=F("Montserrat-Medium", 38), fill=(235, 235, 235, al), anchor="mm")
            fw = F("Montserrat-Black", int(96 * (0.6 + 0.4 * s)))
            tw = d.textlength("МОНТАЖ", font=fw)
            d.rounded_rectangle((W / 2 - tw / 2 - 40, 390, W / 2 + tw / 2 + 40, 520), radius=34, fill=OR + (al,))
            d.text((W / 2, 455), "МОНТАЖ", font=fw, fill=(15, 15, 18, al), anchor="mm")
        elif kind == "extra":
            d.text((W / 2, 600), "3 урока + шаблоны", font=F("Montserrat-Bold", 46), fill=(255, 196, 140, al), anchor="mm")
        elif kind == "learn":
            d.text((W / 2, 600), "и забирайте обучение", font=F("Montserrat-Bold", 46), fill=(255, 196, 140, al), anchor="mm")
    blend(fr, np.array(im), 0, 560, 1)
    return fr

# ---------- размытие личного ----------
CLAUDE = (355, 620, 525, 828)
LIST = (0, 485, W - 110, 1740)
PRIV = [(0.0, 3.0, ("keep", [])),
        (84.0, 89.0, ("keep", [])), (89.0, 93.0, ("rect", [(0, 0, W, 470)])), (96.0, 97.3, ("keep", [])),
        (179.0, 181.3, ("keep", [])), (181.3, 182.3, ("rect", [(0, 485, W, 1740)])), (182.3, 183.4, ("rect", [(0, 640, W, 1740)])),
        (183.4, 185.3, ("rect", [(0, 640, W, 1010)])), (185.3, 188.0, ("rect", [(0, 780, W, 980)])), (99.0, 104.0, ("rect", [(0, 1570, W, 1900)])), (3.0, 3.45, ("keep", [CLAUDE])), (3.45, 12.6, ("side", None)),
        (104.0, 106.4, ("keep", [])), (106.4, 109.8, ("keep", [])), (109.8, 112.4, ("rect", [LIST])),
        (112.4, 114.0, ("rect", [(0, 250, W, H)])), (114.0, 117.2, ("keep", [])), (117.2, 121.0, ("rect", [LIST])), (191.8, 193.0, ("keep", []))]
TPL = [cv2.resize(cv2.cvtColor(cv2.imread(WD + "/tpl_%s.png" % n), cv2.COLOR_BGR2GRAY), None, fx=.5, fy=.5) for n in ("scen", "mont")]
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
    if pv is not None:
        small = cv2.resize(fr, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        bl = cv2.resize(cv2.GaussianBlur(small, (0, 0), 9), (W, H), interpolation=cv2.INTER_LINEAR)
        if pv[0] == "keep":
            m = mask_for(tuple(pv[1])); fr = (fr.astype(np.float32) * m + bl.astype(np.float32) * (1 - m)).astype(np.uint8)
        elif pv[0] == "rect":
            fr = fr.copy()
            for (x0, y0, x1, y1) in pv[1]: fr[y0:y1, x0:x1] = bl[y0:y1, x0:x1]
        else:   # боковая панель Claude: размыть всё ниже заголовка, кроме строк про монтаж
            out = fr.copy(); out[190:1800, 0:800] = bl[190:1800, 0:800]
            g = cv2.cvtColor(cv2.resize(fr, (W // 2, H // 2)), cv2.COLOR_RGB2GRAY)
            for tp in TPL:
                r = cv2.matchTemplate(g, tp, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(r)
                if mx > 0.75:
                    y = loc[1] * 2; out[max(0, y - 18):y + 70, 0:800] = fr[max(0, y - 18):y + 70, 0:800]
            fr = out
    if t < HOOK_E:
        lay = hook_layer(t)
        if lay is not None: blend(fr, lay, 0, 170, 1)
    for C in CTAS:
        if C["s"] <= t <= C["e"]: fr = cta_draw(fr, t, C)
    lay, a = sub_at(t)
    if lay is not None:
        blend(fr, lay, (W - lay.shape[1]) // 2, SUB_Y - lay.shape[0] // 2 + int(8 * (1 - a)), a)
    return fr

def grab(ts):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % ts, "-i", SRC, "-frames:v", "1", "-f", "rawvideo",
                        "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(r, np.uint8).reshape(H, W, 3).copy()

# ---------- звук ----------
def tick_snd():
    n = int(.05 * SR); t = np.arange(n) / SR
    env = np.minimum(t / .0008, 1) * np.exp(-t / .009)
    nz = np.convolve(np.random.default_rng(3).standard_normal(n), [1, -1], "same")
    return (np.sin(2 * np.pi * 3400 * t) * .5 + nz * .25) * env
def ding_snd():
    n = int(.35 * SR); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 1760 * t) * .6 + np.sin(2 * np.pi * 2640 * t) * .3) * np.minimum(t / .002, 1) * np.exp(-t / .09)
def swish_snd(L=.5):
    n = int(L * SR); x = np.random.default_rng(1).standard_normal(n)
    y = np.convolve(x, np.ones(25) / 25, "same"); return y / np.abs(y).max() * np.sin(np.pi * np.arange(n) / n) ** 2
def clicks():
    d = np.load(WD + "/diff.npy"); ev, last = [], -9
    for i, v in enumerate(d):
        ts = i / 30
        if v > 6 and ts - last > 0.9 and any(a + 0.1 <= ts < b - 0.1 for a, b in SEGS):
            o = s2o(ts)
            if not any(C["s"] - 0.3 <= o <= C["e"] for C in CTAS): ev.append(o - 0.04); last = ts
    return ev

def audio():
    full = WD + "/full.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", SRC, "-af", "highpass=f=80,afftdn=nf=-30:nr=18:tn=1,lowpass=f=12000",
                    "-ac", "1", "-ar", str(SR), "-c:a", "pcm_s16le", full], check=True)
    with wave.open(full) as w:
        src = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    L = int(DUR * SR) + 1; voice = np.zeros(L, np.float32); fd = int(.015 * SR)
    for a, b in SEGS:
        o = int(s2o(a) * SR); x = src[int(a * SR):int(b * SR)].copy(); n = min(len(x), L - o)
        if n <= 0: continue
        x = x[:n]; f = min(fd, n // 2); x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f); voice[o:o + n] += x
    g = np.full(L, 0.1, np.float32)
    for w in WS: g[max(0, int((w["s"] - .06) * SR)):min(L, int((w["e"] + .08) * SR))] = 1
    g[int(s2o(raw[479]["s"]) * SR):int(s2o(raw[499]["e"]) * SR)] = 1
    k = int(.04 * SR); voice *= np.convolve(g, np.ones(k) / k, "same")
    pk = np.abs(voice).max() + 1e-6; mix = voice.copy()
    T, D, S = tick_snd(), ding_snd(), swish_snd(.45)
    def put(snd, tt, gain):
        i = int(max(0, tt) * SR); n = max(0, min(len(snd), L - i)); mix[i:i + n] += snd[:n] * gain * pk
    for c in clicks(): put(T, c, .22)
    for j in JOINS: put(S, j - .1, .05)
    put(S, 0.0, .08); put(D, 0.25, .12)
    for C in CTAS:
        put(S, C["s"], .10)
        for kind, tt in C["items"]: put(D if kind in ("price", "word") else T, tt, .16 if kind in ("price", "word") else .25)
    mix = np.clip(mix, -.98, .98); mw = WD + "/mix.wav"
    with wave.open(mw, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", mw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1]); mn = WD + "/mixn.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mw, "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
                    % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"]),
                    "-ar", str(SR), "-c:a", "pcm_s16le", mn], check=True)
    os.remove(full); return mn

def render(out):
    mn = audio(); N = int(round(DUR * FPS))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-vf", "fps=30", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
                            "-r", str(FPS), "-i", "-", "-i", mn, "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
                            "-preset", "medium", "-crf", "18", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    n = 0; si = -1; b = b""
    while n < N:
        want = int(round(o2s(n / FPS) * FPS))
        while si < want:
            b = dec.stdout.read(W * H * 3); si += 1
            if len(b) < W * H * 3: break
        if len(b) < W * H * 3: break
        enc.stdin.write(process(np.frombuffer(b, np.uint8).reshape(H, W, 3).copy(), n / FPS).tobytes()); n += 1
    enc.stdin.close(); enc.wait(); dec.terminate(); print("ГОТОВО", out, "%.1f с" % DUR)

def sketch(out, times):
    tiles = []
    for t in times:
        im = Image.fromarray(process(grab(o2s(t)), t)).resize((W // 3, H // 3))
        c = Image.new("RGB", (W // 3, H // 3 + 40), (20, 20, 20)); c.paste(im, (0, 40))
        ImageDraw.Draw(c).text((8, 20), "%.1f" % t, font=F("Montserrat-Bold", 18), fill=(255, 200, 120), anchor="lm"); tiles.append(c)
    cols = 8; tw, th = tiles[0].size; rows = (len(tiles) + cols - 1) // cols
    S = Image.new("RGB", (cols * tw, rows * th), (10, 10, 10))
    for i, c in enumerate(tiles): S.paste(c, ((i % cols) * tw, (i // cols) * th))
    S.save(out, quality=85)

if __name__ == "__main__":
    if sys.argv[1] == "info":
        print("длина %.1f" % DUR); print(" ".join(w["w"] for w in WS)); print([round(j, 1) for j in JOINS]);
        print([(round(C["s"], 1), round(C["e"], 1)) for C in CTAS])
    elif sys.argv[1] == "sketch": sketch(sys.argv[2], [float(x) for x in sys.argv[3:]])
    else: render(sys.argv[2])
