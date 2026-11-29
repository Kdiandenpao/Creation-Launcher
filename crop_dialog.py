"""
图片裁剪对话框：让玩家自己框选保留区域
返回裁剪好的 64×64 PNG 临时文件路径
"""
import tempfile
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageTk

ACCENT = "#4C8DFF"
CANVAS_W, CANVAS_H = 460, 460


class CropDialog(ctk.CTkToplevel):
    """拖拽方框选择裁剪区域"""

    def __init__(self, master, image_path: Path):
        super().__init__(master)
        self.title("裁剪服务器图标")
        self.geometry("520x620")
        self.configure(fg_color="#12141A")
        self.transient(master)
        self.grab_set()

        self.src = Image.open(image_path).convert("RGBA")
        self.result_path = None

        # 缩放显示
        self.scale = min(CANVAS_W / self.src.width, CANVAS_H / self.src.height, 1.0)
        disp_w = int(self.src.width * self.scale)
        disp_h = int(self.src.height * self.scale)
        self.disp = self.src.resize((disp_w, disp_h), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(self.disp)

        ctk.CTkLabel(self, text="拖动方框，选择要保留的部分",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color="#E5E7EB").pack(pady=(14, 2))
        ctk.CTkLabel(self, text=f"原图 {self.src.width}×{self.src.height}　"
                                f"最终会缩成 64×64 的服务器图标",
                     font=("Microsoft YaHei", 10),
                     text_color="#6B7280").pack(pady=(0, 8))

        self.canvas = tk.Canvas(self, width=disp_w, height=disp_h,
                                bg="#0D0F14", highlightthickness=0)
        self.canvas.pack()
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)

        # 初始方框：居中，边长 = 短边的 80%
        side = int(min(disp_w, disp_h) * 0.8)
        x0 = (disp_w - side) // 2
        y0 = (disp_h - side) // 2
        self.rect = self.canvas.create_rectangle(x0, y0, x0 + side, y0 + side,
                                                 outline=ACCENT, width=3)
        self.shade = []
        self.side = side
        self._redraw_shade()

        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)

        # 预览
        pv = ctk.CTkFrame(self, fg_color="transparent")
        pv.pack(pady=10)
        ctk.CTkLabel(pv, text="预览：", font=("Microsoft YaHei", 11),
                     text_color="#9CA3AF").pack(side="left")
        self.preview_lbl = ctk.CTkLabel(pv, text="")
        self.preview_lbl.pack(side="left", padx=8)
        self._update_preview()

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(pady=8)
        ctk.CTkButton(btns, text="确定", width=110, height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color="#3B7AE0",
                      font=("Microsoft YaHei", 12, "bold"),
                      command=self._confirm).pack(side="left", padx=8)
        ctk.CTkButton(btns, text="取消", width=110, height=34, corner_radius=8,
                      fg_color="#232838", hover_color="#2E3448",
                      font=("Microsoft YaHei", 12),
                      command=self.destroy).pack(side="left", padx=8)

        self._drag = None

    # ---------- 遮罩 ----------
    def _redraw_shade(self):
        for i in self.shade:
            self.canvas.delete(i)
        self.shade = []
        x0, y0, x1, y1 = self.canvas.coords(self.rect)
        w = self.canvas.winfo_reqwidth()
        h = self.canvas.winfo_reqheight()
        parts = [(0, 0, w, y0), (0, y1, w, h), (0, y0, x0, y1), (x1, y0, w, y1)]
        for p in parts:
            self.shade.append(self.canvas.create_rectangle(
                *p, fill="#000000", stipple="gray50", outline=""))

    # ---------- 拖动 ----------
    def _on_press(self, e):
        x0, y0, x1, y1 = self.canvas.coords(self.rect)
        self._drag = (e.x - x0, e.y - y0)

    def _on_drag(self, e):
        if not self._drag:
            return
        dx, dy = self._drag
        w = self.canvas.winfo_reqwidth()
        h = self.canvas.winfo_reqheight()
        nx = e.x - dx
        ny = e.y - dy
        nx = max(0, min(nx, w - self.side))
        ny = max(0, min(ny, h - self.side))
        self.canvas.coords(self.rect, nx, ny, nx + self.side, ny + self.side)
        self._redraw_shade()
        self._update_preview()

    # ---------- 预览 ----------
    def _current_box(self):
        x0, y0, x1, y1 = self.canvas.coords(self.rect)
        return (int(x0 / self.scale), int(y0 / self.scale),
                int(x1 / self.scale), int(y1 / self.scale))

    def _update_preview(self):
        try:
            box = self._current_box()
            crop = self.src.crop(box).resize((64, 64), Image.LANCZOS)
            self._tk_prev = ImageTk.PhotoImage(crop)
            self.preview_lbl.configure(image=self._tk_prev, text="")
        except Exception:
            pass

    # ---------- 确认 ----------
    def _confirm(self):
        box = self._current_box()
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            messagebox.showwarning("太小了", "选中的区域太小，请重新拖动")
            return
        out = Path(tempfile.gettempdir()) / "CL-server-icon-64.png"
        self.src.crop(box).resize((64, 64), Image.LANCZOS).save(out, "PNG")
        self.result_path = out
        self.destroy()


def crop_image(parent, image_path: Path):
    """弹窗裁剪，返回 64×64 PNG 路径；取消返回 None"""
    dlg = CropDialog(parent, Path(image_path))
    parent.wait_window(dlg)
    return dlg.result_path
