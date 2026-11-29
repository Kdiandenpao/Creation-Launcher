"""处理豆包生成的图标：去水印 + 放大 + 生成 ICO"""
from PIL import Image, ImageDraw, ImageFilter
from pathlib import Path

SRC = Path(r"C:\Users\52027\.dsh\attachments\v1\objects\bb\bbce5c6c0a3d4676b6b32fdd9d424eaab4e120cfcfb057ef30fafef00028a205")
OUT_DIR = Path(r"D:\CL-Launcher")

img = Image.open(SRC).convert("RGB")
W, H = img.size
print("原图尺寸:", img.size)

# ---- 1. 采样水印附近的底色 ----
# 水印在右下角，取它上方一点的位置作为底色
sample = img.getpixel((int(W * 0.78), int(H * 0.88)))
print("采样底色:", sample)

# ---- 2. 覆盖水印区域 ----
d = ImageDraw.Draw(img)
# 水印区域：右下角，稍微放大一点确保盖干净
x0, y0 = int(W * 0.74), int(H * 0.90)
x1, y1 = W, H
d.rectangle([x0, y0, x1, y1], fill=sample)

# 轻微模糊边缘，避免硬边
patch = img.crop((x0 - 4, y0 - 4, x1, y1)).filter(ImageFilter.GaussianBlur(2))
img.paste(patch, (x0 - 4, y0 - 4))

# ---- 3. 放大到 512 ----
img = img.resize((512, 512), Image.LANCZOS)

# ---- 4. 转成圆角（保留图本身的圆角，这里只做轻微裁剪避免白边）----
img = img.convert("RGBA")

png = OUT_DIR / "icon.png"
ico = OUT_DIR / "icon.ico"
img.save(png)
img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("已生成:", png.name, "/", ico.name)
