import sys; sys.path.insert(0,'.')
import reel, numpy as np
from PIL import Image, ImageDraw, ImageFilter
im = reel.grab(float(sys.argv[2])).convert("RGBA")
# градиент снизу
a = np.zeros((1920,1080), np.uint8)
for y in range(1180,1920): a[y,:] = int(235*min(1,(y-1180)/380)**1.2)
g = Image.new("RGBA",(1080,1920),(10,10,13,0)); g.putalpha(Image.fromarray(a)); im.alpha_composite(g)
# тонкая виньетка сверху
a2 = np.zeros((1920,1080), np.uint8)
for y in range(0,400): a2[y,:] = int(120*(1-y/400))
g2 = Image.new("RGBA",(1080,1920),(10,10,13,0)); g2.putalpha(Image.fromarray(a2)); im.alpha_composite(g2)
l1 = reel.text_layer("МОНТАЖ ДЕЛАЕТ", reel.font("Black", 84), (255,255,255,255))
l2 = reel.text_layer("CLAUDE", reel.font("Black", 190), reel.ACC+(255,))
reel.paste_scaled(im, l1, 540, 1440)
reel.paste_scaled(im, l2, 540, 1570)
# стеклянный тег сверху
d = ImageDraw.Draw(im, "RGBA"); f = reel.font("Bold", 40); txt = "ИИ-агент · прямо на телефоне"
w = reel.tw(f, txt)
d.rounded_rectangle((540-w/2-34, 262, 540+w/2+34, 338), radius=38, fill=(15,15,20,170), outline=(255,255,255,60), width=2)
d.text((540,300), txt, font=f, anchor="mm", fill=(255,255,255,255))
im.convert("RGB").save(sys.argv[1])
