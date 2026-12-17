#!/usr/bin/env python3
"""Движок монтажа Reels: стили A / B / C (см. ../styles.md), TECH — шаблон в ../templates.

  M="python3 .claude/skills/montazh/scripts/reels.py"       # запускать из корня проекта
  $M check | setup                                             # окружение (ffmpeg, whisper, opencv)
  $M words   1-исходник/<имя>.mp4 [--lang ru|kk|en|auto]       # речь по словам → .work/<имя>/plan.json
  $M analyze 1-исходник/<имя>.mp4                              # лицо → .work/<имя>/faces.json
  $M sketch  .work/<имя>/plan.json                             # раскадровка → 2-раскадровка/
  $M render  .work/<имя>/plan.json [--max-mb 90]               # видео → 3-готово/<имя>_vN.mp4
  $M frames  3-готово/<имя>_vN.mp4                             # контрольные кадры
  $M cover   .work/<имя>/plan.json --t 8.0 --title "Монтаж делает" --accent-line "CLAUDE" [--tag "…"]

plan.json (времена — в секундах ИСХОДНИКА, движок сам пересчитывает после вырезки):
{
  "source": "1-исходник/reel1.mp4", "name": "reel1", "style": "A", "accent": null,
  "start": 0.3, "end": 33.13, "cuts": [[4.85, 5.15], ...],
  "words": [{"w": "6", "s": 0.4, "e": 0.64}, ...],
  "chunks": null | [[0, 1], [2, 4], ...]      # индексы слов (включительно) для групп субтитров
  "elements": [
     {"kind": "poster", "s": 0.4, "e": 1.9, "big": "6 ЛЕТ", "top": "я платил", "bottom": "монтажёрам"},
     {"kind": "box",    "s": 3.2, "e": 3.8, "text": "Claude"},
     {"kind": "neon",   "s": 21.4, "e": 22.1, "text": "«монтаж»", "pos": "sub" | "top"},
     {"kind": "script", "s": 9.0, "e": 10.0, "text": "раньше было так"}
  ],
  "hide_words": [[0.4, 1.9]]                   # необязательно: интервалы без субтитров
}
"""
import argparse, json, math, os, re, shutil, subprocess, sys, time, wave

HERE = os.path.dirname(os.path.abspath(__file__))
VENV = "/opt/montazh"
VPY = os.path.join(VENV, "bin", "python")
FD = os.path.join(HERE, "..", "fonts")
W, H, FPS, SR = 1080, 1920, 30, 48000

STYLES = {
    # A — «Плакат»: огромные узкие капсы + рукописные связки сверху, субтитры рукописью сверху
    "A": dict(accent="#FFD60A", alt="#9B1C1C", sub="script", sub_y=300, big_font="Oswald-Bold", script_font="Caveat",
              word_font="Inter-Medium", key_font="Oswald-Bold", shadow=True),
    # B — «Неон»: по одному слову мелко белым на груди, ключевые — жирный курсив салатовым / плашка
    "B": dict(accent="#D7FF3A", alt="#FFFFFF", sub="word", sub_y=1480, big_font="Inter-ExtraBoldItalic",
              script_font="Caveat", word_font="Inter-Medium", key_font="Inter-ExtraBoldItalic", shadow=True),
    # C — «Свой»: плакат сверху (узкие капсы цветом + рукопись), снизу белые слова, ключевое — плашка
    "C": dict(accent="#FF8A1F", alt="#FFFFFF", sub="word", sub_y=1480, big_font="Oswald-Bold", script_font="Caveat",
              word_font="Inter-Medium", key_font="Oswald-Bold", shadow=True),
}


def die(m):
    print("ОШИБКА:", m); sys.exit(1)


def hexrgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def probe(src):
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", src],
                                     capture_output=True, text=True).stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    for sd in v.get("side_data_list", []) or []:
        if "rotation" in sd:
            rot = int(sd["rotation"])
    if abs(rot) in (90, 270):
        w, h = h, w
    return dict(w=w, h=h, dur=float(info["format"]["duration"]),
                hdr=v.get("color_transfer") in ("arib-std-b67", "smpte2084"))


# ======================= words =======================
WHISPER = r'''
import sys, json, numpy as np
from faster_whisper import WhisperModel
A = np.fromfile(sys.argv[1], dtype=np.float32)
m = WhisperModel(sys.argv[4] if len(sys.argv) > 4 else "medium", device="cpu", compute_type="int8")
kw = dict(word_timestamps=True)
if sys.argv[3] != "auto": kw["language"] = sys.argv[3]
segs, _ = m.transcribe(A, **kw)
out = [dict(w=w.word.strip(), s=round(w.start, 2), e=round(w.end, 2)) for s in segs for w in s.words]
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False)
'''


def cmd_words(a):
    src = a.video; name = os.path.splitext(os.path.basename(src))[0]
    wd = os.path.join(".work", name); os.makedirs(wd, exist_ok=True)
    py = VPY if os.path.exists(VPY) else sys.executable
    raw = os.path.join(wd, "a.f32"); scr = os.path.join(wd, "_wh.py")
    open(scr, "w").write(WHISPER)
    run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "16000", "-f", "f32le", raw])
    run([py, scr, raw, os.path.join(wd, "words.json"), a.lang, a.model])
    words = json.load(open(os.path.join(wd, "words.json")))
    P = probe(src)
    # паузы → вырезки (оставляем ~0.3 с воздуха)
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", src, "-vn", "-af", "silencedetect=n=-35dB:d=0.4",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    sil, cur = [], None
    for line in err.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m: cur = max(0.0, float(m.group(1)))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and cur is not None: sil.append((cur, float(m.group(1)))); cur = None
    first, last = (words[0]["s"], words[-1]["e"]) if words else (0, P["dur"])
    cuts = []
    for s0, e0 in sil:
        if not (s0 > first and e0 < last and e0 - s0 > 0.55): continue
        nxt = next((x["s"] for x in words if x["s"] >= e0 - 0.05), e0)      # следующее слово (тишина после вдоха)
        a_, b_ = round(s0 + 0.15, 2), round(max(e0 - 0.15, nxt - 0.3), 2)
        if b_ - a_ > 0.2: cuts.append((a_, b_))
    start = max(0.0, round((sil[0][1] if sil and sil[0][0] < 0.05 else first) - 0.1, 2))
    plan = dict(source=src, name=name, style="A", accent=None, start=start, end=round(min(P["dur"], last + 0.9), 2),
                cuts=cuts, words=words, chunks=None, elements=[], hide_words=[])
    pp = os.path.join(wd, "plan.json")
    if os.path.exists(pp) and not a.force:
        print("plan.json уже есть — не перезаписываю (--force чтобы перезаписать). Свежие слова: words.json")
    else:
        json.dump(plan, open(pp, "w"), ensure_ascii=False, indent=1)
    print("слов: %d, вырезок: %d → %s" % (len(words), len(cuts), pp))
    for x in words:
        print("%6.2f %6.2f  %s" % (x["s"], x["e"], x["w"]))
    print("вырезки:", cuts)


# ======================= timeline =======================
class TL:
    def __init__(s, plan, dur):
        s.segs, p = [], plan["start"]
        for a, b in sorted(plan["cuts"]):
            s.segs.append((p, a)); p = b
        s.segs.append((p, min(plan["end"], dur)))
        s.dur = sum(b - a for a, b in s.segs)

    def o(s, t):
        o = 0.0
        for a, b in s.segs:
            if t < a: return o
            if t <= b: return o + t - a
            o += b - a
        return o

    def src(s, t):
        o = 0.0
        for a, b in s.segs:
            if t <= o + b - a: return a + t - o
            o += b - a
        return s.segs[-1][1]


# ======================= drawing =======================
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
    import numpy as np  # noqa: E402
except ImportError:          # нужно только до первого setup
    Image = ImageDraw = ImageFilter = ImageFont = np = None

_fc = {}


def font(n, s):
    k = (n, s)
    if k not in _fc: _fc[k] = ImageFont.truetype(os.path.join(FD, n + ".ttf"), s)
    return _fc[k]


def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def eio(x): x = clamp(x); return x * x * (3 - 2 * x)
def back(x): x = clamp(x); c = 1.7; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def tw(f, s): b = f.getbbox(s); return b[2] - b[0]


def text_img(s, f, fill, shadow=True, stroke=None):
    asc, desc = f.getmetrics(); b = f.getbbox(s)
    pad = 60; w, h = b[2] - b[0] + 2 * pad, asc + desc + 2 * pad
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if shadow:
        sh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - b[0], pad + 5), s, font=f, fill=(0, 0, 0, 190),
                                stroke_width=max(2, f.size // 16), stroke_fill=(0, 0, 0, 190))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(max(4, f.size // 12))))
    ImageDraw.Draw(im).text((pad - b[0], pad), s, font=f, fill=fill, stroke_width=stroke[0] if stroke else 0,
                            stroke_fill=stroke[1] if stroke else None)
    return im


def put(cv, im, cx, cy, sc=1.0, al=1.0, wipe=1.0):
    if al <= 0.01 or wipe <= 0: return
    if abs(sc - 1) > 0.004:
        im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.BICUBIC)
    if al < 1 or wipe < 1:
        a = np.array(im.getchannel("A"), np.float32) * al
        if wipe < 1:
            cut = int(im.width * wipe); a[:, cut:] = 0
            if cut > 0:
                fade = min(40, cut); a[:, cut - fade:cut] *= np.linspace(1, 0, fade)[None, :]
        im = im.copy(); im.putalpha(Image.fromarray(a.astype(np.uint8)))
    cv.alpha_composite(im, (int(cx - im.width / 2), int(cy - im.height / 2)))


def fit(fname, text, size, maxw, minsize=40):
    while size > minsize and tw(font(fname, size), text) > maxw: size -= 4
    return font(fname, size)


class Look:
    def __init__(s, plan, faces):
        st = dict(STYLES[plan.get("style", "A")])
        if plan.get("sub_mode"): st["sub"] = plan["sub_mode"]
        if plan.get("sub_y"): st["sub_y"] = plan["sub_y"]
        s.st = st; s.key = plan.get("style", "A")
        s.pill = bool(plan.get("sub_pill"))   # тёмная подложка под субтитры (светлая одежда/фон)
        s.acc = hexrgb(plan.get("accent") or st["accent"]); s.alt = hexrgb(st["alt"])
        # глаза: по faces.json (команда analyze), иначе ~ 800
        s.eye = 800
        if faces:
            ys = sorted(f["y0"] + 0.33 * (f["y1"] - f["y0"]) for f in faces if f.get("y0") is not None)
            if ys: s.eye = ys[len(ys) // 10]   # высокое положение глаз (10-й перцентиль)

    # ---------- элементы ----------
    def poster(s, cv, el, t):
        k = ease((t - el["s"]) / 0.22); ko = 1 - eio((t - el["e"] + 0.18) / 0.18)
        if k <= 0 or ko <= 0: return
        big = fit(s.st["big_font"], el["big"], 240 if len(el["big"]) <= 6 else 210, 880)
        sc_f = font(s.st["script_font"], 92)
        cy = el.get("y", 440)
        bi = text_img(el["big"], big, s.acc + (255,), s.st["shadow"])
        put(cv, bi, 540, cy, (1.18 - 0.18 * back((t - el["s"]) / 0.3)) * (1 + 0.02 * (t - el["s"])), k * ko)
        bw = tw(big, el["big"])
        if el.get("top"):
            ti = text_img(el["top"], sc_f, (255, 255, 255, 255), True)
            put(cv, ti, max(100 + tw(sc_f, el["top"]) / 2, 540 - bw / 2 + tw(sc_f, el["top"]) / 2 - 20),
                cy - big.size * 0.5 - 52, 1, ko, ease((t - el["s"] + 0.05) / 0.35))
        if el.get("bottom"):
            bt = text_img(el["bottom"], sc_f, (255, 255, 255, 255), True)
            put(cv, bt, min(980 - tw(sc_f, el["bottom"]) / 2, 540 + bw / 2 - tw(sc_f, el["bottom"]) / 2 + 20),
                cy + big.size * 0.5 + 44, 1, ko, ease((t - el["s"] - 0.15) / 0.4))

    def box(s, cv, el, t):
        k = back((t - el["s"]) / 0.3); ko = 1 - eio((t - el["e"] + 0.12) / 0.12)
        if k <= 0 or ko <= 0: return
        f = fit(s.st["key_font"], el["text"], 104, 700)
        y = s.st["sub_y"] if el.get("pos", "sub") == "sub" else 330
        d0 = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(d0)
        b = d.textbbox((540, y), el["text"], font=f, anchor="mm")
        d.rounded_rectangle((b[0] - 26, b[1] - 18, b[2] + 26, b[3] + 18), radius=16, fill=s.acc + (255,))
        d.text((540, y), el["text"], font=f, anchor="mm", fill=(14, 14, 14, 255))
        crop = d0.crop((0, int(y - 160), W, int(y + 160)))
        put(cv, crop, 540, y, 0.7 + 0.3 * clamp(k, 0, 1.2), clamp(k) * ko)

    def neon(s, cv, el, t):
        k = back((t - el["s"]) / 0.3); ko = 1 - eio((t - el["e"] + 0.12) / 0.12)
        if k <= 0 or ko <= 0: return
        f = fit(s.st["key_font"], el["text"], 118, 800)
        y = s.st["sub_y"] if el.get("pos", "sub") == "sub" else 330
        im = text_img(el["text"], f, s.acc + (255,), s.pill)
        glow = im.filter(ImageFilter.GaussianBlur(16))
        put(cv, glow, 540, y, 0.8 + 0.2 * clamp(k, 0, 1.2), clamp(k) * ko * 0.9)
        put(cv, im, 540, y, 0.8 + 0.2 * clamp(k, 0, 1.2), clamp(k) * ko)

    def script(s, cv, el, t):
        ko = 1 - eio((t - el["e"] + 0.15) / 0.15)
        f = fit(s.st["script_font"], el["text"], 96, 860)
        put(cv, text_img(el["text"], f, (255, 255, 255, 255), True), 540, el.get("y", s.st["sub_y"] if s.st["sub"] == "script" else 300),
            1, ko, ease((t - el["s"]) / 0.35))

    def type(s, cv, el, t):
        k = eio((t - el["s"]) / 0.25) * (1 - eio((t - el["e"] + 0.25) / 0.25))
        if k <= 0: return
        cv.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(205 * k))))
        txt = el["text"]; n = int(clamp((t - el["s"] - 0.2) / el.get("cps", 0.07), 0, len(txt)))
        f = fit("Montserrat-ExtraBold", txt, 96, 920); shown = txt[:n]
        full = tw(f, txt); x0 = 540 - full / 2; y = el.get("y", 900)
        if shown:
            im = text_img(shown, f, s.acc + (255,) if el.get("accent") else (255, 255, 255, 255), False)
            put(cv, im, x0 + tw(f, shown) / 2, y, 1, k)
        if (t * 2.2) % 1 < 0.6:
            d = ImageDraw.Draw(cv); cx = x0 + (tw(f, shown) if shown else 0) + 10
            d.rectangle((cx, y - f.size * 0.45, cx + 8, y + f.size * 0.4), fill=s.acc + (int(255 * k),))
        if el.get("sub") and n >= len(txt):
            k2 = ease((t - el["s"] - 0.2 - len(txt) * el.get("cps", 0.07) - 0.15) / 0.3)
            put(cv, text_img(el["sub"], fit(s.st["script_font"], el["sub"], 84, 860), (255, 255, 255, 255), True),
                540, y + 130, 1, k * k2, k2)

    # ---------- субтитры ----------
    def subs(s, cv, t, chunks):
        mode = s.st["sub"]
        for c in chunks:
            if not (c["s"] <= t < c["e"]): continue
            ko = clamp((c["e"] - t) / 0.1)
            if mode == "chunk":   # 2–3 слова крупно, текущее слово белое, остальные чуть приглушены
                f = fit("Montserrat-ExtraBold", " ".join(x["w"] for x in c["items"]), 78, 900)
                txt = [x["w"] for x in c["items"]]; sp = tw(f, " "); ws = [tw(f, w) for w in txt]
                tot = sum(ws) + sp * (len(txt) - 1); x0 = 540 - tot / 2; y = s.st["sub_y"]
                k = ease((t - c["s"]) / 0.12)
                if s.pill:
                    bb = f.getbbox("Ау")
                    pl = Image.new("RGBA", (W, 260), (0, 0, 0, 0))
                    ImageDraw.Draw(pl).rounded_rectangle((x0 - 30, 130 + bb[1] - 60, x0 + tot + 30, 130 + bb[3] - 26),
                                                         radius=26, fill=(10, 10, 12, 185))
                    put(cv, pl, 540, y, 1, k * ko)
                for w, wd, it in zip(txt, ws, c["items"]):
                    cur = it["s"] - 0.03 <= t
                    col = (255, 255, 255, 255) if cur else (255, 255, 255, 140)
                    put(cv, text_img(w, f, col, not s.pill), x0 + wd / 2, y + 8 * (1 - k), 1.0 + (0.06 * (1 - ease((t - it["s"]) / 0.12)) if cur else 0), k * ko)
                    x0 += wd + sp
                continue
            if mode == "script":
                txt = " ".join(x["w"] for x in c["items"]).lower()
                f = fit(s.st["script_font"], txt, 88, 860)
                put(cv, text_img(txt, f, (255, 255, 255, 255), True), 540, s.st["sub_y"], 1, ko,
                    ease((t - c["s"]) / 0.3))
            else:   # одно слово за раз
                cur = [x for x in c["items"] if x["s"] - 0.03 <= t]
                if not cur: continue
                x = cur[-1]
                f = fit(s.st["word_font"], x["w"], 72 if s.pill else 62, 700)
                k = ease((t - x["s"] + 0.03) / 0.1)
                wi = text_img(x["w"].lower() if s.key == "B" else x["w"], f, (255, 255, 255, 255), not s.pill)
                if s.pill:
                    bb = f.getbbox(x["w"]); asc, desc = f.getmetrics()
                    pl = Image.new("RGBA", wi.size, (0, 0, 0, 0))
                    ImageDraw.Draw(pl).rounded_rectangle((60 - 28, 60 + bb[1] - 18, wi.width - 60 + 28, 60 + bb[3] + 18),
                                                         radius=22, fill=(12, 12, 12, 200))
                    pl.alpha_composite(wi); wi = pl
                put(cv, wi, 540, s.st["sub_y"] + 10 * (1 - k), 1, k * ko)


def make_chunks(words, plan, tl):
    ws = []
    for x in words:   # «раз -два -три» → одно слово; «4» «990» → «4 990»
        it = dict(w=x["w"], s=tl.o(x["s"]), e=tl.o(x["e"]))
        if ws and (it["w"].startswith("-") or (it["w"][:3].isdigit() and ws[-1]["w"].isdigit() and len(ws[-1]["w"]) <= 3)):
            ws[-1]["w"] += ("" if it["w"].startswith("-") else " ") + it["w"]; ws[-1]["e"] = it["e"]
        else:
            ws.append(it)
    if plan.get("chunks"):
        groups = [ws[a:b + 1] for a, b in plan["chunks"]]
    else:
        groups, cur = [], []
        lim = plan.get("sub_words") or (3 if STYLES[plan.get("style", "A")]["sub"] == "script" else 4)
        for j, x in enumerate(ws):
            rest = next((k for k in range(j, min(j + 3, len(ws))) if ws[k]["w"][-1:] in ".,!?:;"), None)
            soon = rest is not None and len(cur) + (rest - j + 1) <= lim + 1   # не отрывать последнее слово фразы
            if cur and ((len(cur) >= lim and not soon) or x["s"] - cur[-1]["e"] > 0.35 or cur[-1]["w"][-1:] in ".,!?:;"):
                groups.append(cur); cur = []
            cur.append(x)
        if cur: groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        e = groups[i + 1][0]["s"] - 0.03 if i + 1 < len(groups) else tl.dur
        out.append(dict(items=g, s=g[0]["s"] - 0.03, e=min(e, g[-1]["e"] + 0.7)))
    return out


def hidden(t, plan, tl, els):
    sub = plan.get("sub_mode") or STYLES[plan["style"]]["sub"]
    for el in els:
        if el["kind"] == "type" and el["s"] <= t < el["e"]: return True
        if el["kind"] in ("box", "neon") and el.get("pos", "sub") == "sub" and el["s"] - 0.05 <= t < el["e"]: return True
        if el["kind"] == "poster" and sub == "script" and el["s"] - 0.05 <= t < el["e"]: return True
        if el["kind"] == "script" and sub == "script" and el["s"] - 0.05 <= t < el["e"]: return True
    return any(tl.o(a) <= t < tl.o(b) for a, b in plan.get("hide_words", []))


def zoom(t, els):
    z = 1.0
    for el in els:
        if el["kind"] in ("poster", "box", "neon"):
            z = max(z, 1 + 0.05 * eio((t - el["s"]) / 0.15) * (1 - eio((t - el["e"]) / 0.35)))
    return z


class Proj:
    def __init__(s, path):
        s.plan = json.load(open(path)); p = s.plan
        p.setdefault("style", "A")
        if p["style"] not in STYLES: die("стиль A/B/C; tech — см. templates/")
        s.P = probe(p["source"]); s.tl = TL(p, s.P["dur"])
        fj = os.path.join(".work", p["name"], "faces.json")
        faces = json.load(open(fj))["samples"] if os.path.exists(fj) else None
        s.look = Look(p, faces)
        s.els = [dict(el, s=s.tl.o(el["s"]), e=s.tl.o(el["e"])) for el in p["elements"]]
        for el in s.els:   # последний элемент у конца ролика — держим до конца, без затухания
            if el["e"] >= s.tl.dur - 0.3: el["e"] = s.tl.dur + 1.0
        s.chunks = make_chunks(p["words"], p, s.tl)
        # базовый кроп 9:16 по лицу (для горизонтальных исходников)
        sw, sh = s.P["w"], s.P["h"]
        if sw / sh > 9 / 16:
            cw = int(sh * 9 / 16) // 2 * 2; cx = sw // 2
            if faces:
                xs = sorted((f["x0"] + f["x1"]) / 2 * sw / json.load(open(fj))["fw"] for f in faces if f.get("x0") is not None)
                if xs: cx = xs[len(xs) // 2]
            s.crop = "crop=%d:%d:%d:0," % (cw, sh, int(clamp(cx - cw / 2, 0, sw - cw)))
        else:
            ch = int(sw * 16 / 9) // 2 * 2
            s.crop = "crop=%d:%d:0:%d," % (sw, ch, (sh - ch) // 2) if ch < sh else ""

    def vf(s):
        ch = s.crop
        if s.P["hdr"]:
            ch += ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
                   "zscale=t=bt709:m=bt709:r=tv,format=yuv420p,")
        return ch + ("scale=1080:1920:flags=bicubic+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv:"
                     "out_range=full,format=rgb24")

    def grab(s, t_out):
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % s.tl.src(t_out), "-i", s.plan["source"],
                            "-frames:v", "1", "-vf", s.vf(), "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        return Image.frombytes("RGB", (W, H), r.stdout[:W * H * 3])

    def compose(s, fr, t):
        z = zoom(t, s.els)
        zs = s.plan.get("zoom_src")   # [[начало, конец, зум], …] в секундах исходника — «прыгающий» наезд
        if zs:
            src = s.tl.src(t)
            for a, b, zz in zs:
                if a <= src < b: z *= zz
        if z > 1.001:
            ax, ay = 540, (s.look.eye + 80 if zs else 1000)
            fr = fr.resize((W, H), Image.BICUBIC, box=(ax - ax / z, ay - ay / z, ax + (W - ax) / z, ay + (H - ay) / z))
        cv = fr.convert("RGBA")
        for el in s.els:
            if el["s"] - 0.05 <= t < el["e"] + 0.05:
                getattr(s.look, el["kind"])(cv, el, t)
        if not hidden(t, s.plan, s.tl, s.els):
            s.look.subs(cv, t, s.chunks)
        return cv.convert("RGB")

    def check(s):
        msgs = []
        for el in s.els:
            if el["kind"] == "poster":
                big = fit(s.look.st["big_font"], el["big"], 240 if len(el["big"]) <= 6 else 210, 880)
                bottom = el.get("y", 440) + big.size * 0.5 + (90 if el.get("bottom") else 0) + 20
                if bottom > s.look.eye - 50:
                    msgs.append("плакат «%s» близко к глазам (низ %d, глаза ~%d) — укажи \"y\" выше или убери bottom"
                                % (el["big"], bottom, s.look.eye))
            if el["e"] - el["s"] < 0.6:
                msgs.append("элемент «%s» короче 0.6 с" % (el.get("big") or el.get("text")))
        return msgs


def cmd_sketch(a):
    pr = Proj(a.plan); p = pr.plan
    ts = [(min(el["s"] + 0.45, el["e"] - 0.1), el.get("big") or el.get("text")) for el in pr.els]
    free = [c for c in pr.chunks if not hidden((c["s"] + c["e"]) / 2, p, pr.tl, pr.els)]
    for c in free[::max(1, len(free) // 3)][:3]:
        ts.append(((c["s"] + c["e"]) / 2, "субтитры"))
    ts = sorted(ts)[:12]
    TWt, THt = 330, 587; cols = 4; rows = (len(ts) + cols - 1) // cols
    S = Image.new("RGB", (cols * (TWt + 12) + 12, rows * (THt + 60) + 12), (245, 245, 245)); d = ImageDraw.Draw(S)
    for i, (t, lab) in enumerate(ts):
        im = pr.compose(pr.grab(t), t)
        x, y = 12 + (i % cols) * (TWt + 12), 12 + (i // cols) * (THt + 60)
        S.paste(im.resize((TWt, THt)), (x, y))
        d.text((x + 4, y + THt + 8), "%.1f с · %s" % (t, lab), font=font("Inter-Medium", 22), fill=(20, 20, 20))
    os.makedirs("2-раскадровка", exist_ok=True)
    out = os.path.join("2-раскадровка", "%s_стиль%s_эскизы.jpg" % (p["name"], p["style"]))
    S.save(out, quality=90)
    msgs = pr.check()
    print("длина после вырезки: %.2f с" % pr.tl.dur)
    print("ЭСКИЗЫ:", out)
    print("ПРОВЕРКА:", "всё ок" if not msgs else "\n  - " + "\n  - ".join(msgs))


# ======================= audio / render =======================
def sfx_bank():
    rng = np.random.default_rng(1)
    def env(n, a, dec): t = np.arange(n) / SR; return np.minimum(t / a, 1) * np.exp(-t / dec)
    def pop():
        n = int(.14 * SR); t = np.arange(n) / SR; f = 700 * np.exp(-t * 12) + 220
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, .002, .05)
    def boom():
        n = int(.5 * SR); t = np.arange(n) / SR; f = 120 * np.exp(-t * 6) + 45
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, .003, .16)
    def tick():
        n = int(.09 * SR); t = np.arange(n) / SR
        return (np.sin(2 * np.pi * 2200 * t) * .6 + np.sin(2 * np.pi * 3300 * t) * .3) * env(n, .001, .018)
    def swish():
        n = int(.3 * SR); x = rng.standard_normal(n); y = np.convolve(x, np.ones(30) / 30, "same")
        return y / np.abs(y).max() * np.sin(np.pi * np.arange(n) / n) ** 2
    return dict(pop=pop(), boom=boom(), tick=tick(), swish=swish())


def cmd_render(a):
    pr = Proj(a.plan); p = pr.plan; tl = pr.tl
    wd = os.path.join(".work", p["name"]); os.makedirs(wd, exist_ok=True)
    msgs = pr.check()
    if msgs: print("ВНИМАНИЕ:", *msgs, sep="\n  ")
    # голос
    parts, lab = [], []
    for i, (x, y) in enumerate(tl.segs):
        parts.append("[0:a]atrim=%.3f:%.3f,asetpts=PTS-STARTPTS,afade=t=in:d=0.02,afade=t=out:st=%.3f:d=0.03[a%d]"
                     % (x, y, y - x - 0.03, i)); lab.append("[a%d]" % i)
    fc = ";".join(parts) + ";" + "".join(lab) + "concat=n=%d:v=0:a=1,highpass=f=70,afftdn=nf=-32:nr=10[ao]" % len(lab)
    vw = os.path.join(wd, "voice.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", p["source"], "-filter_complex", fc, "-map", "[ao]", "-ac", "1", "-ar",
         str(SR), "-c:a", "pcm_s16le", vw])
    with wave.open(vw) as w:
        voice = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    # громкость голоса до SFX: ориентир по RMS речи
    L = int(tl.dur * SR); mix = np.zeros(L + SR, np.float32); mix[:min(len(voice), L)] = voice[:L]
    B = sfx_bank()
    for a_, b_, z_ in p.get("zoom_src", []):
        for b in (tl.o(a_), tl.o(b_)):
            i = int(max(0, b - 0.12) * SR); snd = B["swish"]
            mix[i:i + len(snd)] += snd[:len(mix) - i] * 0.035 * (np.abs(voice).max() + 1e-6)
    for el in pr.els:
        if el["kind"] == "type":
            for j, ch in enumerate(el["text"]):
                if ch == " ": continue
                i = int((el["s"] + 0.2 + j * el.get("cps", 0.07)) * SR); snd = B["tick"] * (0.8 + 0.4 * ((j * 7) % 5) / 5)
                mix[i:i + len(snd)] += snd[:len(mix) - i] * 0.16 * (np.abs(voice).max() + 1e-6)
            snd = B["boom"]; i = int(el["s"] * SR); mix[i:i + len(snd)] += snd[:len(mix) - i] * .25 * (np.abs(voice).max() + 1e-6)
            continue
        i = int(max(0, el["s"] - 0.03) * SR)
        for nm, g in ({"poster": [("boom", .22), ("swish", .06)], "box": [("pop", .2)], "neon": [("pop", .2)],
                       "script": [("swish", .05)]}[el["kind"]]):
            snd = B[nm]; mix[i:i + len(snd)] += snd[:len(mix) - i] * g * (np.abs(voice).max() + 1e-6)
    mix = np.clip(mix[:L], -.98, .98)
    mw = os.path.join(wd, "mix.wav")
    with wave.open(mw, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    m = subprocess.run(["ffmpeg", "-hide_banner", "-i", mw, "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    m = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    mn = os.path.join(wd, "mixn.wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", mw, "-af",
         "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
         % (m["input_i"], m["input_tp"], m["input_lra"], m["input_thresh"], m["target_offset"]),
         "-ar", str(SR), "-c:a", "pcm_s16le", mn])
    # видео: весь исходник в 30 к/с, кадр для каждого выходного момента берём по точному времени исходника
    #        (trim по склейкам терял доли кадра на каждой склейке → картинка отставала от голоса)
    vfc = "[0:v]fps=30,%s[vo]" % pr.vf()
    os.makedirs("3-готово", exist_ok=True)
    out = a.out
    if not out:
        n = 1
        while os.path.exists("3-готово/%s_v%d.mp4" % (p["name"], n)): n += 1
        out = "3-готово/%s_v%d.mp4" % (p["name"], n)
    N = int(round(tl.dur * FPS))
    kbps = int(min(12000, (a.max_mb * 8 * 1024 * 0.92) / tl.dur - 192))
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", p["source"], "-filter_complex", vfc, "-map", "[vo]", "-f",
                            "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    src_i = -1
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r",
                            "30", "-i", "-", "-i", mn, "-map", "0:v", "-map", "1:a",
                            "-vf", "scale=out_color_matrix=bt709:in_range=full:out_range=tv,format=yuv420p",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "%dk" % kbps, "-bufsize",
                            "%dk" % (2 * kbps), "-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709",
                            "-colorspace", "bt709", "-c:a", "aac", "-b:a", "192k", "-t", "%.3f" % tl.dur,
                            "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    FS = W * H * 3; last = None; t0 = time.time()
    for i in range(N):
        want = int(round(tl.src(i / FPS) * 30))
        while src_i < want:
            buf = dec.stdout.read(FS)
            if len(buf) < FS: break
            src_i += 1
            if src_i >= want: last = Image.frombytes("RGB", (W, H), buf)
        enc.stdin.write(pr.compose(last, i / FPS).tobytes())
        if i % 150 == 0: print("кадр %d/%d  %.0f с" % (i, N, time.time() - t0), flush=True)
    enc.stdin.close(); enc.wait(); dec.kill()
    print("ГОТОВО:", out, "%.1f МБ, %.2f с" % (os.path.getsize(out) / 1e6, tl.dur))


def cmd_frames(a):
    out = os.path.splitext(a.video)[0] + "_кадры.jpg"
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.video],
                             capture_output=True, text=True).stdout)
    run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-vf", "fps=%f,scale=270:480,tile=6x2" % (12 / d),
         "-frames:v", "1", os.path.join(".work", os.path.basename(out))])
    print("КАДРЫ:", os.path.join(".work", os.path.basename(out)))


# ======================= окружение =======================
PKGS = ["numpy", "pillow", "opencv-python-headless<5", "faster-whisper"]   # в OpenCV 5 убрали Haar


def cmd_check(a):
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print("нет", tool, "→ apt-get install -y ffmpeg"); ok = False
    if shutil.which("ffmpeg"):
        flt = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
        if " zscale " not in flt:
            print("(инфо) в ffmpeg нет zscale — HDR-видео с iPhone будут выглядеть блекло")
    if not os.path.exists(VPY):
        print("нет окружения", VENV, "→ запусти setup"); ok = False
    else:
        r = subprocess.run([VPY, "-c", "import cv2, faster_whisper, numpy, PIL"], capture_output=True)
        if r.returncode: print("окружение неполное → запусти setup"); ok = False
    try:
        import numpy, PIL  # noqa
    except ImportError:
        print("в системном python нет numpy/pillow → запусти setup"); ok = False
    print("ГОТОВО" if ok else "НЕ ГОТОВО")
    sys.exit(0 if ok else 1)


def cmd_setup(a):
    if not shutil.which("ffmpeg"):
        subprocess.run("apt-get update -qq && apt-get install -y -qq ffmpeg", shell=True)
    pipi = [sys.executable, "-m", "pip", "install", "-q", "numpy", "pillow"]
    if subprocess.run(pipi).returncode:
        subprocess.run(pipi + ["--break-system-packages"])
    if shutil.which("uv"):
        run(["uv", "venv", "-q", "--allow-existing", "--python", "3.12", VENV])
        run(["uv", "pip", "install", "-q", "--python", VPY] + PKGS)
    else:
        run([sys.executable, "-m", "venv", VENV])
        run([VPY, "-m", "pip", "install", "-q"] + PKGS)
    print("ГОТОВО: окружение в", VENV)


# ======================= лицо =======================
FACES = r"""
import sys, json, cv2
src, out, rate = sys.argv[1], sys.argv[2], float(sys.argv[3])
cap = cv2.VideoCapture(src)
fps = cap.get(cv2.CAP_PROP_FPS) or 30
casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
step = max(1, int(round(fps / rate))); i = 0; res = []; fw = fh = 0
while True:
    ok = cap.grab()
    if not ok: break
    if i % step == 0:
        ok, fr = cap.retrieve()
        if not ok: break
        fh, fw = fr.shape[:2]
        sc = 640.0 / max(fw, fh)
        g = cv2.cvtColor(cv2.resize(fr, (int(fw * sc), int(fh * sc))), cv2.COLOR_BGR2GRAY)
        f = casc.detectMultiScale(g, 1.1, 5, minSize=(40, 40))
        it = dict(t=round(i / fps, 2))
        if len(f):
            x, y, w, h = max(f, key=lambda r: r[2] * r[3])
            # рамка Haar ~ брови..подбородок; макушка ~ на 35 % высоты выше
            it.update(x0=x / sc, y0=y / sc, x1=(x + w) / sc, y1=(y + h * 1.08) / sc, top=(y - 0.35 * h) / sc)
        res.append(it)
    i += 1
json.dump(dict(fw=fw, fh=fh, rate=rate, samples=res), open(out, "w"))
print("кадров: %d, лицо найдено: %d" % (len(res), sum(1 for r in res if "x0" in r)))
"""


def cmd_analyze(a):
    name = os.path.splitext(os.path.basename(a.video))[0]
    wd = os.path.join(".work", name); os.makedirs(wd, exist_ok=True)
    scr = os.path.join(wd, "_faces.py"); open(scr, "w").write(FACES)
    py = VPY if os.path.exists(VPY) else sys.executable
    run([py, scr, a.video, os.path.join(wd, "faces.json"), str(a.rate)])


# ======================= обложка =======================
def cmd_cover(a):
    pr = Proj(a.plan); p = pr.plan
    t_out = pr.tl.o(a.t)
    im = pr.grab(t_out).convert("RGBA")
    g = np.zeros((H, W), np.uint8)
    for y in range(1180, H): g[y, :] = int(235 * min(1, (y - 1180) / 380) ** 1.2)
    for y in range(0, 400): g[y, :] = max(g[y, 0], int(120 * (1 - y / 400)))
    lay = Image.new("RGBA", (W, H), (10, 10, 13, 0)); lay.putalpha(Image.fromarray(g)); im.alpha_composite(lay)
    acc = pr.look.acc
    big_f = pr.look.st["big_font"]
    if a.title:
        put(im, text_img(a.title.upper(), fit(big_f, a.title.upper(), 96, 880), (255, 255, 255, 255)), 540, 1440)
    if a.accent_line:
        put(im, text_img(a.accent_line.upper(), fit(big_f, a.accent_line.upper(), 200, 880), acc + (255,)), 540, 1570)
    if a.tag:
        d = ImageDraw.Draw(im, "RGBA"); f = font("Inter-Medium", 40); w = tw(f, a.tag)
        d.rounded_rectangle((540 - w / 2 - 34, 262, 540 + w / 2 + 34, 338), radius=38, fill=(15, 15, 20, 170),
                            outline=(255, 255, 255, 60), width=2)
        d.text((540, 300), a.tag, font=f, anchor="mm", fill=(255, 255, 255, 255))
    os.makedirs("3-готово", exist_ok=True)
    n = 1
    while os.path.exists("3-готово/%s_обложка_v%d.png" % (p["name"], n)): n += 1
    out = "3-готово/%s_обложка_v%d.png" % (p["name"], n)
    im.convert("RGB").save(out)
    print("ОБЛОЖКА:", out, "— проверь: заголовок не на лице, всё в зоне y 240–1680 (кроп сетки 3:4)")


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("words"); p.add_argument("video"); p.add_argument("--lang", default="ru")
    p.add_argument("--model", default="medium"); p.add_argument("--force", action="store_true")
    p = sp.add_parser("sketch"); p.add_argument("plan")
    p = sp.add_parser("render"); p.add_argument("plan"); p.add_argument("--out"); p.add_argument("--max-mb", type=float, default=90)
    p = sp.add_parser("frames"); p.add_argument("video")
    sp.add_parser("check"); sp.add_parser("setup")
    p = sp.add_parser("analyze"); p.add_argument("video"); p.add_argument("--rate", type=float, default=4.0)
    p = sp.add_parser("cover"); p.add_argument("plan"); p.add_argument("--t", type=float, required=True)
    p.add_argument("--title", default=""); p.add_argument("--accent-line", default=""); p.add_argument("--tag", default="")
    a = ap.parse_args()
    dict(words=cmd_words, sketch=cmd_sketch, render=cmd_render, frames=cmd_frames, check=cmd_check, setup=cmd_setup,
         analyze=cmd_analyze, cover=cmd_cover)[a.cmd](a)


if __name__ == "__main__":
    main()
