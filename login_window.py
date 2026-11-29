"""微软登录窗口 —— 内置 WebView2 浏览器，自动捕获跳转地址"""
import json
import apppaths
import threading
import time
from pathlib import Path

import webview

import auth_ms

import ctypes

TITLE = "CL 浏览器 · 微软登录"


def set_window_icon(title: str, ico: Path) -> bool:
    """给指定标题的窗口设置图标"""
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return False
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CL.CreationLauncher")
    except Exception:
        pass
    LR_LOADFROMFILE, IMAGE_ICON = 0x10, 1
    WM_SETICON, ICON_SMALL, ICON_BIG = 0x80, 0, 1
    hs = user32.LoadImageW(None, str(ico), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
    hb = user32.LoadImageW(None, str(ico), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
    if hs:
        user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hs)
    if hb:
        user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, hb)
    return bool(hs or hb)

ACC = Path(__file__).with_name("account_msa.json")
CAPTURED = {}


def build_url() -> str:
    return ("https://login.live.com/oauth20_authorize.srf"
            "?client_id=00000000402b5328"
            "&response_type=token"
            "&scope=XboxLive.signin+offline_access"
            "&redirect_uri=https%3A%2F%2Flogin.live.com%2Foauth20_desktop.srf"
            "&prompt=select_account")


def watcher(window):
    """轮询窗口地址，发现跳转就抓下来"""
    ico = Path(__file__).with_name("icon.ico")
    for _ in range(50):
        if ico.exists() and set_window_icon(TITLE, ico):
            break
        time.sleep(0.1)

    deadline = time.time() + 600
    while time.time() < deadline:
        try:
            url = window.evaluate_js("location.href")
        except Exception:
            break
        if url and "oauth20_desktop.srf" in url and "access_token" in url:
            CAPTURED["url"] = url
            try:
                window.destroy()
            except Exception:
                pass
            return
        time.sleep(0.4)


def run_login() -> dict:
    """弹出登录窗口，返回账号信息；失败抛异常"""
    win = webview.create_window(TITLE, build_url(),
                                width=560, height=760)
    webview.start(watcher, win)

    url = CAPTURED.get("url")
    if not url:
        raise RuntimeError("窗口被关闭，没有完成登录")

    data = auth_ms.parse_callback(url)
    return auth_ms.finish(data["access_token"], data.get("refresh_token", ""),
                          log=lambda m: print(m, flush=True))


def main():
    info = run_login()
    ACC.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SUCCESS")
    print("NAME=" + info["name"])
    print("UUID=" + info["uuid"])
    return info


if __name__ == "__main__":
    main()
