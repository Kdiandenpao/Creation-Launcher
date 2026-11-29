"""CL 创造启动器图标 — 现代版：蓝紫渐变 + 咬合式 CL 字标"""
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path

S = 512
SS = 4
W = S * SS

# ---------- 阴影 ----------
shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
sd = ImageDraw.Draw(shadow)
pad = int(W * 0.055)
sd.rounded_rectangle([pad, pad + int(W * 0.022), W - pad, W - pad + int(W * 0.022)],
                     radius=int(W * 0.235), fill=(50, 60, 160, 95))
shadow = shadow.filter(ImageFilter.GaussianBlur(int(W * 0.028)))

# ---------- 底色：对角渐变 ----------
img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
c1 = (88, 138, 255)
c2 = (128, 92, 255)
for i in range(W * 2):
    t = i / (W * 2)
    col = (int(c1[0] + (c2[0] - c1[0]) * t),
           int(c1[1] + (c2[1] - c1[1]) * t),
           int(c1[2] + (c2[2] - c1[2]) * t), 255)
    d.line([(i, 0), (0, i)], fill=col)
    d.line([(W, i), (i, W)], fill=col)

mask = Image.new("L", (W, W), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.235), fill=255)
img.putalpha(mask)

# ---------- 字标 ----------
def load_font(px):
    for p in ("C:/Windows/Fonts/bahnschrift.ttf",
              "C:/Windows/Fonts/segoeuib.ttf",
              "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(p, px)
        except Exception:
            continue
    return ImageFont.load_default()

fs = int(W * 0.50)
f = load_font(fs)

text_layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
td = ImageDraw.Draw(text_layer)

# 分别量 C 和 L，做负字距咬合
cw = td.textlength("C", font=f)
lw = td.textlength("L", font=f)
overlap = int(W * 0.035)              # 咬合量
total = cw + lw - overlap
x0 = (W - total) / 2
bb = td.textbbox((0, 0), "CL", font=f)
cap_h = bb[3] - bb[1]
y0 = (W - cap_h) / 2 - bb[1]

td.text((x0, y0), "C", font=f, fill=(255, 255, 255, 255))
td.text((x0 + cw - overlap, y0), "L", font=f, fill=(255, 255, 255, 255))

# 字标投影
sh = text_layer.filter(ImageFilter.GaussianBlur(int(W * 0.010)))
sh_tinted = Image.new("RGBA", (W, W), (0, 0, 0, 0))
sh_tinted.putalpha(sh.getchannel("A").point(lambda a: int(a * 0.35)))
sh_tinted_colored = Image.new("RGBA", (W, W), (20, 30, 90, 255))
sh_tinted_colored.putalpha(sh_tinted.getchannel("A"))

img = Image.alpha_composite(img, sh_tinted_colored)
img.alpha_composite(text_layer)

# ---------- 右侧小方块点缀（呼应"创造"） ----------
acc = Image.new("RGBA", (W, W), (0, 0, 0, 0))
ad = ImageDraw.Draw(acc)
bx = int(W * 0.735)
by = int(W * 0.245)
bs = int(W * 0.085)
ad.rounded_rectangle([bx, by, bx + bs, by + bs], radius=int(bs * 0.22),
                     fill=(255, 255, 255, 235))
img.alpha_composite(acc)

out = Image.alpha_composite(shadow, img).resize((S, S), Image.LANCZOS)

ico = Path(__file__).with_name("icon.ico")
png = Path(__file__).with_name("icon.png")
out.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
out.save(png)
print("咬合字标版已生成")
