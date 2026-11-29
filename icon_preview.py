"""生成 4 个图标候选，拼成一张预览图"""
from PIL import Image, ImageDraw, ImageFont
from pathlib import Path

S = 256
OUT = Path(__file__).with_name("icon-preview.png")


def fnt(sz):
    try:
        return ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", sz)
    except Exception:
        return ImageFont.load_default()


def a_blue_rounded():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(S):
        t = y / S
        d.line([(0, y), (S, y)], fill=(int(76 + (58 - 76) * t),
                                      int(141 + (120 - 141) * t),
                                      int(255 + (230 - 255) * t), 255))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=48, fill=255)
    img.putalpha(mask)
    d = ImageDraw.Draw(img)
    bs = 52
    bx, by = 78, 140
    d.rounded_rectangle([bx, by, bx + bs, by + bs], radius=6, fill=(255, 255, 255, 235))
    d.rounded_rectangle([bx + bs + 10, by, bx + bs * 2 + 10, by + bs], radius=6,
                        fill=(255, 255, 255, 150))
    d.rounded_rectangle([bx + bs // 2 + 5, by - bs - 8, bx + bs // 2 + 5 + bs, by - 8],
                        radius=6, fill=(255, 255, 255, 190))
    f = fnt(74)
    d.text((S // 2 - 34, 28), "CL", font=f, fill=(255, 255, 255, 255))
    return img


def b_iso_block():
    SS = 4
    W = S * SS
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, top_y = W // 2, int(W * 0.16)
    half, h = int(W * 0.30), int(W * 0.26)
    pt, pl, pr = (cx, top_y), (cx - half, top_y + h // 2), (cx + half, top_y + h // 2)
    pb = (cx, top_y + h)
    plb, prb, pbb = (cx - half, top_y + h // 2 + h), (cx + half, top_y + h // 2 + h), (cx, top_y + h + h)
    d.polygon([pt, pr, pb, pl], fill=(116, 189, 74, 255))
    d.polygon([pt, (cx + half // 2, top_y + h // 4), (cx, top_y + h // 2), (cx - half // 2, top_y + h // 4)],
              fill=(138, 205, 96, 255))
    d.polygon([pl, pb, pbb, plb], fill=(134, 96, 67, 255))
    d.polygon([pr, pb, pbb, prb], fill=(160, 118, 84, 255))
    band = int(h * 0.28)
    d.polygon([pl, pb, (cx, top_y + h + band), (cx - half, top_y + h // 2 + band)], fill=(94, 162, 58, 255))
    d.polygon([pr, pb, (cx, top_y + h + band), (cx + half, top_y + h // 2 + band)], fill=(108, 178, 66, 255))
    return img.resize((S, S), Image.LANCZOS)


def c_flat_block():
    """正面草方块（正方形，像素风）"""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = 16
    # 草皮
    d.rectangle([m, m, S - m, m + 62], fill=(106, 170, 64, 255))
    d.rectangle([m, m + 62, S - m, S - m], fill=(134, 96, 67, 255))
    # 草叶锯齿
    import random
    random.seed(7)
    for x in range(m, S - m, 14):
        hh = random.randint(6, 22)
        d.rectangle([x, m + 62 - hh, x + 14, m + 62], fill=(106, 170, 64, 255))
    # 像素噪点
    for _ in range(160):
        x = random.randint(m, S - m - 6)
        y = random.randint(m + 60, S - m - 6)
        d.rectangle([x, y, x + 6, y + 6], fill=(150, 110, 80, 255) if random.random() > 0.5 else (118, 84, 58, 255))
    # 描边
    d.rectangle([m, m, S - m, S - m], outline=(60, 42, 28, 255), width=4)
    return img


def d_frame():
    """深蓝底 + 白色方框 + CL"""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, S - 1, S - 1], radius=40, fill=(30, 34, 45, 255))
    d.rounded_rectangle([44, 44, S - 44, S - 44], radius=12, outline=(76, 141, 255, 255), width=10)
    f = fnt(76)
    tw = d.textlength("CL", font=f)
    d.text(((S - tw) / 2, S / 2 - 46), "CL", font=f, fill=(255, 255, 255, 255))
    return img


tiles = [("A", a_blue_rounded()), ("B", b_iso_block()), ("C", c_flat_block()), ("D", d_frame())]

sheet = Image.new("RGBA", (S * 2 + 60, S * 2 + 100), (18, 20, 26, 255))
d = ImageDraw.Draw(sheet)
f = fnt(30)
for idx, (label, im) in enumerate(tiles):
    x = 20 + (idx % 2) * (S + 20)
    y = 20 + (idx // 2) * (S + 40)
    sheet.alpha_composite(im, (x, y))
    d.text((x + S // 2 - 8, y + S + 4), label, font=f, fill=(180, 190, 210, 255))

sheet.save(OUT)
print("预览已生成:", OUT)
