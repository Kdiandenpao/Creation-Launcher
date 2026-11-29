"""CL 创造启动器图标 — 深色底 + 镂空方框 + 淡蓝大写C + 深蓝小写l"""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

S = 512
SS = 4
W = S * SS

BG = (18, 21, 29, 255)          # 深色底
FRAME = (58, 68, 92, 255)       # 镂空方框（灰蓝）
C_COLOR = (143, 184, 255, 255)  # 淡蓝 - 大写 C
L_COLOR = (49, 89, 199, 255)    # 深蓝 - 小写 l

img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 深色圆角底
d.rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.19), fill=BG)

# 镂空方框
m = int(W * 0.155)
d.rounded_rectangle([m, m, W - m, W - m], radius=int(W * 0.035),
                    outline=FRAME, width=int(W * 0.028))

# 字体
def font(px):
    for p in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(p, px)
        except Exception:
            continue
    return ImageFont.load_default()

fC = font(int(W * 0.40))    # 大写 C
fl = font(int(W * 0.34))    # 小写 l

# 量尺寸
bc = d.textbbox((0, 0), "C", font=fC)
c_w = bc[2] - bc[0]
c_h = bc[3] - bc[1]
bl = d.textbbox((0, 0), "l", font=fl)
l_w = bl[2] - bl[0]
l_h = bl[3] - bl[1]

gap = int(W * 0.045)        # 字母间距
total = c_w + gap + l_w
x0 = (W - total) / 2
# 让两个字母底部对齐
base_y = W * 0.5 + max(c_h, l_h) / 2

d.text((x0 - bc[0], base_y - c_h - bc[1]), "C", font=fC, fill=C_COLOR)
d.text((x0 + c_w + gap - bl[0], base_y - l_h - bl[1]), "l", font=fl, fill=L_COLOR)

out = img.resize((S, S), Image.LANCZOS)
ico = Path(__file__).with_name("icon.ico")
png = Path(__file__).with_name("icon.png")
out.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
out.save(png)
print("按描述生成完成：深色底 + 镂空方框 + 淡蓝C + 深蓝l")
