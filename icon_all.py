"""把所有做过的图标版本拼成一张对照图"""
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path

BASE = Path(__file__).with_name("icon.png").parent
S = 220


def font(sz):
    for p in ("C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            continue
    return ImageFont.load_default()


def gradient_bg(W, with_gloss=False):
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c1, c2 = (88, 138, 255), (128, 92, 255)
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
    if with_gloss:
        gl = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse([-int(W * 0.3), -int(W * 0.75), W + int(W * 0.3), int(W * 0.45)],
                                   fill=(255, 255, 255, 46))
        gl.putalpha(Image.composite(gl.getchannel("A"), Image.new("L", (W, W), 0), mask))
        img = Image.alpha_composite(img, gl)
    return img


def with_text(img, txt, ratio=0.40):
    W = img.size[0]
    d = ImageDraw.Draw(img)
    f = font(int(W * ratio))
    bb = d.textbbox((0, 0), txt, font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((W - tw) / 2 - bb[0], (W - th) / 2 - bb[1]), txt, font=f, fill=(255, 255, 255, 255))
    return img


def iso_block():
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


def flat_block():
    SS = 4
    W = S * SS
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = int(W * 0.06)
    d.rectangle([m, m, W - m, m + int(W * 0.24)], fill=(106, 170, 64, 255))
    d.rectangle([m, m + int(W * 0.24), W - m, W - m], fill=(134, 96, 67, 255))
    import random
    random.seed(7)
    for x in range(m, W - m, int(W * 0.055)):
        hh = random.randint(int(W * 0.02), int(W * 0.09))
        d.rectangle([x, m + int(W * 0.24) - hh, x + int(W * 0.055), m + int(W * 0.24)],
                    fill=(106, 170, 64, 255))
    for _ in range(160):
        x = random.randint(m, W - m - int(W * 0.025))
        y = random.randint(m + int(W * 0.24), W - m - int(W * 0.025))
        sz = int(W * 0.025)
        d.rectangle([x, y, x + sz, y + sz],
                    fill=(150, 110, 80, 255) if random.random() > 0.5 else (118, 84, 58, 255))
    d.rectangle([m, m, W - m, W - m], outline=(60, 42, 28, 255), width=int(W * 0.015))
    return img.resize((S, S), Image.LANCZOS)


def frame_icon():
    SS = 4
    W = S * SS
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, W - 1, W - 1], radius=int(W * 0.18), fill=(30, 34, 45, 255))
    d.rounded_rectangle([int(W * 0.17), int(W * 0.17), W - int(W * 0.17), W - int(W * 0.17)],
                        radius=int(W * 0.05), outline=(76, 141, 255, 255), width=int(W * 0.038))
    f = font(int(W * 0.28))
    bb = d.textbbox((0, 0), "CL", font=f)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    d.text(((W - tw) / 2 - bb[0], (W - th) / 2 - bb[1]), "CL", font=f, fill=(255, 255, 255, 255))
    return img.resize((S, S), Image.LANCZOS)


def v1_blocks():
    SS = 4
    W = S * SS
    img = gradient_bg(W)
    d = ImageDraw.Draw(img)
    bs = int(W * 0.19)
    bx, by = int(W * 0.29), int(W * 0.55)
    d.rounded_rectangle([bx, by, bx + bs, by + bs], radius=6, fill=(255, 255, 255, 235))
    d.rounded_rectangle([bx + bs + 12, by, bx + bs * 2 + 12, by + bs], radius=6, fill=(255, 255, 255, 150))
    d.rounded_rectangle([bx + bs // 2 + 6, by - bs - 10, bx + bs // 2 + 6 + bs, by - 10],
                        radius=6, fill=(255, 255, 255, 190))
    f = font(int(W * 0.29))
    tw = d.textlength("CL", font=f)
    d.text(((W - tw) / 2, int(W * 0.10)), "CL", font=f, fill=(255, 255, 255, 255))
    return img.resize((S, S), Image.LANCZOS)


items = []

for fn, label in [("icon-blue.png", "旧蓝色版"), ("icon-wordmark.png", "咬合字标"), ("icon.png", "当前")]:
    p = BASE / fn
    if p.exists():
        items.append((label, Image.open(p).convert("RGBA").resize((S, S), Image.LANCZOS)))

items.append(("渐变+高光", with_text(gradient_bg(S * 4, True).resize((S, S), Image.LANCZOS), "CL", 0.40)))
items.append(("等距草方块", iso_block()))
items.append(("正面草方块", flat_block()))
items.append(("深色方框", frame_icon()))
items.append(("蓝底+方块", v1_blocks()))

cols = 4
rows = (len(items) + cols - 1) // cols
sheet = Image.new("RGBA", (cols * (S + 30) + 20, rows * (S + 60) + 20), (16, 18, 24, 255))
d = ImageDraw.Draw(sheet)
f = font(26)
for idx, (label, im) in enumerate(items):
    x = 15 + (idx % cols) * (S + 30)
    y = 15 + (idx // cols) * (S + 60)
    sheet.alpha_composite(im, (x, y))
    d.text((x + 6, y + S + 6), f"{idx + 1}. {label}", font=f, fill=(190, 200, 220, 255))

out = BASE / "icon-all.png"
sheet.save(out)
print("对照图已生成:", out, "共", len(items), "款")
