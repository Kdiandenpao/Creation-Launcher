"""CL 浏览器 —— 内置 WebView2 浏览器窗口"""
import apppaths
import ctypes
import sys
import time
from pathlib import Path

import webview

TITLE = "CL 浏览器"
BASE = apppaths.app_dir()

START_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>CL 浏览器</title>
<style>
  body{margin:0;background:#12141A;color:#E5E7EB;font-family:"Microsoft YaHei",system-ui,sans-serif;
       display:flex;flex-direction:column;align-items:center;justify-content:center;height:100vh}
  h1{font-size:44px;margin:0 0 6px;color:#4C8DFF;letter-spacing:2px}
  p{color:#6B7280;margin:0 0 30px;font-size:13px}
  .grid{display:grid;grid-template-columns:repeat(3,150px);gap:14px}
  a{display:flex;align-items:center;justify-content:center;height:64px;border-radius:12px;
    background:#181B23;color:#D1D5DB;text-decoration:none;font-size:14px;border:1px solid #232838;
    transition:.15s}
  a:hover{background:#232838;border-color:#4C8DFF;color:#fff}
</style></head><body>
  <h1>CL</h1>
  <p>创造启动器 · 内置浏览器</p>
  <div class="grid">
    <a href="https://www.microsoft.com/link">微软登录</a>
    <a href="https://www.minecraft.net/zh-hans">Minecraft 官网</a>
    <a href="https://modrinth.com">Modrinth</a>
    <a href="https://www.curseforge.com/minecraft">CurseForge</a>
    <a href="https://meta.fabricmc.net">Fabric Meta</a>
    <a href="https://www.bing.com">必应搜索</a>
    <a href="https://www.baidu.com">百度搜索</a>
    <a href="https://www.mcmod.cn">MC 百科</a>
    <a href="https://afdian.com">爱发电</a>
  </div>
</body></html>"""


def set_window_icon(title: str, ico: Path) -> bool:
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


def after_load(window):
    ico = BASE / "icon.ico"
    for _ in range(40):
        if ico.exists() and set_window_icon(TITLE, ico):
            break
        time.sleep(0.1)


def open_browser(url: str = None):
    page = url or (BASE / "start.html").as_uri()
    win = webview.create_window(TITLE, page, width=1100, height=760)
    webview.start(after_load, win)


def main(url=None):
    sp = BASE / "start.html"
    sp.write_text(START_PAGE, encoding="utf-8")
    open_browser(url or (sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else None))


if __name__ == "__main__":
    main()
