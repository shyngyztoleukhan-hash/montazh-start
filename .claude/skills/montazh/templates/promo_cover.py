import sys; sys.argv = ['x']
exec(open('/home/user/montazh-start/.work/video4/promo.py').read().split('if __name__')[0])
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
CW, CH = 1080, 1920
def bg(ts, blur=0):
    im = Image.fromarray(grab(ts)); s = CW / im.width
    im = im.resize((CW, int(im.height * s)), Image.LANCZOS)
    y = (im.height - CH) // 2; im = im.crop((0, y, CW, y + CH))
    if blur: im = im.filter(ImageFilter.GaussianBlur(blur))
    return im
def grad(im, top, bot):
    g = Image.new("L", (1, CH))
    for y in range(CH):
        a = max(top * (1 - y / 900) if y < 900 else 0, bot * (y - 1000) / 920 if y > 1000 else 0)
        g.putpixel((0, y), int(max(0, min(255, a))))
    g = g.resize((CW, CH)); black = Image.new("RGB", (CW, CH), (8, 8, 10))
    return Image.composite(black, im, g)
def ctext(d, y, t, f, fill, stroke=0):
    d.text((CW // 2, y), t, font=f, fill=fill, anchor="mm", stroke_width=stroke, stroke_fill=(0, 0, 0))
def pill(d, y, t, f, fg, bgc, padx=34, h=None):
    w = d.textlength(t, font=f); h = h or int(f.size * 1.45)
    d.rounded_rectangle((CW / 2 - w / 2 - padx, y - h / 2, CW / 2 + w / 2 + padx, y + h / 2), radius=h // 2 if h < 90 else 26, fill=bgc)
    d.text((CW // 2, y + 2), t, font=f, fill=fg, anchor="mm")
OR = (255, 138, 31)
def make(out, ts, blur, top=235, bot=235, ypos=470):
    im = grad(bg(ts, blur), top, bot); d = ImageDraw.Draw(im)
    pill(d, ypos - 150, "КУРС · МОНТАЖ С ТЕЛЕФОНА", F("Montserrat-Bold", 34), (20, 20, 20), OR, h=64)
    ctext(d, ypos, "Как я делаю", F("Montserrat-Black", 96), (255, 255, 255), 3)
    pill(d, ypos + 135, "МОНТАЖ", F("Montserrat-Black", 128), (20, 20, 20), OR, padx=40, h=170)
    ctext(d, ypos + 275, "в Claude с телефона", F("Montserrat-Black", 76), (255, 255, 255), 3)
    pill(d, 1520, "пишите в директ «МОНТАЖ»", F("Montserrat-Bold", 42), (255, 255, 255), (20, 20, 22), h=84)
    im.save(out, quality=95)
make(sys.argv_out[0] if False else "/home/user/montazh-start/2-раскадровка/video4_обложка_1.jpg", 373.4, 0, top=255, bot=200)
make("/home/user/montazh-start/2-раскадровка/video4_обложка_2.jpg", 156.0, 6, top=210, bot=210)
