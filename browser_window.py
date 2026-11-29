"""
CL 浏览器（最终版）
- 不在页面内注入任何 JS（重 JS 站点会卡死/丢按钮）
- 导航用独立的置顶悬浮小工具栏，跟随浏览器窗口
- 工具栏按钮只在点击时才发命令，不影响页面加载
"""
import apppaths
import ctypes
import struct
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

import webview

TITLE = "CL 浏览器"
BASE = apppaths.app_dir()
HOME_FILE = BASE / "start.html"

# 让进程 DPI 感知，避免坐标被系统缩放（133% 那种）
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

DEFAULT_HOME = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>CL 浏览器</title>
<style>
  body{margin:0;background:#12141A;color:#E5E7EB;font-family:"Microsoft YaHei",system-ui,sans-serif;
       display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh}
  h1{font-size:44px;margin:0 0 6px;color:#4C8DFF;letter-spacing:2px}
  p{color:#6B7280;margin:0 0 24px;font-size:13px}
  h2{font-size:13px;color:#6B7280;margin:14px 0 10px;letter-spacing:1px;font-weight:400}
  .grid{display:grid;grid-template-columns:repeat(3,150px);gap:14px}
  a{display:flex;align-items:center;justify-content:center;height:62px;border-radius:12px;
    background:#181B23;color:#D1D5DB;text-decoration:none;font-size:14px;border:1px solid #232838}
  a:hover{background:#232838;border-color:#4C8DFF;color:#fff}
  a.skin{border-color:#2B3A55}
  a.skin:hover{border-color:#3FB950}
  .hint{position:fixed;bottom:8px;left:0;right:0;text-align:center;color:#4B5563;font-size:11px}
</style></head><body>
  <h1>CL</h1>
  <p>创造启动器 · 内置浏览器</p>
  <h2>皮肤 / 账号站</h2>
  <div class="grid">
    <a class="skin" href="https://littleskin.cn/">LittleSkin</a>
    <a class="skin" href="https://namemc.com/">NameMC</a>
    <a class="skin" href="https://mcskin.cn/">红石皮肤站</a>
  </div>
  <h2>常用</h2>
  <div class="grid">
    <a href="https://www.microsoft.com/link">微软登录</a>
    <a href="https://www.minecraft.net/zh-hans">Minecraft 官网</a>
    <a href="https://modrinth.com">Modrinth</a>
    <a href="https://www.curseforge.com/minecraft">CurseForge</a>
    <a href="https://meta.fabricmc.net">Fabric Meta</a>
    <a href="https://www.bing.com">必应搜索</a>
    <a href="https://www.baidu.com">百度搜索</a>
    <a href="https://www.mcmod.cn">MC 百科</a>
    <a href="https://ifdian.net/a/Rs-Saler">支持作者·爱发电</a>
  </div>
  <div class="hint">后退/前进：右上角悬浮按钮，或 Alt+← / Alt+→</div>
</body></html>"""


def set_window_icon(title: str, ico: Path) -> bool:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, title)
        if not hwnd:
            return False
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CL.Browser")
        except Exception:
            pass
        LR, IMG, WM, S, B = 0x10, 1, 0x80, 0, 1
        hs = user32.LoadImageW(None, str(ico), IMG, 16, 16, LR)
        hb = user32.LoadImageW(None, str(ico), IMG, 32, 32, LR)
        if hs:
            user32.SendMessageW(hwnd, WM, S, hs)
        if hb:
            user32.SendMessageW(hwnd, WM, B, hb)
        return bool(hs or hb)
    except Exception:
        return False


def _safe(fn, *a):
    try:
        return fn(*a)
    except Exception:
        return None


def _ensure_home():
    if not HOME_FILE.exists():
        HOME_FILE.write_text(DEFAULT_HOME, encoding="utf-8")


def after_load(window):
    ico = BASE / "icon.ico"
    for _ in range(40):
        if ico.exists() and set_window_icon(TITLE, ico):
            return
        time.sleep(0.1)


def _browser_rect():
    """返回浏览器窗口的屏幕矩形；最小化/隐藏返回 None"""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, TITLE)
        if not hwnd:
            return None
        if user32.IsIconic(hwnd) or not user32.IsWindowVisible(hwnd):
            return None
        buf = ctypes.create_string_buffer(16)
        user32.GetWindowRect(hwnd, buf)
        l, t, r, b = struct.unpack("iiii", buf.raw)
        if r - l < 200 or b - t < 150:
            return None
        return l, t, r, b
    except Exception:
        return None


def start_toolbar(win, home_uri):
    """独立线程里运行置顶小工具栏"""

    def build():
        try:
            root = tk.Tk()
        except Exception:
            return
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.configure(bg="#0D0F14")

        def run_js(js):
            def go():
                try:
                    win.evaluate_js(js)
                except Exception:
                    pass
            threading.Thread(target=go, daemon=True).start()

        def go_home():
            try:
                win.load_url(home_uri)
            except Exception:
                pass

        spec = [
            ("←", "后退（Alt+←）", lambda: run_js("history.back()")),
            ("→", "前进（Alt+→）", lambda: run_js("history.forward()")),
            ("⌂", "回到起始页", go_home),
        ]
        for text, tip, fn in spec:
            b = tk.Button(root, text=text, width=2, height=1, bd=0,
                          bg="#2B3A55", fg="#FFFFFF",
                          activebackground="#4C8DFF", activeforeground="#FFFFFF",
                          font=("Segoe UI", 12, "bold"), relief="flat",
                          cursor="hand2", command=fn)
            b.pack(side="left", padx=3, pady=3)

        state = {"shown": False}

        def follow():
            r = _browser_rect()
            if r:
                l, t, rr, b = r
                w, h = 150, 38
                x = rr - w - 16
                y = t + 34
                # 兜底：别跑到屏幕外
                sw = root.winfo_screenwidth()
                if x < 0:
                    x = 8
                if x + w > sw:
                    x = sw - w - 8
                try:
                    root.geometry(f"{w}x{h}+{x}+{y}")
                    if not state["shown"]:
                        root.deiconify()
                        state["shown"] = True
                    root.lift()
                except Exception:
                    pass
            else:
                if state["shown"]:
                    try:
                        root.withdraw()
                    except Exception:
                        pass
                    state["shown"] = False
            root.after(250, follow)

        follow()
        try:
            root.mainloop()
        except Exception:
            pass

    threading.Thread(target=build, daemon=True).start()


def open_browser(url: str = None):
    _ensure_home()
    home_uri = HOME_FILE.as_uri()
    page = url or home_uri

    win = webview.create_window(TITLE, page, width=1100, height=760)

    threading.Thread(target=lambda: _safe(after_load, win), daemon=True).start()
    start_toolbar(win, home_uri)

    webview.start()


def main(url=None):
    _ensure_home()
    arg = None
    if len(sys.argv) > 1 and not sys.argv[1].startswith("--"):
        arg = sys.argv[1]
    open_browser(url or arg)


if __name__ == "__main__":
    main()
