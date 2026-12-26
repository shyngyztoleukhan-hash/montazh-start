#!/usr/bin/env python3
"""Закреплённый шаблон «Серия» для стилей A «Плакат» и B «Неон» — то, что пользователь уже одобрил
на роликах с папой (papa1–3, papa1A). Надстройка над reels.py: всё, что умеет reels.py, работает,
плюс:
  • наезды камеры на говорящего (plan["shots"] + трек лиц, faces) — без среза лиц;
  • неон в несколько строк «строка1|строка2» (B), сверху pos:"top";
  • белая карточка-стикер (plan["sticker"]) — «Понял быстрее, чем мои клиенты 😅»;
  • финальная карточка-вопрос (plan["final"]) — затемнение последнего кадра + текст стиля;
  • заставка (plan["title_card"]) — тёмный экран с белым заголовком в начале (по желанию);
  • обложка в фирменном виде серии (cover).

Запуск из корня проекта:
  S="python3 .claude/skills/montazh/scripts/series.py"
  $S faces  <видео> .work/<имя>/ftrack.json          # трек лиц (анфас + профиль), 4 кадра/с
  $S sketch .work/<имя>/plan.json [t1,t2,...]         # → 2-раскадровка/<имя>_стиль<X>_эскизы.jpg
  $S render .work/<имя>/plan.json                     # → 3-готово/<имя>_vN.mp4 (в фоне!)
  $S cover  <видео> <сек> 3-готово/<имя>_обложка_v1.png "БЕЛАЯ СТРОКА|ВТОРАЯ" "акцент|строки" [--style B|A]

Поля plan.json сверх reels.py:
  "faces": ".work/<имя>/ftrack.json", "track_mix": 0.85,
  "shots": [{"s":0,"e":4.4,"on":"B|L|R","z0":1.0,"z1":1.06,"snap":false}, ...]   # B — оба, L/R — левый/правый
  "sticker": {"s":31.2,"e":32.8,"lines":["Понял быстрее,","чем мои клиенты"],"emoji":"😅","y":400},
  "final": {"len":2.4,"text":"А твои родители|понимают, чем ты|занимаешься?"},
  "title_card": {"len":2.2,"text":"Зачем эксперту продюсер"}
"""
import json, math, os, subprocess, sys, types, wave
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reels as R
from reels import Image, ImageDraw, ImageFilter, ImageFont, np, W, H, FPS, SR, clamp, ease, eio, back

EMOJI_FONT = "/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"


# ---------------- неон в несколько строк ----------------
def neon_ml(s, cv, el, t):
    k = back((t - el["s"]) / 0.3); ko = 1 - eio((t - el["e"] + 0.12) / 0.12)
    if k <= 0 or ko <= 0 or t >= el["e"]: return
    lines = el["text"].split("|")
    y0 = s.st["sub_y"] if el.get("pos", "sub") == "sub" else el.get("y", 360)
    size = min(R.fit(s.st["key_font"], l, 118, 860).size for l in lines)
    f = R.font(s.st["key_font"], size); lh = size * 1.08
    if el.get("frame"):   # неоновая рамка вокруг всех строк
        size = min(R.fit(s.st["key_font"], l, 104, 760).size for l in lines); f = R.font(s.st["key_font"], size); lh = size * 1.08
        tc = R.hexrgb(el["text_color"]) if el.get("text_color") else s.acc
        ims = [R.text_img(l, f, tc + (255,), False) for l in lines]; ims = [m.crop(m.getbbox()) for m in ims]
        px, py, b = 54, 42, 30; tw_ = max(m.width for m in ims); th = int(lh * (len(lines) - 1) + ims[-1].height)
        fr = Image.new("RGBA", (tw_ + 2 * px + 2 * b, th + 2 * py + 2 * b), (0, 0, 0, 0))
        ImageDraw.Draw(fr).rounded_rectangle((b, b, fr.width - b - 1, fr.height - b - 1), 28, outline=s.acc + (255,), width=7,
                                             fill=(0, 0, 0, 120) if el.get("text_color") else None)
        for i, m in enumerate(ims): fr.alpha_composite(m, ((fr.width - m.width) // 2, int(b + py + i * lh)))
        gl = Image.new("RGBA", fr.size, (0, 0, 0, 0))
        ImageDraw.Draw(gl).rounded_rectangle((b, b, fr.width - b - 1, fr.height - b - 1), 28, outline=s.acc + (255,), width=7)
        glow = gl.filter(ImageFilter.GaussianBlur(16)); sc = 0.8 + 0.2 * clamp(k, 0, 1.2)
        R.put(cv, glow, 540, y0, sc, clamp(k) * ko); R.put(cv, glow, 540, y0, sc, clamp(k) * ko * 0.6)
        R.put(cv, fr, 540, y0, sc, clamp(k) * ko); return
    for i, l in enumerate(lines):
        y = y0 + (i - (len(lines) - 1) / 2) * lh
        im = R.text_img(l, f, s.acc + (255,), False)
        glow = im.filter(ImageFilter.GaussianBlur(16))
        sc = 0.8 + 0.2 * clamp(k, 0, 1.2)
        R.put(cv, glow, 540, y, sc, clamp(k) * ko * 0.9)
        R.put(cv, im, 540, y, sc, clamp(k) * ko)
R.Look.neon = neon_ml


# ---------------- камера: наезды на говорящего ----------------
class Cam:
    def __init__(s, plan, n):
        fc = json.load(open(plan["faces"]))
        med = {}
        for k in "LR":
            pts = [r[k][:2] for r in fc if r[k]]
            med[k] = np.median(pts, axis=0) if pts else np.array([300.0 if k == "L" else 800.0, 1000.0])
        mix = plan.get("track_mix", 0.85)
        def track(k):
            ts = np.array([r["t"] for r in fc]); xs = []; last = med[k]
            for r in fc:
                if r[k]: last = mix * np.array(r[k][:2]) + (1 - mix) * med[k]
                xs.append(last)
            xs = np.array(xs); tt = np.arange(n) / FPS
            return np.stack([np.interp(tt, ts, xs[:, 0]), np.interp(tt, ts, xs[:, 1])], 1)
        tr = {k: track(k) for k in "LR"}
        tx = np.zeros(n); ty = np.zeros(n); tz = np.ones(n); oy = np.zeros(n)
        for i in range(n):
            t = i / FPS; tgt, z = "B", 1.0
            for sh in plan.get("shots", []):
                if sh["s"] <= t < sh["e"]:
                    u = (t - sh["s"]) / max(0.1, sh["e"] - sh["s"])
                    tgt = sh["on"]; z = sh["z0"] + (sh["z1"] - sh["z0"]) * eio(u)
            if tgt == "B":
                p = (tr["L"][i] + tr["R"][i]) / 2; tx[i], ty[i], oy[i] = p[0], p[1], 1150
            else:
                tx[i], ty[i] = tr[tgt][i]; oy[i] = 1080
            tz[i] = z
        k = 9
        ker = np.hanning(k + 2)[1:-1]; ker /= ker.sum()
        sm = lambda a: np.convolve(np.pad(a, k, mode="edge"), ker, "same")[k:-k]
        kp = int(plan.get("cam_smooth", k))           # сглаживание положения (кадры): больше = камера спокойнее
        kerp = np.hanning(kp + 2)[1:-1]; kerp /= kerp.sum()
        smp = lambda a: np.convolve(np.pad(a, kp, mode="edge"), kerp, "same")[kp:-kp]
        s.x, s.y, s.z, s.oy = smp(tx), smp(ty), sm(tz), sm(oy)
        for sh in plan.get("shots", []):            # «рывок» без сглаживания
            if sh.get("snap"):
                a = int(sh["s"] * FPS)
                for j in range(a, min(n, a + 5)):
                    s.z[j] = tz[j] - (tz[j] - tz[max(0, a - 1)]) * (1 - ease((j - a) / 4))

    def box(s, i):
        i = min(i, len(s.z) - 1); z = max(1.0, s.z[i]); w, h = W / z, H / z
        l = clamp(s.x[i] - 540 / z, 0, W - w); t = clamp(s.y[i] - s.oy[i] / z, 0, H - h)
        return (l, t, l + w, t + h)


# ---------------- карточка-стикер ----------------
_EMO = None
def emoji_img(ch, size):
    global _EMO
    if _EMO is None: _EMO = ImageFont.truetype(EMOJI_FONT, 109)
    im = Image.new("RGBA", (140, 140), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((6, 6), ch, font=_EMO, embedded_color=True)
    im = im.crop(im.getbbox())
    return im.resize((size, int(size * im.height / im.width)), Image.LANCZOS)


def sticker(cv, nn, dt):
    txt = nn["lines"]; f = R.font("Montserrat-Bold", 62)
    em = emoji_img(nn.get("emoji", ""), 76) if nn.get("emoji") else None
    tw = max(f.getlength(l) for l in txt) + (100 if em else 0)
    w, h = int(tw + 90), int(82 * len(txt) + 60)
    card = Image.new("RGBA", (w + 60, h + 60), (0, 0, 0, 0)); d = ImageDraw.Draw(card)
    sh = Image.new("RGBA", card.size, (0, 0, 0, 0)); ImageDraw.Draw(sh).rounded_rectangle((30, 38, 30 + w, 38 + h), 34, fill=(0, 0, 0, 120))
    card.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    d.rounded_rectangle((30, 30, 30 + w, 30 + h), 34, fill=(255, 255, 255, 245))
    for i, l in enumerate(txt):
        d.text((30 + 45, 30 + 30 + 82 * i + 41), l, font=f, anchor="lm", fill=(20, 16, 30))
    if em: card.alpha_composite(em, (30 + w - 45 - em.width, 30 + h // 2 - em.height // 2))
    k = back(dt / 0.35)
    card = card.rotate(-3.5, resample=Image.BICUBIC, expand=True)
    R.put(cv, card, 540, nn.get("y", 420) + 40 * (1 - ease(dt / 0.3)), 0.5 + 0.5 * k, clamp(dt / 0.08))



# ---------------- карточки-скриншоты (сторис и т.п.) ----------------
_ov_cache = {}
def _ov_img(path, w):
    key = (path, w)
    if key not in _ov_cache:
        im = Image.open(path).convert("RGB"); h = int(im.height * w / im.width)
        im = im.resize((w, h), Image.LANCZOS)
        m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), 26, fill=255)
        b = 6; card = Image.new("RGBA", (w + 2 * b, h + 2 * b), (0, 0, 0, 0))
        ImageDraw.Draw(card).rounded_rectangle((0, 0, w + 2 * b - 1, h + 2 * b - 1), 30, fill=(255, 255, 255, 255))
        im = im.convert("RGBA"); im.putalpha(m); card.alpha_composite(im, (b, b))
        sh = Image.new("RGBA", (card.width + 80, card.height + 80), (0, 0, 0, 0))
        sm = Image.new("L", card.size, 0); sm.paste(card.split()[3])
        sh.paste((0, 0, 0, 150), (40, 52), sm); sh = sh.filter(ImageFilter.GaussianBlur(18)); sh.alpha_composite(card, (40, 40))
        _ov_cache[key] = sh
    return _ov_cache[key]

def overlays(cv, p, t):
    ovs = p.get("overlays", [])
    for j, o in enumerate(ovs):
        nxt = ovs[j + 1]["s"] if j + 1 < len(ovs) else 1e9
        out_t = 0.0 if nxt - o["e"] < 0.15 else 0.22
        if not (o["s"] <= t < o["e"] + out_t): continue
        dt = t - o["s"]; k = back(dt / 0.32); a = clamp(dt / 0.1)
        if t > o["e"]: a *= 1 - (t - o["e"]) / out_t
        rot = o.get("rot", -4 if j % 2 == 0 else 3)
        if o.get("plain"):   # готовая плашка без рамки и поворота
            im = Image.open(o["img"]).convert("RGBA")
            R.put(cv, im, o.get("x", 540), o.get("y", 260) - 30 * (1 - clamp(k)), 0.85 + 0.15 * clamp(k, 0, 1.1), a); continue
        im = _ov_img(o["img"], o.get("w", 360))
        im = im.rotate(rot * (0.4 + 0.6 * clamp(k, 0, 1)), Image.BICUBIC, expand=True)
        R.put(cv, im, o.get("x", 260), o.get("y", 1240) + 70 * (1 - clamp(k)), 0.7 + 0.3 * clamp(k, 0, 1.15), a)


# ---------------- сборка кадра ----------------
_orig = R.Proj.compose
_cam = {}
def compose(s, fr, t):
    p = s.plan
    if p.get("faces") and p.get("shots"):
        key = id(s)
        if key not in _cam: _cam[key] = Cam(p, int(s.tl.dur * FPS) + 2)
        b = _cam[key].box(int(round(t * FPS)))
        if abs(b[2] - b[0] - W) > 0.5: fr = fr.resize((W, H), Image.BICUBIC, box=b)
    ov_on = any(o["s"] - 0.05 <= t < o["e"] + 0.25 for o in p.get("overlays", []) if not o.get("plain"))
    s.look.sub_x = p.get("overlay_sub_x", 700) if ov_on else 540   # субтитры отходят от карточки
    if p.get("sub_y") and s.look.st.get("sub_y") != p["sub_y"]: s.look.st = dict(s.look.st, sub_y=p["sub_y"])   # своя высота субтитров
    if p.get("sub_look") and not s.look.st.get("_sl"): s.look.st = dict(s.look.st, _sl=1, **p["sub_look"])   # шрифт/размер/режим субтитров
    im = _orig(s, fr, t)
    for st in p.get("stickers", []) + ([p["sticker"]] if p.get("sticker") else []):
        if st["s"] <= t < st["e"] + 0.2:
            cv = im.convert("RGBA"); sticker(cv, st, t - st["s"]); im = cv.convert("RGB")
    if p.get("overlays"):
        cv = im.convert("RGBA"); overlays(cv, p, t); im = cv.convert("RGB")
    if p.get("emojis"):
        cv = im.convert("RGBA"); emojis(cv, p, t, s.tl); im = cv.convert("RGB")
    return im


def emojis(cv, p, t, tl):   # смайлик всплывает у головы, чуть покачивается (времена — исходника)
    for e0 in p["emojis"]:
        e = dict(e0, s=tl.o(e0["s"]), e=tl.o(e0["e"]))
        if not (e["s"] <= t < e["e"] + 0.2): continue
        dt = t - e["s"]; k = back(dt / 0.35); a = clamp(dt / 0.1) * (1 - clamp((t - e["e"]) / 0.2))
        im = emoji_img(e["emoji"], e.get("size", 120)).rotate(8 * math.sin(dt * 2.4), Image.BICUBIC, expand=True)
        R.put(cv, im, e.get("x", 840), e.get("y", 470) - 12 * math.sin(dt * 1.8) + 40 * (1 - clamp(k)), 0.4 + 0.6 * clamp(k, 0, 1.2), a)
R.Proj.compose = compose


def big_lines(cv, look, text, y0, dt, style):
    k = back((dt - 0.15) / 0.3)
    if k <= 0: return
    if style == "A":
        lines = text.upper().split("|")
        size = min(R.fit(look.st["big_font"], l, 150, 880).size for l in lines); f = R.font(look.st["big_font"], size)
        for i, l in enumerate(lines):
            y = y0 + (i - (len(lines) - 1) / 2) * size * 1.05
            R.put(cv, R.text_img(l, f, look.acc + (255,), True), 540, y, 1.15 - 0.15 * clamp(k, 0, 1.2), clamp(k))
    else:
        neon_ml(look, cv, dict(s=0.15, e=99, text=text, pos="top", y=y0), dt)


def final_frame(pr, last, dt):
    cv = last.convert("RGBA")
    cv.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(165 * ease(dt / 0.3)))))
    big_lines(cv, pr.look, pr.plan["final"]["text"], 900, dt, pr.plan["style"])
    return cv.convert("RGB")


def title_frame(first, text, dt, n, color=None):
    """Заставка: затемнение, слова вылетают по одному (pop + свечение). color — цвет текста (по умолчанию белый)."""
    dim = ease(dt / 0.35)
    cv = Image.blend(first, first.filter(ImageFilter.GaussianBlur(9)), dim).convert("RGBA")
    cv.alpha_composite(Image.new("RGBA", (W, H), (0, 0, 0, int(195 * dim))))
    col = tuple(color or (255, 255, 255)) + (255,)
    lines = text.split("|") if "|" in text else None
    if not lines:
        f0 = R.font("Montserrat-ExtraBold", 92); d = ImageDraw.Draw(cv); lines = []; cur = ""
        for w_ in text.split():
            if d.textlength((cur + " " + w_).strip(), font=f0) > 880: lines.append(cur); cur = w_
            else: cur = (cur + " " + w_).strip()
        lines.append(cur)
    size = min(R.fit("Montserrat-ExtraBold", l, 104, 900).size for l in lines); f = R.font("Montserrat-ExtraBold", size)
    lh = size * 1.18; y0 = 960 - (len(lines) - 1) * lh / 2; k_ = 0
    for i, l in enumerate(lines):
        ws = l.split(); d = ImageDraw.Draw(cv); sp = d.textlength(" ", font=f)
        wl = [d.textlength(w_, font=f) for w_ in ws]; x = 540 - (sum(wl) + sp * (len(ws) - 1)) / 2
        for w_, ww in zip(ws, wl):
            t0 = 0.3 + 0.13 * k_; k_ += 1
            k = back((dt - t0) / 0.28)
            if k > 0:
                im = R.text_img(w_, f, col, False)
                R.put(cv, im.filter(ImageFilter.GaussianBlur(14)), x + ww / 2, y0 + i * lh, 0.6 + 0.4 * clamp(k, 0, 1.2), clamp(k) * 0.85)
                R.put(cv, im, x + ww / 2, y0 + i * lh + 40 * (1 - clamp(k)), 0.6 + 0.4 * clamp(k, 0, 1.2), clamp(k))
            x += ww + sp
    out = cv.convert("RGB")
    fo = clamp((n - dt) / 0.2)
    return Image.blend(Image.new("RGB", (W, H)), out, fo) if fo < 1 else out


def sketch(path, ts=None):
    pr = R.Proj(path)
    if not ts:
        ts = sorted({round(min(el["s"] + 0.45, el["e"] - 0.1), 2) for el in pr.els if el["s"] < pr.tl.dur})
        if pr.plan.get("sticker"): ts.append(pr.plan["sticker"]["s"] + 0.6)
    tw_, th = 270, 480; cols = 6; allt = list(ts) + ([pr.tl.dur + 1.2] if pr.plan.get("final") else [])
    rows = (len(allt) + cols - 1) // cols
    S = Image.new("RGB", (cols * (tw_ + 8) + 8, rows * (th + 36) + 8), (240, 240, 240)); d = ImageDraw.Draw(S)
    for k, t in enumerate(allt):
        if t < pr.tl.dur: im = pr.compose(pr.grab(t), t)
        else:
            last = pr.compose(pr.grab(pr.tl.dur - 0.05), pr.tl.dur - 0.05); im = final_frame(pr, last, t - pr.tl.dur)
        x, y = 8 + (k % cols) * (tw_ + 8), 8 + (k // cols) * (th + 36)
        S.paste(im.resize((tw_, th), Image.LANCZOS), (x, y))
        d.text((x + 4, y + th + 6), "%.1f с" % t, font=R.font("Inter-Medium", 22), fill=(20, 20, 20))
    out = "2-раскадровка/%s_стиль%s_эскизы.jpg" % (pr.plan["name"], pr.plan["style"])
    os.makedirs("2-раскадровка", exist_ok=True); S.save(out, quality=88); print("ЭСКИЗЫ:", out)


def _encode_frames(frames_fn, n, audio_events, out, length):
    B = R.sfx_bank(); a = np.zeros(int(length * SR), np.float32)
    for nm, t0, g in audio_events:
        i = int(t0 * SR); a[i:i + len(B[nm])] += B[nm][:len(a) - i].astype(np.float32) * g
    aw = out[:-4] + ".wav"
    with wave.open(aw, "wb") as w_:
        w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(SR)
        w_.writeframes((np.clip(a, -1, 1) * 32767 * 0.5).astype(np.int16).tobytes())
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", "30",
                            "-i", "-", "-i", aw, "-map", "0:v", "-map", "1:a", "-vf", "format=yuv420p", "-c:v", "libx264",
                            "-crf", "18", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", "-shortest", out], stdin=subprocess.PIPE)
    for i in range(n): enc.stdin.write(frames_fn(i / FPS).tobytes())
    enc.stdin.close(); enc.wait()


def _grab_out(video, sseof=None, ss=None):
    args = ["ffmpeg", "-v", "error"] + (["-sseof", str(sseof)] if sseof is not None else ["-ss", str(ss)]) + \
           ["-i", video, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(args, stdout=subprocess.PIPE).stdout
    return Image.frombytes("RGB", (W, H), r[:W * H * 3])


def render(path, max_mb=80):
    pr = R.Proj(path); p = pr.plan
    wd = ".work/%s" % p["name"]; os.makedirs(wd, exist_ok=True)
    body = wd + "/body.mp4"
    R.cmd_render(types.SimpleNamespace(plan=path, out=body, max_mb=max_mb))
    if p.get("overlays"):   # свист + щелчок на каждой карточке
        B = R.sfx_bank(); L = int((pr.tl.dur + 1) * SR); a = np.zeros(L, np.float32)
        for o in p["overlays"]:
            for nm, d0, g in (("swish", -0.03, 0.5), ("pop", 0.05, 0.35)):
                i = int(max(0, o["s"] + d0) * SR); a[i:i + len(B[nm])] += B[nm][:L - i] * g
        aw = wd + "/ov.wav"
        with wave.open(aw, "wb") as w_:
            w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(SR)
            w_.writeframes((np.clip(a, -1, 1) * 32767 * 0.25).astype(np.int16).tobytes())
        b2 = wd + "/body_ov.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", body, "-i", aw, "-filter_complex",
                        "[0:a][1:a]amix=inputs=2:duration=first:normalize=0[a]", "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "192k", b2], check=True)
        os.replace(b2, body)
    parts = []
    if p.get("title_card"):
        tc = p["title_card"]; n = int(tc.get("len", 2.2) * FPS); first = _grab_out(body, ss=0)
        col = R.hexrgb(tc["color"]) if tc.get("color") else None
        nw = len(tc["text"].replace("|", " ").split())
        ev = [("swish", 0.0, 0.12), ("boom", 0.3, 0.35)] + [("tick", 0.3 + 0.13 * j, 0.1) for j in range(1, nw)]
        _encode_frames(lambda t: title_frame(first, tc["text"], t, tc.get("len", 2.2), col), n, ev, wd + "/title.mp4", tc.get("len", 2.2))
        parts.append(wd + "/title.mp4")
    parts.append(body)
    if p.get("final"):
        fn = p["final"]; n = int(fn["len"] * FPS); last = _grab_out(body, sseof=-0.1)
        _encode_frames(lambda t: final_frame(pr, last, t), n, [("swish", 0.0, 0.12), ("pop", 0.15, 0.3)], wd + "/card.mp4", fn["len"])
        parts.append(wd + "/card.mp4")
    k = 1
    while os.path.exists("3-готово/%s_v%d.mp4" % (p["name"], k)): k += 1
    out = "3-готово/%s_v%d.mp4" % (p["name"], k)
    if len(parts) == 1:
        os.replace(body, out)
    else:
        ins = sum((["-i", x] for x in parts), [])
        fc = "".join("[%d:v][%d:a]" % (i, i) for i in range(len(parts))) + "concat=n=%d:v=1:a=1[v][a]" % len(parts)
        subprocess.run(["ffmpeg", "-v", "error", "-y"] + ins + ["-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264",
                        "-crf", "19", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-movflags", "+faststart", out], check=True)
    print("ГОТОВО:", out, "%.1f МБ" % (os.path.getsize(out) / 1e6))


def faces(src, out):
    import cv2
    Wd, Hd, F = 540, 960, 4
    pp = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-vf", "fps=%d,scale=%d:%d,format=gray" % (F, Wd, Hd), "-f", "rawvideo", "-"],
                          stdout=subprocess.PIPE)
    fr = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    pf = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_profileface.xml")
    res = []; i = 0
    while True:
        b = pp.stdout.read(Wd * Hd)
        if len(b) < Wd * Hd: break
        f = np.frombuffer(b, np.uint8).reshape(Hd, Wd)
        fs = list(fr.detectMultiScale(f, 1.1, 5, minSize=(70, 70))) + list(pf.detectMultiScale(f, 1.1, 5, minSize=(70, 70)))
        fs += [(Wd - x - w, y, w, h) for (x, y, w, h) in pf.detectMultiScale(cv2.flip(f, 1), 1.1, 5, minSize=(70, 70))]
        L = Rr = None
        for (x, y, w, h) in fs:
            c = (float(2 * (x + w / 2)), float(2 * (y + h / 2)), float(2 * w))
            if c[1] < 500 or c[1] > 1600: continue
            if c[0] < 560: L = c if (L is None or c[2] > L[2]) else L
            else: Rr = c if (Rr is None or c[2] > Rr[2]) else Rr
        res.append(dict(t=i / F, L=L, R=Rr)); i += 1
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    json.dump(res, open(out, "w"))
    for k in "LR":
        v = [r[k] for r in res if r[k]]
        print(k, len(v), "/", len(res), "кадров с лицом")


def cover(src, t, out, white, accent, style="B", color=None):
    im = _grab_out(src, ss=t).convert("RGBA")
    g = np.zeros((H, W), np.uint8)
    for y in range(0, 1000): g[y, :] = int(150 * (1 - y / 1000) ** 1.3)
    lay = Image.new("RGBA", (W, H), (8, 8, 12, 0)); lay.putalpha(Image.fromarray(g)); im.alpha_composite(lay)
    acc = R.hexrgb(color or R.STYLES[style]["accent"]) + (255,)
    y = 290; fw = R.font("Montserrat-ExtraBold", 80)
    for l in white.split("|"):
        ti = R.text_img(l, fw, (255, 255, 255, 255), False)
        sh = Image.new("RGBA", ti.size, (0, 0, 0, 0)); sh.putalpha(ti.getchannel("A").filter(ImageFilter.GaussianBlur(8)))
        R.put(im, sh, 540, y + 4, 1, 0.6); R.put(im, ti, 540, y, 1, 1); y += 100
    y += 40
    af = "Oswald-Bold" if style == "A" else "Inter-ExtraBoldItalic"
    lines = [l.upper() if style == "A" else l for l in accent.split("|")]
    size = min(R.fit(af, l, 150, 900).size for l in lines); fa = R.font(af, size)
    for l in lines:
        ti = R.text_img(l, fa, acc, style == "A")
        if style != "A": R.put(im, ti.filter(ImageFilter.GaussianBlur(20)), 540, y, 1, 0.9)
        R.put(im, ti, 540, y, 1, 1); y += size * 1.08
    im.convert("RGB").save(out); print("ОБЛОЖКА:", out, "— проверь: текст выше голов, лица целиком")


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "sketch": sketch(sys.argv[2], [float(x) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else None)
    elif c == "render": render(sys.argv[2])
    elif c == "faces": faces(sys.argv[2], sys.argv[3])
    elif c == "cover":
        st = sys.argv[sys.argv.index("--style") + 1] if "--style" in sys.argv else "B"
        cover(sys.argv[2], float(sys.argv[3]), sys.argv[4], sys.argv[5], sys.argv[6], st, sys.argv[sys.argv.index("--color") + 1] if "--color" in sys.argv else None)
    else: print(__doc__)
