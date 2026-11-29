"""CL 图标：按截图重画（透明底 + 蓝色粗框镂空 + 右上缺口），矢量级清晰"""
from PIL import Image, ImageDraw
from pathlib import Path

S = 512
SS = 4
W = S * SS

# 背景透明
img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# ---- 外框尺寸（按截图比例） ----
MARGIN = int(W * 0.055)          # 外边距
outer = [MARGIN, MARGIN, W - MARGIN, W - MARGIN]
R_OUT = int(W * 0.26)            # 外圆角

# 先画渐变填充的圆角方块
grad = Image.new("RGBA", (W, W), (0, 0, 0, 0))
gd = ImageDraw.Draw(grad)
c1 = (40, 178, 245)    # 亮青蓝（左上）
c2 = (10, 84, 160)     # 深蓝（右下）
for i in range(W * 2):
    t = i / (W * 2)
    col = (int(c1[0] + (c2[0] - c1[0]) * t),
           int(c1[1] + (c2[1] - c1[1]) * t),
           int(c1[2] + (c2[2] - c1[2]) * t), 255)
    gd.line([(i, 0), (0, i)], fill=col)
    gd.line([(W, i), (i, W)], fill=col)

mask = Image.new("L", (W, W), 0)
md = ImageDraw.Draw(mask)
md.rounded_rectangle(outer, radius=R_OUT, fill=255)

# 中间镂空
HOLE = int(W * 0.235)            # 框的厚度
hole = [outer[0] + HOLE, outer[1] + HOLE, outer[2] - HOLE, outer[3] - HOLE]
R_HOLE = int(W * 0.12)
md.rounded_rectangle(hole, radius=R_HOLE, fill=0)

# 右上缺口：在右上角切掉一块
notch = [int(W * 0.70), int(W * 0.06), W, int(W * 0.30)]
md.rounded_rectangle(notch, radius=int(W * 0.09), fill=0)

img.paste(grad, (0, 0), mask)
img.putalpha(mask)

out = img.resize((S, S), Image.LANCZOS)
BASE = Path(__file__).with_name("")
out.save(Path(__file__).with_name("icon.png"))
out.save(Path(__file__).with_name("icon.ico"),
         sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
print("清晰版已生成（透明底 + 蓝框镂空 + 右上缺口）")
