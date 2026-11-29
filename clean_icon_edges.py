"""清理图标边缘的白色残留"""
from PIL import Image, ImageFilter
from pathlib import Path

BASE = Path(r"D:\CL-Launcher")
src = BASE / "icon.png"
img = Image.open(src).convert("RGBA")
px = img.load()
W, H = img.size

removed = 0
for y in range(H):
    for x in range(W):
        r, g, b, a = px[x, y]
        if a == 0:
            continue
        # 蓝色程度：蓝通道比红绿平均值高多少
        blueness = b - (r + g) / 2
        mx, mn = max(r, g, b), min(r, g, b)
        sat = mx - mn

        # 近白 / 近灰 → 透明（白边主要来源）
        if mn > 185 and sat < 40:
            px[x, y] = (r, g, b, 0)
            removed += 1
            continue

        # 按蓝色强度做边缘羽化
        if blueness <= 8:
            px[x, y] = (r, g, b, 0)
            removed += 1
        elif blueness < 45:
            t = (blueness - 8) / 37
            px[x, y] = (r, g, b, int(a * t))

# 轻微收缩 alpha，去掉残留细边
alpha = img.getchannel("A").filter(ImageFilter.MinFilter(3))
img.putalpha(alpha)

# 重新裁成方形
bbox = img.getbbox()
if bbox:
    img = img.crop(bbox)
    w, h = img.size
    side = max(w, h)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.alpha_composite(img, ((side - w) // 2, (side - h) // 2))
    img = canvas

out = img.resize((512, 512), Image.LANCZOS)
# 备份旧版
if src.exists():
    (BASE / "icon-before-clean.png").write_bytes(src.read_bytes())
out.save(src)
out.save(BASE / "icon.ico",
         sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print(f"清理完成：去掉 {removed} 个白/灰像素")
