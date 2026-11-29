"""
CL 启动动画（全新重做）
- 图形用代码绘制：圆角方块 + 镂空 + 上下开口（C / l 造型），边缘天然平滑
- 动画：淡入 + 轻微放大 + 停留 + 淡出
"""
import tkinter as tk
from PIL import Image, ImageDraw, ImageFilter, ImageTk

BG = "#0D0F14"
BLUE = (47, 155, 255)
BLUE_DARK = (22, 105, 205)
TEXT = "#E5E7EB"
SUB = "#4C8DFF"


def build_logo(size=200, scale=4):
    """代码绘制：左亮右深渐变 + 圆角方块 + 居中方孔（无白边）"""
    S = size * scale
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # ---------- 1) 横向渐变：左 #2FA6FF → 右 #0057A8 ----------
    grad = Image.linear_gradient("L").rotate(90, expand=True).resize((S, S))
    left_c, right_c = (47, 166, 255), (0, 87, 168)
    grad_rgb = Image.merge("RGB", [
        grad.point(lambda v, a=left_c[0], b=right_c[0]: int(a + (b - a) * v / 255)),
        grad.point(lambda v, a=left_c[1], b=right_c[1]: int(a + (b - a) * v / 255)),
        grad.point(lambda v, a=left_c[2], b=right_c[2]: int(a + (b - a) * v / 255)),
    ]).convert("RGBA")

    # ---------- 2) 圆角外框 ----------
    r = int(S * 0.22)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=r, fill=255)
    body = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    body.paste(grad_rgb, (0, 0), mask)

    # ---------- 3) 顶部柔光（轻微，不破坏渐变）----------
    hi = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(hi).rounded_rectangle(
        [int(S*0.05), int(S*0.04), int(S*0.95), int(S*0.38)],
        radius=int(r*0.8), fill=(255, 255, 255, 30))
    hi = hi.filter(ImageFilter.GaussianBlur(S * 0.05))
    body.alpha_composite(Image.composite(hi, Image.new("RGBA", (S, S), (0,0,0,0)), mask))

    # ---------- 4) 中间方孔 ----------
    hw = int(S * 0.50)
    hx = (S - hw) // 2
    hy = (S - hw) // 2
    hole = Image.new("L", (S, S), 0)
    ImageDraw.Draw(hole).rounded_rectangle([hx, hy, hx + hw, hy + hw],
                                           radius=int(hw * 0.16), fill=255)
    from PIL import ImageChops
    body.putalpha(ImageChops.subtract(body.getchannel("A"), hole))

    return body.resize((size, size), Image.LANCZOS)


def build_backdrop(w, h, cx, cy, radius):
    """背景微光"""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
              fill=(47, 155, 255, 34))
    return img.filter(ImageFilter.GaussianBlur(radius * 0.5))


class Splash:
    def __init__(self, root, on_done=None, light=False):
        self.root = root
        self.on_done = on_done
        self.light = bool(light)
        self.bg = "#F5F6F8" if self.light else BG
        self.fg = "#1F2328" if self.light else TEXT
        self.sub_fg = "#2F6FE4" if self.light else SUB
        self.w, self.h = 380, 350
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.configure(bg=self.bg)
        sw = self.win.winfo_screenwidth()
        sh = self.win.winfo_screenheight()
        self.win.geometry(f"{self.w}x{self.h}+{(sw-self.w)//2}+{(sh-self.h)//2 - 40}")
        self.win.attributes("-alpha", 0.0)

        # 背景微光
        self.glow = build_backdrop(self.w, self.h, self.w // 2, 138, 120)
        self.glow_photo = ImageTk.PhotoImage(self.glow)
        tk.Label(self.win, image=self.glow_photo, bg=self.bg, borderwidth=0).place(x=0, y=0)

        # logo
        logo = build_logo(150)
        self.logo_photo = ImageTk.PhotoImage(logo)
        self.logo_lbl = tk.Label(self.win, image=self.logo_photo, bg=self.bg, borderwidth=0)
        self.logo_lbl.place(relx=0.5, y=62, anchor="n")

        tk.Label(self.win, text="CL 创造启动器", bg=self.bg, fg=self.fg,
                 font=("Microsoft YaHei", 18, "bold")).place(relx=0.5, y=238, anchor="n")
        tk.Label(self.win, text="Creation Launcher  ·  Beta2.0", bg=self.bg, fg=self.sub_fg,
                 font=("Microsoft YaHei", 10)).place(relx=0.5, y=272, anchor="n")
        tk.Frame(self.win, bg=self.sub_fg, height=2, width=64).place(relx=0.5, y=300, anchor="n")

        self.win.lift()
        self._fade(0.0, 1.0, 10, 18, lambda: self.win.after(1200, self._out))

    def _fade(self, start, end, steps, delay, after=None):
        step = (end - start) / steps

        def tick(i=0, v=start):
            if not self._alive():
                return
            try:
                self.win.attributes("-alpha", max(0.0, min(1.0, v)))
            except Exception:
                return
            if i < steps:
                self.win.after(delay, lambda: tick(i + 1, v + step))
            elif after:
                after()
        tick()

    def _out(self):
        self._fade(1.0, 0.0, 10, 16, self._close)

    def _alive(self):
        try:
            return bool(self.win.winfo_exists())
        except Exception:
            return False

    def _close(self):
        try:
            self.win.destroy()
        except Exception:
            pass
        if self.on_done:
            self.on_done()
