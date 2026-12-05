"""Панели «экран пополам»: сверху тёмная панель с карточками, снизу человек, субтитры на стыке.

Элемент plan.json (времена — секунды исходника):
{"kind": "panel", "s": 9.0, "e": 14.2, "type": "cards" | "check" | "stat", ...}

  cards: "items": [{"title": "Айтишник", "sub": "1 млн ₸/мес", "icon": "code", "t": 9.2, "x": 9.8}, ...]   # x — когда зачеркнуть (необяз.)
  check: "title": "Собрал один *через ИИ*", "items": [{"text": "Сайт", "icon": "code", "t": 9.3}, ...]     # *…* — цветом
  stat:  "brand": "мой курс", "badge": "ноябрь",
         "rows": [{"label": "Выручка", "sub": "241 оплата", "value": "2 258 259 ₸", "t": 9.4, "big": true}, ...]

Иконки: code, target, camera, clock, money, phone, star, user, check, chart, cut, text.
"""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
SEAM = 900            # граница панели и видео
SUB_Y = 880           # субтитры на стыке
TR = 0.35             # длительность перехода


def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def eio(x): x = clamp(x); return x * x * (3 - 2 * x)


_bg = None


def background():
    global _bg
    if _bg is None:
        y = np.linspace(0, 1, SEAM)[:, None]; x = np.linspace(0, 1, W)[None, :]
        base = np.zeros((SEAM, W, 3), np.float32) + np.array([12, 11, 18], np.float32)
        glow = np.exp(-(((x - 0.15) / 0.9) ** 2 + ((y - 0.0) / 0.45) ** 2))[..., None]
        base += glow * (np.array([58, 40, 190], np.float32) - base) * 0.9
        _bg = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    return _bg


def progress(el, t):
    """0 — обычный кадр, 1 — экран пополам"""
    return eio((t - el["s"]) / TR) * (1 - eio((t - el["e"]) / TR))


def layout(frame, el, t, face_top, chin=None):
    """frame: RGB 1080x1920 (уже с учётом зума). Возвращает RGBA-холст."""
    k = progress(el, t)
    # окно источника высотой (H - SEAM): подбородок с запасом внизу, макушка — как поместится
    src_top = face_top - 70
    if chin is not None:
        src_top = max(min(src_top, chin + 60 - (H - SEAM)), chin + 60 - (H - SEAM))
    src_top = clamp(src_top, 0, SEAM)
    sy0 = src_top * k; sy1 = H - (H - (src_top + (H - SEAM))) * k
    dy0 = SEAM * k
    vid = frame.resize((W, int(round(H - dy0))), Image.BICUBIC, box=(0, sy0, W, sy1))
    cv = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    if k > 0.001:
        top = background().copy()
        # панель «приезжает» сверху
        cv.alpha_composite(top, (0, int(-SEAM * (1 - k))))
    cv.paste(vid, (0, int(round(dy0))))
    if k > 0.001:   # мягкая тень на стыке
        sh = Image.new("RGBA", (W, 60), (0, 0, 0, 0)); d = ImageDraw.Draw(sh)
        for i in range(60): d.line((0, i, W, i), fill=(0, 0, 0, int(120 * (1 - i / 60) * k)))
        cv.alpha_composite(sh, (0, int(dy0)))
    return cv, k


# ---------------- иконки (линейные, белые) ----------------
def icon(d, kind, cx, cy, s, col, w=6):
    r = s / 2
    if kind == "code":
        d.line([(cx - r * .2, cy - r * .55), (cx - r * .75, cy), (cx - r * .2, cy + r * .55)], fill=col, width=w, joint="curve")
        d.line([(cx + r * .2, cy - r * .55), (cx + r * .75, cy), (cx + r * .2, cy + r * .55)], fill=col, width=w, joint="curve")
    elif kind == "target":
        for q in (0.9, 0.5): d.ellipse((cx - r * q, cy - r * q, cx + r * q, cy + r * q), outline=col, width=w)
    elif kind == "camera":
        d.rounded_rectangle((cx - r * .9, cy - r * .5, cx + r * .35, cy + r * .5), radius=int(r * .2), outline=col, width=w)
        d.polygon([(cx + r * .4, cy - r * .1), (cx + r * .9, cy - r * .45), (cx + r * .9, cy + r * .45), (cx + r * .4, cy + r * .1)], outline=col, width=w)
    elif kind == "clock":
        d.ellipse((cx - r * .85, cy - r * .85, cx + r * .85, cy + r * .85), outline=col, width=w)
        d.line([(cx, cy - r * .5), (cx, cy), (cx + r * .4, cy + r * .2)], fill=col, width=w, joint="curve")
    elif kind == "money":
        d.ellipse((cx - r * .85, cy - r * .85, cx + r * .85, cy + r * .85), outline=col, width=w)
        d.line([(cx - r * .35, cy - r * .4), (cx + r * .35, cy - r * .4)], fill=col, width=w)
        d.line([(cx - r * .35, cy - r * .15), (cx + r * .35, cy - r * .15)], fill=col, width=w)
        d.line([(cx, cy - r * .15), (cx, cy + r * .5)], fill=col, width=w)
    elif kind == "phone":
        d.rounded_rectangle((cx - r * .5, cy - r * .9, cx + r * .5, cy + r * .9), radius=int(r * .2), outline=col, width=w)
        d.line([(cx - r * .15, cy + r * .6), (cx + r * .15, cy + r * .6)], fill=col, width=w)
    elif kind == "star":
        pts = [(cx + r * .9 * math.cos(math.radians(-90 + i * 36)) * (1 if i % 2 == 0 else .45),
                cy + r * .9 * math.sin(math.radians(-90 + i * 36)) * (1 if i % 2 == 0 else .45)) for i in range(10)]
        d.polygon(pts, outline=col, width=w)
    elif kind == "user":
        d.ellipse((cx - r * .35, cy - r * .85, cx + r * .35, cy - r * .15), outline=col, width=w)
        d.arc((cx - r * .8, cy - r * .05, cx + r * .8, cy + r * 1.4), 200, 340, fill=col, width=w)
    elif kind == "check":
        d.line([(cx - r * .55, cy), (cx - r * .15, cy + r * .4), (cx + r * .6, cy - r * .45)], fill=col, width=w, joint="curve")
    elif kind == "chart":
        for i, hh in enumerate((.4, .8, .6)):
            x = cx - r * .6 + i * r * .6
            d.line([(x, cy + r * .7), (x, cy + r * .7 - r * 1.4 * hh)], fill=col, width=w + 2)
    elif kind == "cut":
        d.ellipse((cx - r * .8, cy + r * .2, cx - r * .3, cy + r * .7), outline=col, width=w)
        d.ellipse((cx + r * .3, cy + r * .2, cx + r * .8, cy + r * .7), outline=col, width=w)
        d.line([(cx - r * .4, cy + r * .25), (cx + r * .5, cy - r * .8)], fill=col, width=w)
        d.line([(cx + r * .4, cy + r * .25), (cx - r * .5, cy - r * .8)], fill=col, width=w)
    elif kind == "text":
        d.line([(cx - r * .7, cy - r * .6), (cx + r * .7, cy - r * .6)], fill=col, width=w)
        d.line([(cx, cy - r * .6), (cx, cy + r * .7)], fill=col, width=w)


def rich(d, xy, txt, f, white, acc, alpha):
    """текст, где *…* — цветом акцента"""
    x, y = xy
    for i, part in enumerate(txt.split("*")):
        if not part: continue
        col = (acc if i % 2 else white) + (int(255 * alpha),)
        d.text((x, y), part, font=f, fill=col)
        x += d.textlength(part, font=f)


def fit_font(font, name, txt, size, maxw):
    while size > 24 and font(name, size).getlength(txt) > maxw: size -= 2
    return font(name, size)


# ---------------- контент ----------------
def draw(cv, el, t, k, acc, font, bold="Inter-ExtraBoldItalic", reg="Inter-Medium", head="Montserrat-ExtraBold"):
    if k <= 0.02: return
    lay = Image.new("RGBA", (W, SEAM), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    a0 = ease((k - 0.5) / 0.5)          # контент появляется во второй половине перехода
    typ = el.get("type", "check")
    if typ == "cards":
        items = el["items"][:3]; n = len(items)
        cw, gap = 292, 20; tot = n * cw + (n - 1) * gap; x0 = (W - tot) / 2; ch = 310; y0 = mid(ch)
        for i, it in enumerate(items):
            ka = ease((t - it.get("t", el["s"])) / 0.3) * a0
            if ka <= 0: continue
            x = x0 + i * (cw + gap); yy = y0 + 30 * (1 - ka)
            hi = it.get("hi", i == n - 1 and "x" not in it)
            fill = (255, 255, 255, int(250 * ka)) if hi else (205, 205, 215, int(235 * ka))
            d.rounded_rectangle((x, yy, x + cw, yy + ch), radius=34, fill=fill)
            ink = (40, 40, 48, int(255 * ka)) if hi else (85, 85, 95, int(255 * ka))
            if it.get("icon"): icon(d, it["icon"], x + cw / 2, yy + 85, 80, ink, 7)
            ft = fit_font(font, head, it["title"], 48, cw - 30)
            d.text((x + cw / 2, yy + 185), it["title"], font=ft, anchor="mm", fill=ink)
            if it.get("sub"):
                fs = fit_font(font, reg, it["sub"], 36, cw - 30)
                d.text((x + cw / 2, yy + 248), it["sub"], font=fs, anchor="mm", fill=ink)
            if "x" in it:                    # зачёркивание акцентом
                kx = ease((t - it["x"]) / 0.25)
                if kx > 0:
                    p0 = (x + 14, yy + 205); p1 = (x + 14 + (cw - 28) * kx, yy + 205 - 90 * kx)
                    d.line([p0, p1], fill=acc + (int(240 * ka),), width=16)
                    if it.get("sub"):
                        d.line((x + 40, yy + 250, x + 40 + (cw - 80) * kx, yy + 250), fill=(85, 85, 95, int(255 * ka)), width=3)
    elif typ == "check":
        rows = el["items"][:5]
        x0, x1 = 90, 990; y0 = mid(130 + len(rows) * 108 + 20)
        y1 = y0 + 130 + len(rows) * 108 + 20
        d.rounded_rectangle((x0, y0, x1, y1), radius=36, fill=(16, 16, 22, int(235 * a0)), outline=(255, 255, 255, int(28 * a0)), width=2)
        if el.get("title"):
            ft = fit_font(font, head, el["title"].replace("*", ""), 44, x1 - x0 - 90)
            rich(d, (x0 + 45, y0 + 42), el["title"], ft, (255, 255, 255), acc, a0)
        for i, it in enumerate(rows):
            kv = ease((t - it.get("t", el["s"]) + 0.25) / 0.3) * a0
            if kv <= 0: continue
            yy = y0 + 130 + i * 108
            d.line((x0 + 40, yy - 8, x1 - 40, yy - 8), fill=(255, 255, 255, int(18 * kv)), width=2)
            d.rounded_rectangle((x0 + 40, yy + 10, x0 + 110, yy + 80), radius=16, fill=(255, 255, 255, int(16 * kv)))
            if it.get("icon"): icon(d, it["icon"], x0 + 75, yy + 45, 40, (170, 170, 180, int(255 * kv)), 4)
            fr = fit_font(font, head, it["text"], 44, 620)
            d.text((x0 + 140, yy + 45), it["text"], font=fr, anchor="lm", fill=(235, 235, 240, int(255 * kv)))
            kc = ease((t - it.get("t", el["s"])) / 0.25)
            if kc > 0:
                cx, cy = x1 - 85, yy + 45; rr = 30 * (0.6 + 0.4 * kc)
                d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=acc + (int(255 * kc * a0),))
                icon(d, "check", cx, cy, 34, (15, 15, 15, int(255 * kc * a0)), 6)
    elif typ == "stat":
        rows = el["rows"][:3]
        hh = (140 if (el.get("brand") or el.get("badge")) else 40) + sum(190 if r.get("big") else 130 for r in rows) + 30
        x0, x1 = 80, 1000; y0 = mid(hh); y1 = y0 + hh
        d.rounded_rectangle((x0, y0, x1, y1), radius=40, fill=(18, 18, 22, int(240 * a0)), outline=(255, 255, 255, int(24 * a0)), width=2)
        if el.get("brand"):
            d.text((x0 + 45, y0 + 70), el["brand"], font=font(head, 46), anchor="lm", fill=(255, 255, 255, int(255 * a0)))
            bw = d.textlength(el["brand"], font=font(head, 46))
            d.ellipse((x0 + 50 + bw, y0 + 78, x0 + 60 + bw, y0 + 88), fill=acc + (int(255 * a0),))
        if el.get("badge"):
            fb = font(reg, 26); tw_ = d.textlength(el["badge"], font=fb)
            d.rounded_rectangle((x1 - 45 - tw_ - 36, y0 + 44, x1 - 45, y0 + 96), radius=26, fill=(255, 255, 255, int(22 * a0)))
            d.text((x1 - 45 - tw_ / 2 - 18, y0 + 70), el["badge"], font=fb, anchor="mm", fill=(230, 230, 235, int(255 * a0)))
        yy = y0 + (140 if (el.get("brand") or el.get("badge")) else 40)
        for i, r in enumerate(rows):
            hgt = 190 if r.get("big") else 130
            kr = ease((t - r.get("t", el["s"])) / 0.35) * a0
            kl = a0 if i == 0 else kr
            if i or el.get("brand") or el.get("badge"):
                d.line((x0 + 45, yy, x1 - 45, yy), fill=(255, 255, 255, int(22 * a0)), width=2)
            d.text((x0 + 45, yy + hgt / 2 - 20), r.get("label", ""), font=font(reg, 38), anchor="lm", fill=(200, 200, 208, int(255 * kl)))
            if r.get("sub"):
                d.text((x0 + 45, yy + hgt / 2 + 24), r["sub"], font=font(reg, 28), anchor="lm", fill=(150, 150, 160, int(255 * kl)))
            if kr > 0:
                val = count_up(r.get("value", ""), ease((t - r.get("t", el["s"])) / 0.9))
                fv = fit_font(font, head, r.get("value", ""), 96 if r.get("big") else 56, 560)
                col = (255, 255, 255) if not r.get("neg") else (170, 170, 178)
                d.text((x1 - 45, yy + hgt / 2), val, font=fv, anchor="rm", fill=col + (int(255 * kr),))
            yy += hgt
    cv.alpha_composite(lay, (0, 0))


def mid(h):
    """вертикально по центру панели (между верхом безопасной зоны и стыком)"""
    return int(max(222, (222 + SEAM - 70) / 2 - h / 2))


def count_up(v, p):
    """«2 258 259 ₸» считается от 0 к значению"""
    digits = "".join(ch for ch in v if ch.isdigit())
    if not digits or p >= 1: return v
    n = int(int(digits) * p); s = str(n).rjust(len(digits), "0")
    s = s.lstrip("0") or "0"; s = s.rjust(len(digits), " ").strip()
    out, j, ds = [], len(s) - 1, list(s)
    # вставить цифры обратно в шаблон справа налево
    res = list(v); di = len(ds) - 1
    for i in range(len(res) - 1, -1, -1):
        if res[i].isdigit():
            res[i] = ds[di] if di >= 0 else ""
            di -= 1
    return "".join(res).strip()
