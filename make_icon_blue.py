"""生成 CL 创造启动器图标（第一版：蓝色圆角 + 三个方块 + CL）"""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

SIZE = 512
img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# 圆角方块背景（渐变蓝）
r = 96
for y in range(SIZE):
    t = y / SIZE
    c = (
        int(76 + (58 - 76) * t),
        int(141 + (120 - 141) * t),
        int(255 + (230 - 255) * t),
        255,
    )
    d.line([(0, y), (SIZE, y)], fill=c)

# 挖出圆角（透明遮罩）
mask = Image.new("L", (SIZE, SIZE), 0)
md = ImageDraw.Draw(mask)
md.rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=r, fill=255)
img.putalpha(mask)

# 内部图形：三个方块堆叠（代表"创造"）
d = ImageDraw.Draw(img)
bx, by, bs = 150, 250, 96
d.rounded_rectangle([bx, by, bx + bs, by + bs], radius=10, fill=(255, 255, 255, 235))
d.rounded_rectangle([bx + bs + 16, by, bx + bs * 2 + 16, by + bs], radius=10,
                    fill=(255, 255, 255, 150))
d.rounded_rectangle([bx + bs // 2 + 8, by - bs - 16, bx + bs // 2 + 8 + bs, by - 16],
                    radius=10, fill=(255, 255, 255, 190))

# 文字 CL
try:
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 150)
except Exception:
    font = ImageFont.load_default()
text = "CL"
bbox = d.textbbox((0, 0), text, font=font)
tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
d.text(((SIZE - tw) / 2 - bbox[0], 40 - bbox[1]), text, font=font, fill=(255, 255, 255, 255))

out_ico = Path(__file__).with_name("icon.ico")
out_png = Path(__file__).with_name("icon.png")
img.save(out_ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.save(out_png)
print("已恢复第一版图标:", out_ico.name, "/", out_png.name)
