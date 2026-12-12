#!/usr/bin/env python3
"""Шаблон КЕЙС «Кейс ученика» — ролик-кейс: закадровый голос автора + фото/видео ученика карточками
на тёплом белом фоне, пастельно-жёлтые плашки-маркеры, рукопись, схемы, столбики, шаги 1-2-3,
цифра результата, призыв. Описание стиля — ../style-keis.md, образец — ../refs/keis_пример.jpg.

Запуск из корня проекта:
  K="python3 .claude/skills/montazh/scripts/keis.py"
  $K sketch .work/<имя>/keis.json        # → 2-раскадровка/<имя>_кейс_эскизы.jpg (кадр из каждой сцены)
  $K render .work/<имя>/keis.json        # → 3-готово/<имя>_vN.mp4  (в фоне!)
Пример плана — ../templates/keis_plan.json.

План:
{"name": "keis_suzan", "voice": "1-исходник/voice.m4a",       # голос автора (аудио или видео со звуком)
 "voice_start": 0, "voice_end": null,                          # кусок голоса (сек), null — до конца
 "tail": 0.6,                                                  # сколько держать последний кадр после голоса
 "scenes": [ {"s": 0.0, "type": "...", ...}, ... ]}             # s — секунда голоса, сцена идёт до следующей
Пути к медиа — от корня проекта; фото (jpg/png) или видео (mp4/mov, "from": секунда начала).

Типы сцен (все тексты — слова автора, «|» — перенос строки):
  full    — медиа на весь экран. "src", "from"; "text" (белый, по центру, "y"), "mark" (кусок text на жёлтой плашке),
            "hand" (рукопись, "hand_color": "white|red"), "card" (скрин-карточка поверх, "card_y")
  name    — знакомство: "src", "name" (рукопись крупно), "tag" (кто она — на жёлтой плашке)
  cards   — белый фон, 1–3 карточки: "items": [{"src","from","label","at"}]  (at — когда появиться, сек от начала сцены)
  scheme  — белый фон, круглое фото "photo" ↔ иконки "icons": ["📝","💵"], "text" + "mark", "hand" (красная рукопись), "media" (карточка внизу)
  bars    — белый фон, столбики: "title", "bars": [{"label","h": 0..1,"hi": true}], "final" (красный текст), "media" (в подсвеченный столбик)
  steps   — шаг: "src", "n": 1, "bold": "выстроили", "thin": "стратегию", "card" (скрин сбоку)
  result  — белый фон: "number": "2.000.000 ₸", "hand": "в результате|за месяц", "card", "media", "note": "без пележки|контента 24/7"
  text    — белый фон, тонкий текст по центру: "text"
  cta     — призыв: "src", "bold": "пиши «стратегия»", "thin": "я покажу", "dark": true (тёмный текст, если стена светлая)
"""
import json, math, os, subprocess, sys, wave
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reels as R
from reels import Image, ImageDraw, ImageFilter, ImageFont, np, W, H, FPS, SR, clamp, ease, eio, back

BG = (247, 245, 240); MARK = (246, 231, 161); DARK = (43, 36, 32); RED = (155, 28, 28); GRAY = (142, 142, 142)
EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"
F = lambda n, s: R.font(n, s)
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm")


def probe_dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True)
    return float(r.stdout.strip())


# ---------------- медиа ----------------
def cover_fit(im, w, h):
    sc = max(w / im.width, h / im.height)
    im = im.resize((max(w, int(im.width * sc + 0.5)), max(h, int(im.height * sc + 0.5))), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((l, t, l + w, t + h))


class Media:
    """Фото или видео, вписанное (cover) в w×h. Видео читается потоком кадр за кадром (render) или по одному кадру (sketch)."""
    def __init__(s, src, w, h, start=0.0):
        s.src, s.w, s.h, s.start = src, int(w), int(h), float(start)
        s.video = src.lower().endswith(VIDEO_EXT)
        s.pipe = None; s.last = None; s.idx = -1
        if not s.video: s.img = cover_fit(Image.open(src).convert("RGB"), s.w, s.h)

    def _vf(s):
        return "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d" % (s.w, s.h, s.w, s.h, FPS)

    def frame(s, i, random=False):
        if not s.video: return s.img
        if random:
            r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % (s.start + i / FPS), "-i", s.src, "-frames:v", "1",
                                "-vf", s._vf(), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE).stdout
            return Image.frombytes("RGB", (s.w, s.h), r[:s.w * s.h * 3]) if len(r) >= s.w * s.h * 3 else Image.new("RGB", (s.w, s.h), (0, 0, 0))
        if s.pipe is None:
            s.pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", "%.3f" % s.start, "-i", s.src, "-vf", s._vf(), "-an",
                                       "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        while s.idx < i:
            b = s.pipe.stdout.read(s.w * s.h * 3)
            if len(b) < s.w * s.h * 3: break            # видео кончилось — держим последний кадр
            s.last = Image.frombytes("RGB", (s.w, s.h), b); s.idx += 1
        return s.last or Image.new("RGB", (s.w, s.h), (0, 0, 0))

    def close(s):
        if s.pipe: s.pipe.kill(); s.pipe = None


# ---------------- примитивы ----------------
def text_block(text, font, fill, maxw=900, shadow=False, spacing=1.15):
    lines = text.split("|"); d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lw = [d.textlength(l, font=font) for l in lines]; lh = font.size * spacing
    w, h = int(max(lw) + 40), int(lh * len(lines) + 30)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); dd = ImageDraw.Draw(im)
    for i, l in enumerate(lines): dd.text((w / 2, 15 + lh * i + lh / 2), l, font=font, fill=fill, anchor="mm")
    if shadow:
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sh.putalpha(im.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda v: v * 0.55))
        base = Image.new("RGBA", im.size, (0, 0, 0, 0)); base.alpha_composite(sh, (0, 3)); base.alpha_composite(im); im = base
    return im


def fit_font(name, text, size, maxw):
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    while size > 30 and max(d.textlength(l, font=F(name, size)) for l in text.split("|")) > maxw: size -= 2
    return F(name, size)


def marker(text, font, k=1.0, fill=DARK, bg=MARK):
    """Текст на пастельно-жёлтой плашке-маркере; плашка «прорисовывается» слева направо (k 0..1)."""
    lines = text.split("|"); d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lh = font.size * 1.12; lw = [d.textlength(l, font=font) for l in lines]
    w, h = int(max(lw) + 44), int(lh * len(lines) + 22)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0)); dd = ImageDraw.Draw(im)
    for i, l in enumerate(lines):
        x0 = (w - lw[i]) / 2 - 14; y0 = 11 + lh * i
        dd.rectangle((x0, y0 + 4, x0 + (lw[i] + 28) * clamp(k), y0 + lh - 2), fill=bg + (255,))
        dd.text((w / 2, y0 + lh / 2), l, font=font, fill=fill + (255,), anchor="mm")
    return im


def card_img(im, radius=18, border=0, shadow=True):
    im = im.convert("RGBA"); m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius, fill=255); im.putalpha(m)
    if not shadow: return im
    out = Image.new("RGBA", (im.width + 60, im.height + 60), (0, 0, 0, 0))
    sh = Image.new("RGBA", out.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((30, 38, 30 + im.width, 38 + im.height), radius, fill=(0, 0, 0, 70))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14))); out.alpha_composite(im, (30, 30))
    return out


def circle_img(im, d):
    im = cover_fit(im, d, d).convert("RGBA"); m = Image.new("L", (d, d), 0)
    ImageDraw.Draw(m).ellipse((0, 0, d - 1, d - 1), fill=255); im.putalpha(m); return im


_EMO = None
def emoji_img(ch, size):
    global _EMO
    if _EMO is None: _EMO = ImageFont.truetype(EMOJI_FONT, 109)
    im = Image.new("RGBA", (150, 150), (0, 0, 0, 0)); ImageDraw.Draw(im).text((8, 8), ch, font=_EMO, embedded_color=True)
    im = im.crop(im.getbbox()); return im.resize((size, int(size * im.height / im.width)), Image.LANCZOS)


def pop(cv, im, cx, cy, dt, delay=0.0, rot=0.0):
    """Появление с пружинкой."""
    u = dt - delay
    if u <= 0: return False
    k = back(u / 0.32)
    if abs(rot) > 0.05: im = im.rotate(rot, Image.BICUBIC, expand=True)
    cx = clamp(cx, im.width / 2 + 30, W - im.width / 2 - 30) if im.width < W - 60 else W / 2
    R.put(cv, im, cx, cy, 0.6 + 0.4 * k, clamp(u / 0.1)); return True


def reveal(cv, im, cx, cy, dt, delay=0.0, dur=0.5, rot=0.0):
    """Рукопись: проявление слева направо."""
    u = dt - delay
    if u <= 0: return False
    if abs(rot) > 0.05: im = im.rotate(rot, Image.BICUBIC, expand=True)
    cx = clamp(cx, im.width / 2 + 30, W - im.width / 2 - 30) if im.width < W - 60 else W / 2
    R.put(cv, im, cx, cy, 1.0, clamp(u / 0.12), ease(u / dur)); return True


def bg():
    return Image.new("RGBA", (W, H), BG + (255,))


def kenburns(m, i, n, z=0.06):
    fr = m.frame(i)
    k = 1 + z * (i / max(1, n))
    w, h = W / k, H / k
    return fr.resize((W, H), Image.BICUBIC, box=((W - w) / 2, (H - h) / 2, (W + w) / 2, (H + h) / 2)).convert("RGBA")


# ---------------- сцены ----------------
class Scene:
    def __init__(s, d, s0, s1, rnd):
        s.d, s.s0, s.s1, s.rnd = d, s0, s1, rnd; s.m = {}; s.n = int((s1 - s0) * FPS) + 1
        s.events = []        # (сек от начала сцены, звук)

    def media(s, key, src, w, h, start=0.0):
        if key not in s.m: s.m[key] = Media(src, w, h, start)
        return s.m[key]

    def fr(s, key, i):
        return s.m[key].frame(i, s.rnd)

    def close(s):
        for m in s.m.values(): m.close()

    # --- типы ---
    def draw(s, i):
        return getattr(s, "t_" + s.d["type"])(i, i / FPS)

    def t_full(s, i, dt):
        d = s.d; s.media("bg", d["src"], W, H, d.get("from", 0)); s.m["bg"].frame  # noqa
        cv = kenburns(_Wrap(s, "bg"), i, s.n)
        y = d.get("y", 760)
        if d.get("text"):
            txt = d["text"]; mk = d.get("mark")
            f = fit_font("Montserrat-Medium", txt, 74, 880)
            lines = txt.split("|"); lh = f.size * 1.18
            for j, l in enumerate(lines):
                yy = y + (j - (len(lines) - 1) / 2) * lh
                if mk and l.strip() == mk: im = marker(l, F("Montserrat-Bold", f.size), ease((dt - 0.25 - 0.12 * j) / 0.35))
                else: im = text_block(l, f, (255, 255, 255, 255), shadow=True)
                pop(cv, im, 540, yy, dt, 0.1 + 0.12 * j)
        if d.get("hand"):
            col = RED if d.get("hand_color") == "red" else (255, 255, 255)
            im = text_block(d["hand"], F("Caveat", 104), col + (255,), shadow=col != RED)
            reveal(cv, im, d.get("hand_x", 540), d.get("hand_y", y - 170), dt, 0.15, rot=d.get("hand_rot", 4))
        if d.get("card"):
            c = card_img(cover_fit(Image.open(d["card"]).convert("RGB"), 420, int(420 * d.get("card_ratio", 0.55))))
            pop(cv, c, d.get("card_x", 640), d.get("card_y", y + 420), dt, 0.45, rot=-3)
        return cv

    def t_name(s, i, dt):
        d = s.d; s.media("bg", d["src"], W, H, d.get("from", 0))
        cv = kenburns(_Wrap(s, "bg"), i, s.n)
        reveal(cv, text_block(d["name"], F("Caveat", 170), (255, 255, 255, 255), shadow=True), d.get("name_x", 400), d.get("name_y", 620), dt, 0.1, 0.7, rot=6)
        if d.get("tag"):
            pop(cv, marker(d["tag"], fit_font("Montserrat-Bold", d["tag"], 50, 620), ease((dt - 0.5) / 0.4)), d.get("tag_x", 560), d.get("tag_y", 1150), dt, 0.45)
        return cv

    def t_cards(s, i, dt):
        d = s.d; cv = bg(); items = d["items"][:3]; n = len(items)
        lay = {1: [(540, 900, 820, 1100, -2)], 2: [(540, 620, 760, 620, -2), (560, 1330, 760, 620, 2)],
               3: [(400, 520, 640, 520, -3), (680, 1060, 640, 520, 2), (420, 1580, 640, 520, -2)]}[n]
        for j, it in enumerate(items):
            cx, cy, w, h, rot = lay[j]; at = it.get("at", j * (s.s1 - s.s0) / max(1, n) * 0.8)
            s.media(j, it["src"], w, h, it.get("from", 0))
            fr = s.fr(j, max(0, i - int(at * FPS)))
            c = card_img(fr)
            if pop(cv, c, cx, cy, dt, at, rot) and it.get("label"):
                lb = marker(it["label"], fit_font("Montserrat-Medium", it["label"], 46, w - 60), ease((dt - at - 0.3) / 0.35))
                R.put(cv, lb, cx, cy - h / 2 + 70, 1, clamp((dt - at - 0.25) / 0.1))
        return cv

    def t_scheme(s, i, dt):
        d = s.d; cv = bg(); dr = ImageDraw.Draw(cv)
        ph = Image.open(d["photo"]).convert("RGB") if not d["photo"].lower().endswith(VIDEO_EXT) else Media(d["photo"], 400, 400).frame(0, True)
        cx, cy = 300, 560
        icons = d.get("icons", [])
        pos = [(800, 520), (560, 1080), (860, 1000)][:len(icons)]
        for j, (x, y) in enumerate(pos):             # линии рисуются
            k = ease((dt - 0.3 - 0.25 * j) / 0.4)
            if k > 0: dr.line((cx, cy, cx + (x - cx) * k, cy + (y - cy) * k), fill=(60, 50, 45, 255), width=4)
        pop(cv, circle_img(ph, 360), cx, cy, dt, 0.0)
        for j, (x, y) in enumerate(pos): pop(cv, emoji_img(icons[j], 170), x, y, dt, 0.55 + 0.25 * j, rot=-8 + 8 * j)
        if d.get("text"):
            f = fit_font("Montserrat-Bold", d["text"], 70, 760); mk = d.get("mark")
            lines = d["text"].split("|"); y0 = d.get("text_y", 800)
            for j, l in enumerate(lines):
                im = marker(l, f, ease((dt - 0.5) / 0.4)) if l.strip() == mk else text_block(l, f, DARK + (255,))
                pop(cv, im, d.get("text_x", 640), y0 + j * f.size * 1.2, dt, 0.35 + 0.1 * j)
        if d.get("hand"):
            reveal(cv, text_block(d["hand"], F("Caveat", 110), RED + (255,)), d.get("hand_x", 640), d.get("hand_y", d.get("text_y", 800) + 220), dt, d.get("hand_at", 0.8), rot=6)
        if d.get("media"):
            s.media("m", d["media"], 560, 420, d.get("from", 0))
            pop(cv, card_img(s.fr("m", i)), 560, 1400, dt, 0.7, rot=1.5)
        return cv

    def t_bars(s, i, dt):
        d = s.d; cv = bg(); dr = ImageDraw.Draw(cv); bars = d["bars"]; n = len(bars)
        if d.get("title"): pop(cv, text_block(d["title"], fit_font("Montserrat-Bold", d["title"], 72, 900), DARK + (255,)), 540, 420, dt)
        bw = 220; gap = (W - 2 * 60 - n * bw) / max(1, n - 1); base = 1920
        for j, b in enumerate(bars):
            x0 = 60 + j * (bw + gap); hmax = 1100 * b.get("h", 0.6)
            k = ease((dt - 0.2 - 0.18 * j) / 0.5); hh = hmax * k
            col = MARK if b.get("hi") else GRAY
            dr.rectangle((x0, base - hh, x0 + bw, base), fill=col + (255,))
            if b.get("label") and k > 0.3:
                lb = marker(b["label"], fit_font("Montserrat-Medium", b["label"], 46, bw + 120), 1.0)
                R.put(cv, lb, x0 + bw / 2, base - hh - 50, 1, clamp((k - 0.3) / 0.3))
            if b.get("hi") and d.get("media") and k > 0.5:
                s.media("m", d["media"], bw + 60, 520, d.get("from", 0))
                pop(cv, card_img(s.fr("m", i), radius=6, shadow=False), x0 + bw / 2, base - hh / 2, dt, 0.2 + 0.18 * j + 0.5, rot=-4)
        if d.get("final"):
            pop(cv, text_block(d["final"], F("Montserrat-Bold", 64), RED + (255,)), 540, d.get("final_y", 760), dt, d.get("final_at", 1.0))
        return cv

    def t_steps(s, i, dt):
        d = s.d; s.media("bg", d["src"], W, H, d.get("from", 0))
        cv = kenburns(_Wrap(s, "bg"), i, s.n)
        x0, y0 = d.get("x", 120), d.get("y", 700)
        pop(cv, text_block(str(d["n"]), F("Montserrat-Medium", 190), (255, 255, 255, 255), shadow=True), x0 + 40, y0 - 40, dt)
        if d.get("bold"):
            im = text_block(d["bold"], fit_font("Montserrat-ExtraBold", d["bold"], 96, 720), MARK + (255,), shadow=True)
            pop(cv, im, x0 + 140 + im.width / 2 - 20, y0 + 110, dt, 0.15)
        if d.get("thin"):
            im = text_block(d["thin"], fit_font("Montserrat-Medium", d["thin"], 60, 720), (255, 255, 255, 255), shadow=True)
            pop(cv, im, x0 + 140 + im.width / 2 - 20, y0 + 200, dt, 0.3)
        if d.get("card"):
            c = card_img(cover_fit(Image.open(d["card"]).convert("RGB"), 440, 300))
            pop(cv, c, d.get("card_x", 300), d.get("card_y", 420), dt, 0.5, rot=-2)
        return cv

    def t_result(s, i, dt):
        d = s.d; cv = bg()
        pop(cv, text_block(d["number"], fit_font("Montserrat-ExtraBold", d["number"], 120, 900), DARK + (255,)), 540, d.get("number_y", 700), dt, 0.1)
        if d.get("hand"):
            hl = d["hand"].split("|")
            for j, l in enumerate(hl):
                ny = d.get("number_y", 700); reveal(cv, text_block(l, F("Caveat", 112), RED + (255,)), 720 - 70 * j, ny - 300 + 105 * j, dt, 0.4 + 0.35 * j, rot=14 - 5 * j)
        if d.get("card"):
            c = card_img(cover_fit(Image.open(d["card"]).convert("RGB"), 460, 300))
            pop(cv, c, 330, 1060, dt, 0.6, rot=-2)
        if d.get("media"):
            s.media("m", d["media"], 380, 480, d.get("from", 0))
            pop(cv, card_img(s.fr("m", i)), 770, 1250, dt, 0.8, rot=2)
        if d.get("note"):
            pop(cv, text_block(d["note"], F("Montserrat-Medium", 52), DARK + (255,)), 330, 1290, dt, 1.0)
        return cv

    def t_text(s, i, dt):
        cv = bg(); txt = s.d["text"]
        pop(cv, text_block(txt, fit_font("Montserrat-Medium", txt, 70, 860), DARK + (255,)), 540, s.d.get("y", 960), dt, 0.05)
        return cv

    def t_cta(s, i, dt):
        d = s.d; s.media("bg", d["src"], W, H, d.get("from", 0))
        cv = kenburns(_Wrap(s, "bg"), i, s.n, 0.03)
        col = DARK if d.get("dark") else (255, 255, 255)
        y = d.get("y", 560)
        pop(cv, text_block(d["bold"], fit_font("Montserrat-ExtraBold", d["bold"], 96, 920), col + (255,), shadow=not d.get("dark")), 540, y, dt, 0.1)
        if d.get("thin"):
            pop(cv, text_block(d["thin"], F("Montserrat-Medium", 56), col + (255,), shadow=not d.get("dark")), 540, y + 100, dt, 0.35)
        return cv


class _Wrap:
    def __init__(s, sc, key): s.sc, s.key = sc, key
    def frame(s, i): return s.sc.fr(s.key, i)


# ---------------- план ----------------
def load(path):
    p = json.load(open(path)); sc = sorted(p["scenes"], key=lambda x: x["s"])
    v0 = p.get("voice_start", 0.0); v1 = p.get("voice_end") or probe_dur(p["voice"])
    dur = (v1 - v0) + p.get("tail", 0.6)
    bounds = [(d, d["s"], sc[k + 1]["s"] if k + 1 < len(sc) else dur) for k, d in enumerate(sc)]
    return p, bounds, dur, v0, v1


def sketch(path):
    p, bounds, dur, v0, v1 = load(path)
    tw_, th, cols = 270, 480, 6; rows = (len(bounds) + cols - 1) // cols
    S = Image.new("RGB", (cols * (tw_ + 8) + 8, rows * (th + 36) + 8), (230, 230, 230)); dd = ImageDraw.Draw(S)
    for k, (d, a, b) in enumerate(bounds):
        sc = Scene(d, a, b, True); t = min(b - a - 0.05, 1.6)
        im = sc.draw(int(t * FPS)).convert("RGB"); sc.close()
        x, y = 8 + (k % cols) * (tw_ + 8), 8 + (k // cols) * (th + 36)
        S.paste(im.resize((tw_, th), Image.LANCZOS), (x, y))
        dd.text((x + 4, y + th + 6), "%.1f с · %s" % (a, d["type"]), font=F("Inter-Medium", 22), fill=(20, 20, 20))
    out = "2-раскадровка/%s_кейс_эскизы.jpg" % p["name"]
    os.makedirs("2-раскадровка", exist_ok=True); S.save(out, quality=88); print("ЭСКИЗЫ:", out)


def render(path, max_mb=60):
    p, bounds, dur, v0, v1 = load(path)
    wd = ".work/%s" % p["name"]; os.makedirs(wd, exist_ok=True)
    # звук: голос (шумодав, −14 LUFS) + тихие «поп» на сменах сцен
    voice = wd + "/voice.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(v0), "-to", str(v1), "-i", p["voice"], "-vn", "-ac", "1", "-ar", str(SR),
                    "-af", "highpass=f=70,afftdn=nf=-25,loudnorm=I=-15:TP=-1.5", voice], check=True)
    with wave.open(voice) as w_: va = np.frombuffer(w_.readframes(w_.getnframes()), np.int16).astype(np.float32) / 32767
    a = np.zeros(int(dur * SR) + SR, np.float32); a[:len(va)] += va
    B = R.sfx_bank()
    for d, s0, s1 in bounds[1:]:
        i = int(s0 * SR); snd = B["swish"].astype(np.float32) * 0.05; a[i:i + len(snd)] += snd[:len(a) - i]
    mix = wd + "/mix.wav"
    with wave.open(mix, "wb") as w_:
        w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(SR); w_.writeframes((np.clip(a[:int(dur * SR)], -1, 1) * 32767).astype(np.int16).tobytes())
    k = 1
    while os.path.exists("3-готово/%s_v%d.mp4" % (p["name"], k)): k += 1
    out = "3-готово/%s_v%d.mp4" % (p["name"], k)
    kbps = int(min(12000, (max_mb * 8 * 1024 * 0.92) / dur - 192))
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", str(FPS), "-i", "-",
                            "-i", mix, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-b:v", "%dk" % kbps,
                            "-maxrate", "%dk" % int(kbps * 1.5), "-bufsize", "%dk" % (kbps * 2), "-vf", "format=yuv420p",
                            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest", "-movflags", "+faststart", out],
                           stdin=subprocess.PIPE)
    N = int(dur * FPS); cur = None; ci = -1
    for fi in range(N):
        t = fi / FPS
        k_ = max(j for j, (d, s0, s1) in enumerate(bounds) if s0 <= t or j == 0)
        if k_ != ci:
            if cur: cur.close()
            d, s0, s1 = bounds[k_]; cur = Scene(d, s0, s1, False); ci = k_
        im = cur.draw(int(round((t - cur.s0) * FPS))).convert("RGB")
        enc.stdin.write(im.tobytes())
        if fi % 150 == 0: print("кадр %d/%d" % (fi, N), flush=True)
    if cur: cur.close()
    enc.stdin.close(); enc.wait()
    print("ГОТОВО:", out, "%.1f МБ, %.1f с" % (os.path.getsize(out) / 1e6, dur))


if __name__ == "__main__":
    if len(sys.argv) < 3: print(__doc__); sys.exit()
    {"sketch": sketch, "render": render}[sys.argv[1]](sys.argv[2])
