# ШАБЛОН стиля TECH (пример-ролик). Сцены и тексты захардкожены под тот ролик — копируй в .work/<имя>/ и меняй под новое видео.
import json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.getcwd()  # запускать из корня проекта
SRC = ROOT + "/1-исходник/VIDEO.mp4"   # ← поменять на своё видео
FD = ROOT + "/.claude/skills/montazh/fonts/"
W, H, FPS = 1080, 1920, 30
ACC = (255, 138, 31)          # тёплый оранжевый
RED = (255, 69, 58)
WHITE = (255, 255, 255)
BG = (10, 10, 13)

# ---------- вырезка ----------
START, END = 0.30, 33.13
CUTS = [(4.85, 5.15), (7.15, 8.85), (14.35, 15.95), (19.75, 20.70)]
SEGS = []
p = START
for a, b in CUTS:
    SEGS.append((p, a)); p = b
SEGS.append((p, END))
DUR = sum(b - a for a, b in SEGS)


def s2o(t):
    o = 0.0
    for a, b in SEGS:
        if t < a:
            return o
        if t <= b:
            return o + t - a
        o += b - a
    return o


def o2s(t):
    o = 0.0
    for a, b in SEGS:
        if t <= o + (b - a):
            return a + (t - o)
        o += b - a
    return SEGS[-1][1]


# ---------- слова ----------
FIX = {"монтажёрам.": "монтажёрам.", "Claude,": "Claude,", "«монтаж»": "«монтаж»"}
ACCENT_WORDS = {"6", "лет", "claude", "телефоне", "агент", "монтаж", "4", "990", "тенге", "горит", "уроки"}


def load_words():
    ws = json.load(open(os.path.dirname(__file__) + "/words.json"))
    out = []
    for w in ws:
        txt = FIX.get(w["w"], w["w"])
        s, e = w["s"], w["e"]
        if w["w"] == "6":
            s = 0.40
        out.append(dict(w=txt, s=s2o(s), e=s2o(e)))
    # склеиваем «раз -два -три» в «раз-два-три»
    res = []
    for x in out:
        if x["w"].startswith("-") and res:
            res[-1]["w"] += x["w"]; res[-1]["e"] = x["e"]
        else:
            res.append(x)
    # «4» + «990» → «4 990»
    r2 = []
    for x in res:
        if x["w"] == "990" and r2 and r2[-1]["w"] == "4":
            r2[-1]["w"] = "4 990"; r2[-1]["e"] = x["e"]
        else:
            r2.append(x)
    return r2


def font(name, size, _c={}):
    k = (name, size)
    if k not in _c:
        _c[k] = ImageFont.truetype(FD + "Montserrat-%s.ttf" % name, size)
    return _c[k]


SUB_F = ("ExtraBold", 64)
SUB_Y = 1478
SUB_MAXW = 690


def tw(f, s):
    b = f.getbbox(s)
    return b[2] - b[0]


CHUNK_TXT = ["6 лет", "я платил монтажёрам.", "А этот рилс мне", "смонтировал Claude,", "прямо у меня",
    "на телефоне.", "Паузы вырезал,", "субтитры поставил.", "Раньше было так.", "Сотни тысяч за", "один день съёмки,",
    "монтажёр опаздывает", "и запуск горит.", "Я давно мечтал,", "что мне монтаж", "делал агент.", "И сейчас",
    "так и есть.", "Напиши слово «монтаж»", "в комментариях,", "я тебе отправлю", "пошаговые уроки,",
    "после которого ты", "можешь на раз-два-три", "сделать свой", "первый монтаж.", "Стоит это всего лишь",
    "4_990 тенге.", "Пиши слово «монтаж»", "в комментариях."]
GROUPS = [len(x.split()) for x in CHUNK_TXT]


def make_chunks(words):
    out, i = [], 0
    for n in GROUPS:
        out.append(words[i:i + n]); i += n
    assert i == len(words), (i, len(words))
    res = []
    for j, c in enumerate(out):
        s = c[0]["s"] - 0.05
        e = out[j + 1][0]["s"] - 0.05 if j + 1 < len(out) else DUR
        if j + 1 < len(out):
            e = min(e, c[-1]["e"] + 0.8)
        res.append(dict(items=c, s=s, e=e, hide=(j == 0)))
    return res


def make_chunks_old(words):
    f = font(*SUB_F)
    chunks, cur = [], []
    for i, w in enumerate(words):
        if cur:
            gap = w["s"] - cur[-1]["e"]
            line = " ".join(x["w"] for x in cur + [w]).upper()
            if len(cur) >= 4 or tw(f, line) > SUB_MAXW or gap > 0.35 or cur[-1]["w"][-1] in ".,!?":
                if not (len(cur) == 1 and cur[-1]["w"][-1] not in ".!?" and tw(f, line) <= SUB_MAXW and gap < 0.35):
                    chunks.append(cur); cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    # сироты: одно слово — подцепить к соседу, если влезает
    out = []
    for c in chunks:
        if out and len(c) == 1 and len(out[-1]) < 4 and c[0]["s"] - out[-1][-1]["e"] < 0.35 \
                and tw(f, " ".join(x["w"] for x in out[-1] + c).upper()) <= SUB_MAXW:
            out[-1] = out[-1] + c
        else:
            out.append(c)
    res = []
    for i, c in enumerate(out):
        s = c[0]["s"] - 0.05
        e = out[i + 1][0]["s"] - 0.05 if i + 1 < len(out) else DUR
        e = min(e, c[-1]["e"] + 0.6)
        res.append(dict(items=c, s=s, e=max(e, s + 1.0) if i + 1 == len(out) else e))
    return res


# ---------- easing / helpers ----------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_io(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def back(x):
    x = clamp(x); c = 1.6
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def lerp(a, b, k):
    return a + (b - a) * k


# ---------- таймлайн сцен (время выхода) ----------
T = dict(
    s1=0.0, pip_in=1.62, s3=4.62, s4=6.62, full_back=11.95, cta_in=15.92,
)
W_ = {}  # время ключевых слов заполняется в init()


def init(words):
    def at(word, n=0):
        k = 0
        for x in words:
            if x["w"].lower().strip(".,«»!?") == word:
                if k == n:
                    return x["s"]
                k += 1
        raise KeyError(word)
    W_.update(
        pauzy=at("паузы"), subt=at("субтитры"), post=at("поставил"),
        sotni=at("сотни"), syomki=at("съёмки"), montazher=at("монтажёр"), opazd=at("опаздывает"),
        zapusk=at("запуск"), gorit=at("горит"),
        montazh1=at("монтаж", 1), uroki=at("уроки"), raz=at("раз-два-три"), price=at("4 990"),
        claude=at("claude"),
    )


# геометрия видео: (src rect) -> (dst rect, radius)
FULL = ((0, 0, 1080, 1920), (0, 0, 1080, 1920), 0)
PIP = ((0, 300, 1080, 1500 - 300), (250, 236, 580, 644), 40)
PIPS = ((0, 300, 1080, 1200), (330, 236, 420, 467), 36)


def mix_geo(g1, g2, k):
    s = tuple(lerp(a, b, k) for a, b in zip(g1[0], g2[0]))
    d = tuple(lerp(a, b, k) for a, b in zip(g1[1], g2[1]))
    return s, d, lerp(g1[2], g2[2], k)


def geo_at(t):
    TR = 0.45
    if t < T["pip_in"]:
        return FULL, 0.0
    if t < T["full_back"]:
        k = ease_io((t - T["pip_in"]) / TR)
        return mix_geo(FULL, PIP, k), k
    if t < T["cta_in"]:
        k = ease_io((t - T["full_back"]) / TR)
        return mix_geo(PIP, FULL, k), 1 - k
    k = ease_io((t - T["cta_in"]) / TR)
    return mix_geo(FULL, PIPS, k), k


def zoom_at(t):
    # мягкие наезды в полном кадре (якорь — рот, чтобы подбородок не уходил на субтитры)
    if t < T["pip_in"]:
        return 1.0 + 0.06 * ease_io(t / 1.6)
    if T["full_back"] <= t < T["cta_in"]:
        return 1.0 + 0.08 * ease_io((t - T["full_back"]) / (T["cta_in"] - T["full_back"]))
    return 1.0


ANCHOR = (540, 1000)


def rrect_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=int(r), fill=255)
    return m


_bg = None


def background():
    global _bg
    if _bg is None:
        im = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(im)
        for x in range(0, W, 60):
            d.line((x, 0, x, H), fill=(20, 20, 25))
        for y in range(0, H, 60):
            d.line((0, y, W, y), fill=(20, 20, 25))
        glow = Image.new("L", (W, H), 0)
        ImageDraw.Draw(glow).ellipse((140, 700, 940, 1500), fill=60)
        glow = glow.filter(ImageFilter.GaussianBlur(160))
        col = Image.new("RGB", (W, H), ACC)
        im = Image.composite(col, im, glow)
        _bg = im
    return _bg


def place_video(frame, t):
    """frame: PIL RGB 1080x1920 исходника. Возвращает холст с видео в нужной геометрии."""
    (sx, sy, sw, sh), (dx, dy, dw, dh), r = geo_at(t)[0]
    k = geo_at(t)[1]
    z = zoom_at(t)
    if z != 1.0:
        ax, ay = ANCHOR
        sx = ax - (ax - sx) / z; sy = ay - (ay - sy) / z; sw /= z; sh /= z
    crop = frame.resize((max(2, int(round(dw))), max(2, int(round(dh)))), Image.BICUBIC,
                        box=(sx, sy, sx + sw, sy + sh))
    if k <= 0.001:
        return crop.copy() if crop.size == (W, H) else crop
    canvas = background().copy()
    # затемнить фон в момент перехода (плавно)
    if k < 1:
        canvas = Image.blend(frame.resize((W, H)), canvas, k)
    # тень
    sh_ = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh_).rounded_rectangle((dx, dy + 20, dx + dw, dy + dh + 20), radius=int(r) + 10, fill=int(150 * k))
    sh_ = sh_.filter(ImageFilter.GaussianBlur(30))
    canvas = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), canvas, sh_)
    canvas.paste(crop, (int(round(dx)), int(round(dy))), rrect_mask(crop.size[0], crop.size[1], r))
    d = ImageDraw.Draw(canvas, "RGBA")
    d.rounded_rectangle((dx, dy, dx + crop.size[0] - 1, dy + crop.size[1] - 1), radius=int(r),
                        outline=(255, 255, 255, int(45 * k)), width=2)
    return canvas


# ---------- графика ----------
def text_layer(txt, f, fill, shadow=True):
    b = list(f.getbbox(txt))
    asc, desc = f.getmetrics()
    b[1], b[3] = 0, asc + desc
    w, h = b[2] - b[0] + 40, b[3] - b[1] + 40
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((20 - b[0], 26 - b[1]), txt, font=f, fill=(0, 0, 0, 170))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(8)))
        d = ImageDraw.Draw(im)
    d.text((20 - b[0], 20 - b[1]), txt, font=f, fill=fill)
    return im


def paste_scaled(canvas, layer, cx, cy, scale=1.0, alpha=1.0):
    if alpha <= 0.01:
        return
    if abs(scale - 1) > 0.005:
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))), Image.BICUBIC)
    if alpha < 1:
        a = layer.getchannel("A").point(lambda v: int(v * alpha))
        layer = layer.copy(); layer.putalpha(a)
    canvas.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def sub_layout(words):
    """слова -> (size, [(word, cx, cy, w)], box) ; 1 строка или 2 сбалансированные"""
    size = 62
    for sz in range(62, 52, -2):
        if tw(font(SUB_F[0], sz), " ".join(words)) <= SUB_MAXW - 30:
            size = sz; break
    f = font(SUB_F[0], size)
    if tw(f, " ".join(words)) <= SUB_MAXW - 30:
        lines = [words]
    else:
        size = 62; f = font(SUB_F[0], size)
        best = None
        for k in range(1, len(words)):
            l1, l2 = " ".join(words[:k]), " ".join(words[k:])
            m = max(tw(f, l1), tw(f, l2))
            if best is None or m < best[0]:
                best = (m, k)
        lines = [words[:best[1]], words[best[1]:]]
        while max(tw(f, " ".join(l)) for l in lines) > SUB_MAXW - 30 and size > 50:
            size -= 2; f = font(SUB_F[0], size)
    sp = tw(f, " ")
    lh = int(size * 1.18)
    y0 = SUB_Y - lh * (len(lines) - 1) / 2
    out, maxw = [], 0
    for li, l in enumerate(lines):
        ws = [tw(f, w) for w in l]
        tot = sum(ws) + sp * (len(l) - 1); maxw = max(maxw, tot)
        x = 540 - tot / 2
        for w, wd in zip(l, ws):
            out.append((w, x + wd / 2, y0 + li * lh, wd)); x += wd + sp
    box = (540 - maxw / 2 - 30, y0 - 46, 540 + maxw / 2 + 30, y0 + lh * (len(lines) - 1) + 46)
    return f, out, box


def draw_subs(canvas, t, chunks):
    for c in chunks:
        if not (c["s"] <= t < c["e"]) or c.get("hide"):
            continue
        words = [x["w"].upper() for x in c["items"]]
        f, lay_, box = sub_layout(words)
        full = 1 - geo_at(t)[1]
        if full > 0:
            pk = clamp((t - c["s"]) / 0.12) * clamp((c["e"] - t) / 0.12) * full
            pl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(pl).rounded_rectangle(box, radius=26, fill=(12, 12, 16, int(175 * pk)))
            canvas.alpha_composite(pl)
        out_k = clamp((c["e"] - t) / 0.12)
        for (w, cx, cy, wd), it in zip(lay_, c["items"]):
            k = ease((t - it["s"] + 0.04) / 0.16)
            if k <= 0:
                continue
            cur = it["s"] - 0.04 <= t < (it["e"] + 0.05)
            col = ACC if cur else WHITE
            lay = text_layer(w, f, col + (255,))
            paste_scaled(canvas, lay, cx, cy + 18 * (1 - k), 0.92 + 0.08 * k, k * out_k)


def draw_six(canvas, t):
    if t > T["pip_in"] + 0.1:
        return
    kin = ease((t - 0.08) / 0.30)
    kout = 1 - ease_io((t - (T["pip_in"] - 0.2)) / 0.3)
    a = kin * kout
    if a <= 0:
        return
    dim = Image.new("RGBA", (W, H), (0, 0, 0, int(115 * a)))
    canvas.alpha_composite(dim)
    sc = lerp(1.25, 1.0, kin) * (1 + 0.04 * t)
    six = text_layer("6", font("Black", 560), ACC + (255,))
    let = text_layer("ЛЕТ", font("Black", 210), WHITE + (255,))
    paste_scaled(canvas, six, 540, 760, sc, a)
    paste_scaled(canvas, let, 540, 1110, sc, ease((t - 0.25) / 0.3) * kout)


def panel_box(d, k, top=930, bottom=1390):
    x0, x1 = 90, 990
    y0 = top + 30 * (1 - k)
    d.rounded_rectangle((x0, y0, x1, bottom + 30 * (1 - k)), radius=34,
                        fill=(22, 22, 28, int(235 * k)), outline=(255, 255, 255, int(30 * k)), width=2)
    return x0, y0


def draw_check(d, cx, cy, prog, col, a):
    # круг + галочка, рисуемая штрихом
    r = 28
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col + (int(255 * a),))
    pts = [(cx - 11, cy + 1), (cx - 3, cy + 9), (cx + 12, cy - 9)]
    L1 = math.dist(pts[0], pts[1]); L2 = math.dist(pts[1], pts[2]); L = (L1 + L2) * prog
    if L <= 0:
        return
    if L <= L1:
        e = (lerp(pts[0][0], pts[1][0], L / L1), lerp(pts[0][1], pts[1][1], L / L1))
        d.line([pts[0], e], fill=(20, 20, 20, int(255 * a)), width=6)
    else:
        q = (L - L1) / L2
        e = (lerp(pts[1][0], pts[2][0], q), lerp(pts[1][1], pts[2][1], q))
        d.line([pts[0], pts[1], e], fill=(20, 20, 20, int(255 * a)), width=6, joint="curve")


def draw_agent_panel(canvas, t):
    if not (T["pip_in"] + 0.2 <= t < T["full_back"] + 0.3):
        return
    k = ease((t - T["pip_in"] - 0.25) / 0.4) * (1 - ease_io((t - T["full_back"]) / 0.3))
    if k <= 0:
        return
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    x0, y0 = panel_box(d, k)
    before = t >= T["s4"]
    # шапка
    hb = 1 - ease_io((t - T["s4"]) / 0.25) if before else 1.0
    pulse = 0.6 + 0.4 * math.sin(t * 6)
    if t < T["s4"] + 0.25:
        dotc = ACC
        title = "Claude · агент работает"
        if t >= W_["post"] + 0.4:
            title = "Claude · готово"
        a = k * hb
        d.ellipse((x0 + 44, y0 + 50, x0 + 66, y0 + 72), fill=dotc + (int(255 * a * pulse),))
        d.text((x0 + 86, y0 + 40), title, font=font("Bold", 42), fill=(255, 255, 255, int(255 * a)))
        # полоска прогресса
        pr = clamp((t - T["pip_in"]) / (W_["post"] + 0.4 - T["pip_in"]))
        d.rounded_rectangle((x0 + 44, y0 + 104, x0 + 856, y0 + 112), radius=4, fill=(255, 255, 255, int(30 * a)))
        d.rounded_rectangle((x0 + 44, y0 + 104, x0 + 44 + 812 * pr, y0 + 112), radius=4, fill=ACC + (int(255 * a),))
        items = [("Паузы вырезаны", W_["pauzy"]), ("Субтитры по слову", W_["subt"]), ("Формат 9:16", W_["post"] + 0.15)]
        for i, (txt, ts) in enumerate(items):
            kv = ease((t - T["pip_in"] - 0.5 - i * 0.15) / 0.3)
            if kv <= 0:
                continue
            ki = ease((t - ts) / 0.3)
            yy = y0 + 165 + i * 96
            cx, cy = x0 + 72, yy + 28
            d.ellipse((cx - 28, cy - 28, cx + 28, cy + 28), outline=(255, 255, 255, int(90 * a * kv)), width=3)
            if ki < 1:   # крутилка «в работе»
                ang = (t * 400 + i * 90) % 360
                d.arc((cx - 28, cy - 28, cx + 28, cy + 28), ang, ang + 90, fill=ACC + (int(255 * a * kv * (1 - ki)),), width=4)
            if ki > 0:
                draw_check(d, cx, cy, ease((t - ts - 0.1) / 0.3), ACC, a * ki)
            g = int(lerp(150, 255, ki))
            d.text((x0 + 116, yy), txt, font=font("Bold", 46), fill=(g, g, g, int(255 * a * kv)))
    if before:
        a = k * ease((t - T["s4"] - 0.15) / 0.3)
        d.ellipse((x0 + 44, y0 + 50, x0 + 66, y0 + 72), fill=RED + (int(255 * a),))
        d.text((x0 + 86, y0 + 40), "Раньше", font=font("Bold", 42), fill=(255, 255, 255, int(255 * a)))
        items = [("Сотни тысяч за день съёмки", W_["sotni"], W_["syomki"] + 0.2),
                 ("Монтажёр опаздывает", W_["montazher"], W_["opazd"] + 0.3),
                 ("Запуск горит", W_["zapusk"], W_["gorit"] + 0.15)]
        for i, (txt, ts, tx) in enumerate(items):
            ki = ease((t - ts) / 0.3)
            if ki <= 0:
                continue
            yy = y0 + 140 + i * 100
            f = font("Bold", 46)
            ks = ease((t - tx) / 0.3)
            col = (255, 255, 255, int(255 * a * ki * (1 - 0.45 * ks)))
            xt = x0 + 70 + 20 * (1 - ki)
            d.text((xt, yy), txt, font=f, fill=col)
            if ks > 0:
                wtx = tw(f, txt)
                ym = yy + 31
                d.line((xt - 6, ym, xt - 6 + (wtx + 12) * ks, ym), fill=RED + (int(255 * a),), width=7)
    canvas.alpha_composite(lay)


def comment_icon(size, col):
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    s = size
    d.rounded_rectangle((s * .06, s * .08, s * .94, s * .72), radius=int(s * .2), fill=col + (255,))
    d.polygon([(s * .26, s * .66), (s * .22, s * .92), (s * .48, s * .70)], fill=col + (255,))
    for i in range(3):
        cx = s * (.32 + i * .18)
        d.ellipse((cx - s * .05, s * .35, cx + s * .05, s * .45), fill=(20, 20, 20, 255))
    return im


def draw_cta(canvas, t):
    if t < T["cta_in"] + 0.15:
        return
    k = ease((t - T["cta_in"] - 0.2) / 0.4)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    d.text((540, 765), "НАПИШИ В КОММЕНТАРИЯХ", font=font("Bold", 34), anchor="mm",
           fill=(255, 255, 255, int(170 * k)))
    canvas.alpha_composite(lay)
    km = back((t - W_["montazh1"] + 0.05) / 0.45)
    if km > 0:
        ic = comment_icon(118, ACC)
        word = text_layer("МОНТАЖ", font("Black", 132), WHITE + (255,))
        # иконка + слово в одну строку
        tot = 118 + 24 + word.width - 40
        x0 = 540 - tot / 2
        a = clamp(km)
        paste_scaled(canvas, ic, x0 + 59, 905, lerp(0.6, 1.0, km), a)
        paste_scaled(canvas, word, x0 + 142 + (word.width - 40) / 2, 905, lerp(0.8, 1.0, km), a)
    ku = ease((t - W_["uroki"] + 0.1) / 0.35)
    if ku > 0:
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        f = font("Bold", 42); txt = "пошаговые уроки"
        wtx = tw(f, txt)
        y = 1040 + 20 * (1 - ku)
        d.rounded_rectangle((540 - wtx / 2 - 30, y - 34, 540 + wtx / 2 + 30, y + 34), radius=34,
                            fill=(255, 255, 255, int(28 * ku)), outline=(255, 255, 255, int(60 * ku)), width=2)
        d.text((540, y), txt, font=f, anchor="mm", fill=(255, 255, 255, int(255 * ku)))
        canvas.alpha_composite(lay)
    kp = back((t - W_["price"] + 0.05) / 0.45)
    if kp > 0:
        pr = text_layer("4 990 ₸", font("Black", 130), ACC + (255,))
        paste_scaled(canvas, pr, 540, 1215, lerp(0.7, 1.0, kp), clamp(kp))


def compose(frame_rgb, t, chunks):
    base = place_video(frame_rgb, t).convert("RGBA")
    # мягкий градиент снизу под субтитры (только полный кадр)
    if geo_at(t)[1] < 1:
        g = _grad()
        if geo_at(t)[1] > 0:
            g = g.copy(); g.putalpha(g.getchannel("A").point(lambda v: int(v * (1 - geo_at(t)[1]))))
        base.alpha_composite(g)
    draw_six(base, t)
    draw_agent_panel(base, t)
    draw_cta(base, t)
    draw_subs(base, t, chunks)
    return base.convert("RGB")


_g = None


def _grad():
    global _g
    if _g is None:
        a = np.zeros((H, W), np.uint8)
        for y in range(1300, H):
            a[y, :] = int(150 * clamp((y - 1300) / 260) ** 1.3)
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); im.putalpha(Image.fromarray(a))
        _g = im
    return _g


VF_HDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
          "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,"
          "scale=1080:1920:flags=bicubic+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv:out_range=full,format=rgb24")


def grab(ts):
    p = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % ts, "-i", SRC, "-frames:v", "1",
                        "-vf", VF_HDR, "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    return Image.frombytes("RGB", (W, H), p.stdout[:W * H * 3])


def setup():
    words = load_words()
    init(words)
    return words, make_chunks(words)


if __name__ == "__main__":
    words, chunks = setup()
    print("DUR %.2f" % DUR)
    for c in chunks:
        print("%.2f-%.2f  %s" % (c["s"], c["e"], " ".join(x["w"] for x in c["items"])))
    print(W_)
