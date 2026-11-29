"""
CL 创造启动器 — 图形界面
特点：多 .minecraft 实例 · 模组管理 · 运行日志 · 崩溃归档
"""
import hashlib
import json
import queue
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

import customtkinter as ctk
try:
    import tkinterdnd2
    from tkinterdnd2 import TkinterDnD, DND_FILES, DND_TEXT, DND_ALL
    _HAS_DND = True
except Exception:
    TkinterDnD = None
    DND_FILES = None
    DND_TEXT = None
    _HAS_DND = False

import launcher as core
import modinfo
import auth_ms
import downloader
import loaders
import modsrc
import modpack
import recommend
import boardsrc
import autoreply
import feedback
import machineid
import java_dl
import tunnel
import rooms
import nat
import netutil
import ipinfo
import sysinfo
import apppaths
import verify
import board_account
import translate
import fastdl
import server as srv

# 让 Windows 任务栏用自己的图标，而不是 python.exe 的
try:
    import ctypes
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CL.CreationLauncher")
except Exception:
    pass

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

CFG_PATH = apppaths.app_dir() / "config.json"
APP_VERSION = "Beta2.0.4"


def _write_crash(exc_type, exc, tb, where="运行"):
    """把崩溃写进 logs/ui-crash-*.log"""
    import traceback
    from datetime import datetime
    try:
        import apppaths
        d = apppaths.app_dir() / "logs"
    except Exception:
        d = Path(__file__).parent / "logs"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"ui-crash-{datetime.now().strftime('%Y%m%d-%H%M%S')}.log"
    try:
        txt = "".join(traceback.format_exception(exc_type, exc, tb))
        f.write_text(
            f"时间：{datetime.now()}\n地点：{where}\n版本：{APP_VERSION}\n\n{txt}",
            encoding="utf-8")
    except Exception:
        pass
    return f


def _install_error_hook(app=None):
    """安装全局异常钩子：写日志 + 弹提示，不静默退出"""
    import sys as _sys
    import traceback

    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            _sys.__excepthook__(exc_type, exc, tb)
            return
        # 忽略 Tk 关闭窗口时的无关异常
        msg = str(exc)
        if "application has been destroyed" in msg or "main thread is not in main loop" in msg:
            return
        f = _write_crash(exc_type, exc, tb)
        try:
            from tkinter import messagebox
            messagebox.showerror(
                "出错了",
                f"{exc_type.__name__}: {exc}\n\n"
                f"详细信息已保存到：\n{f}\n\n"
                "可以把上面这个文件发给作者。")
        except Exception:
            pass
        print(f"[CL] 崩溃已记录: {f}", file=_sys.stderr)

    _sys.excepthook = hook
    # Tk 回调异常走类级别方法，一起接管
    try:
        import tkinter as _tk
        _tk.Tk.report_callback_exception = lambda self, et, ev, tb: hook(et, ev, tb)
    except Exception:
        pass
    if app is not None:
        try:
            app.report_callback_exception = (
                lambda et, ev, tb: hook(et, ev, tb))
        except Exception:
            pass


def _child_python():
    """返回用于启动 Python 子进程的解释器"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return pyw if pyw.exists() else Path(sys.executable)


def _child_cmd(arg):
    """构造子进程命令行：打包后用自己的 exe + 参数，未打包用 python + 脚本"""
    if getattr(sys, "frozen", False):
        return [str(sys.executable), arg]
    script = {"--login": "login_window.py", "--browser": "browser_window.py"}[arg]
    return [str(_child_python()), str(Path(__file__).with_name(script))]
ACCENT = "#4C8DFF"
ACCENT_PRESETS = {"蓝": "#4C8DFF", "绿": "#3FB950", "紫": "#8A5CF6",
                  "橙": "#F0883E", "红": "#E5484D", "青": "#22D3EE"}

# ---- 启动时立刻应用配色（保证重启一定生效）----
try:
    import json as _j, os as _o
    _boot_theme = _j.load(open(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "config.json"),
                               encoding="utf-8"))
    if _boot_theme.get("light"):
        BG_MAIN = "#F2F4F7"; BG_CARD = "#FFFFFF"; BG_INPUT = "#E9EDF2"
        BG_BTN = "#DDE3EA"; BG_BTN_HOVER = "#CBD3DD"
        TEXT_MAIN = "#1F2328"; TEXT_STRONG = "#111418"
        TEXT_SUB = "#4B5563"; TEXT_DIM = "#6B7280"; TEXT_FAINT = "#9AA3AF"
    _acc = _boot_theme.get("accent")
    if _acc in ACCENT_PRESETS:
        ACCENT = ACCENT_PRESETS[_acc]; ACCENT_HOVER = ACCENT
except Exception:
    pass

# 背景调色板（默认深色）
BG_MAIN = "#0D0F14"     # 窗口底
BG_CARD = "#181B23"     # 卡片
BG_INPUT = "#12141A"    # 输入框/日志底
BG_BTN = "#232838"      # 普通按钮
BG_BTN_HOVER = "#2E3448"

# 文字色（浅色底时自动反转）
TEXT_MAIN = "#E5E7EB"    # 主要文字
TEXT_STRONG = "#D1D5DB"  # 标题
TEXT_SUB = "#9CA3AF"     # 次要
TEXT_DIM = "#6B7280"     # 提示
TEXT_FAINT = "#5B6472"   # 很淡

BG_PRESETS = {
    "深灰（默认）": (BG_INPUT, BG_CARD, BG_INPUT, BG_BTN, BG_BTN),
    "纯黑":         ("#0A0A0A", "#141414", "#000000", "#1E1E1E", BG_INPUT),
    "深蓝":         ("#0F1626", "#16203A", "#0A0F1A", "#1E2A44", "#2A3A5C"),
    "深紫":         ("#16101F", "#211830", "#100B16", "#2A1F3D", "#382A4E"),
    "深绿":         ("#0E1712", "#16241C", "#09120D", "#1F3129", "#2A4237"),
    "暖棕":         ("#1A1410", "#241C16", "#120D09", "#2E241C", "#3D2F24"),
    "藏青":         ("#0D1520", "#142030", "#081019", "#1B2A3D", "#25374E"),
    "浅灰":         ("#F2F4F7", "#FFFFFF", "#E8EAEE", "#DFE3E8", "#CFD4DB"),
    "纯白":         ("#FFFFFF", "#F7F8FA", "#FFFFFF", "#E9EBEF", "#D6DAE0"),
    "米白":         ("#FAF7F2", "#FFFFFF", "#F0EBE3", "#E6DFD5", "#D4CABC"),
    "淡蓝":         ("#EEF4FB", "#FFFFFF", "#E2ECF7", "#D6E4F5", "#C2D6EE"),
}


def _mix(hex_color: str, factor: float) -> str:
    """把颜色变亮(factor>0)或变暗(factor<0)"""
    try:
        h = hex_color.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        if factor >= 0:
            r = int(r + (255 - r) * factor)
            g = int(g + (255 - g) * factor)
            b = int(b + (255 - b) * factor)
        else:
            r = int(r * (1 + factor))
            g = int(g * (1 + factor))
            b = int(b * (1 + factor))
        return "#{:02X}{:02X}{:02X}".format(
            max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
    except Exception:
        return hex_color


ACCENT_HOVER = "#3B7AE0"      # 会在 _load_accent 里按主题重算
ACCENT_SOFT = "#1E2740"


def _apply_light_defaults():
    """浅色底：把 CTk 全局默认文字/输入框颜色翻转成深色"""
    try:
        import customtkinter as _ctk
        _ctk.set_appearance_mode("light")
        th = _ctk.ThemeManager.theme
        for name in ("CTkLabel", "CTkButton", "CTkEntry", "CTkTextbox",
                     "CTkOptionMenu", "CTkComboBox", "CTkCheckBox",
                     "CTkRadioButton", "CTkSegmentedButton", "CTkTabview",
                     "CTkSlider", "CTkProgressBar", "CTkScrollbar"):
            try:
                w = th[name]
                if "text_color" in w:
                    w["text_color"] = [TEXT_MAIN, TEXT_MAIN]
                if "text_color_disabled" in w:
                    w["text_color_disabled"] = ["#9AA1AB", "#5B6472"]
                if name in ("CTkEntry", "CTkTextbox"):
                    if "fg_color" in w:
                        w["fg_color"] = [BG_INPUT, BG_INPUT]
                    if "border_color" in w:
                        w["border_color"] = ["#C9CED6", BG_BTN]
                if "button_color" in w:
                    w["button_color"] = [BG_BTN, BG_BTN]
                if "button_hover_color" in w:
                    w["button_hover_color"] = [BG_BTN_HOVER, BG_BTN_HOVER]
                # 标签页 / 分段按钮：未选中文字必须深色
                if name in ("CTkSegmentedButton", "CTkTabview"):
                    for k in ("text_color", "unselected_color"):
                        if k == "text_color" and k in w:
                            w[k] = [TEXT_MAIN, TEXT_MAIN]
                    if "selected_color" in w:
                        w["selected_color"] = [ACCENT, ACCENT]
            except Exception:
                pass
    except Exception:
        pass


def _load_accent():
    """启动时从 config.json 读主题色"""
    global ACCENT
    try:
        import json as _j
        from pathlib import Path as _P
        cf = _P(__file__).parent / "config.json"
        if cf.exists():
            c = _j.loads(cf.read_text(encoding="utf-8"))
            v = (c.get("accent") or "").strip()
            if v.startswith("#") and len(v) in (4, 7):
                ACCENT = v
    except Exception:
        pass
    global ACCENT_HOVER, ACCENT_SOFT
    ACCENT_HOVER = _mix(ACCENT, 0.12)
    ACCENT_SOFT = _mix(ACCENT, -0.72)

    # 背景底色
    global BG_MAIN, BG_CARD, BG_INPUT, BG_BTN, BG_BTN_HOVER
    global TEXT_MAIN, TEXT_STRONG, TEXT_SUB, TEXT_DIM, TEXT_FAINT
    try:
        import json as _j2
        from pathlib import Path as _P2
        cf2 = _P2(__file__).parent / "config.json"
        if cf2.exists():
            c2 = _j2.loads(cf2.read_text(encoding="utf-8"))
            bg = c2.get("bg") or {}
            if bg.get("main"):
                BG_MAIN = bg["main"]
                BG_CARD = bg.get("card") or _mix(BG_MAIN, 0.10)
                BG_INPUT = bg.get("input") or _mix(BG_MAIN, -0.30)
                BG_BTN = bg.get("btn") or _mix(BG_MAIN, 0.22)
                BG_BTN_HOVER = bg.get("btn_hover") or _mix(BG_MAIN, 0.32)
    except Exception:
        pass

    # 按底色亮度决定文字颜色（浅色底 → 深色字）
    try:
        h = BG_MAIN.lstrip("#")
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        rr, gg, bb = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        lum = (0.299 * rr + 0.587 * gg + 0.114 * bb) / 255
        if lum > 0.6:
            TEXT_MAIN = "#1F2328"
            TEXT_STRONG = "#111418"
            TEXT_SUB = "#4B5563"
            TEXT_DIM = "#6B7280"
            TEXT_FAINT = "#8B93A0"
            _apply_light_defaults()
    except Exception:
        pass


_load_accent()
DANGER = "#E5484D"
OK = "#3FB950"


def load_cfg():
    if CFG_PATH.exists():
        try:
            return json.loads(CFG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"player": "Player", "memory": 2048, "version": "",
            "instances": [], "current": ""}


def save_cfg(cfg):
    CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def scan_versions(base: Path):
    vdir = Path(base) / "versions"
    if not vdir.exists():
        return []
    return [d.name for d in sorted(vdir.iterdir())
            if d.is_dir() and (d / f"{d.name}.json").exists()]


class Tooltip:
    """鼠标悬停提示（新手友好）"""

    def __init__(self, widget, text, delay=400):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tip = None
        self._job = None
        try:
            widget.bind("<Enter>", self._schedule, add="+")
            widget.bind("<Leave>", self._hide, add="+")
        except Exception:
            # 某些控件（如 CTkSegmentedButton）不支持 bind，忽略即可
            self.widget = None

    def _schedule(self, _=None):
        self._cancel()
        self._job = self.widget.after(self.delay, self._show)

    def _cancel(self):
        if self._job:
            try:
                self.widget.after_cancel(self._job)
            except Exception:
                pass
            self._job = None

    def _show(self):
        """安全包装：窗口被销毁时可能抛 TclError，直接忽略"""
        try:
            self._show_impl()
        except Exception:
            try:
                self.tip = None
            except Exception:
                pass

    def _show_impl(self):

        if self.tip or not self.text:
            return
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        try:
            self.tip.configure(background=BG_CARD)
        except Exception:
            pass
        lbl = tk.Label(self.tip, text=self.text, justify="left",
                       background=BG_BTN, foreground=TEXT_STRONG,
                       relief="flat", borderwidth=0, padx=16, pady=12,
                       font=("Microsoft YaHei", 11), wraplength=460)
        lbl.pack()

        # 先把窗口按内容真正映射出来，再只给位置（不给尺寸）
        # → 窗口管理器按内容算大小，不会裁字
        try:
            self.tip.update()
            self.tip.update_idletasks()
        except Exception:
            pass
        tw, th = lbl.winfo_reqwidth(), lbl.winfo_reqheight()

        try:
            wx = self.widget.winfo_rootx()
            wy = self.widget.winfo_rooty()
            wh = self.widget.winfo_height()
        except Exception:
            wx, wy, wh = 100, 100, 30
        sw = self.tip.winfo_screenwidth()
        sh = self.tip.winfo_screenheight()

        x = wx + 12
        y = wy + wh + 6
        if y + th > sh - 10:
            y = wy - th - 6
        if y < 10:
            y = 10
        if x + tw > sw - 10:
            x = sw - tw - 10
        if x < 10:
            x = 10

        # 先定位，再真正 map 一次，确保位置生效（否则会停在左上角）
        self.tip.geometry(f"+{int(x)}+{int(y)}")
        try:
            self.tip.update_idletasks()
            self.tip.update()
        except Exception:
            pass
        self.tip.geometry(f"+{int(x)}+{int(y)}")
        try:
            self.tip.attributes("-topmost", True)
            self.tip.lift()
        except Exception:
            pass
        # 再补一次（部分 DPI 下第一次定位会被忽略）
        try:
            _tip = self.tip
            def _reposition():
                try:
                    if _tip is not None and _tip.winfo_exists():
                        _tip.geometry(f"+{int(x)}+{int(y)}")
                except Exception:
                    pass
            _tip.after(20, _reposition)
        except Exception:
            pass

    def _hide(self, _=None):
        self._cancel()
        if self.tip:
            self.tip.destroy()
            self.tip = None


def tip(widget, text):
    Tooltip(widget, text)
    return widget

def _apply_palette(cfg):
    """按配置切换深/浅色底与文字色（重启后生效）"""
    global BG_MAIN, BG_CARD, BG_INPUT, BG_BTN, BG_BTN_HOVER, TEXT_MAIN, TEXT_STRONG, TEXT_SUB, TEXT_DIM, TEXT_FAINT
    if not (cfg or {}).get("light"):
        return
    BG_MAIN = "#F2F4F7"; BG_CARD = "#FFFFFF"; BG_INPUT = "#E9EDF2"
    BG_BTN = "#DDE3EA"; BG_BTN_HOVER = "#CBD3DD"
    TEXT_MAIN = "#1F2328"; TEXT_STRONG = "#111418"
    TEXT_SUB = "#4B5563"; TEXT_DIM = "#6B7280"; TEXT_FAINT = "#9AA3AF"


def _apply_accent(cfg):
    """按配置覆盖全局主题色（重启生效）"""
    global ACCENT, ACCENT_HOVER
    name = (cfg or {}).get("accent") or "蓝"
    col = ACCENT_PRESETS.get(name)
    if not col:
        return
    ACCENT = col
    ACCENT_HOVER = col


class App(ctk.CTk, TkinterDnD.DnDWrapper if _HAS_DND else object):
    def __init__(self):
        super().__init__()
        # 拖拽支持（失败不影响启动）
        if _HAS_DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except Exception:
                self.TkdndVersion = None
        self.cfg = load_cfg()
        _apply_palette(self.cfg)
        _apply_accent(self.cfg)
        self.selected = None
        self.proc = None
        self.q = queue.Queue()
        self.mod_q = queue.Queue()
        self.dl_queue = queue.Queue()
        self.srv_queue = queue.Queue()
        self.log_fp = None
        self.log_path = None

        # 实例初始化
        if not self.cfg.get("instances"):
            self.cfg["instances"] = core.scan_instances()
        if not self.cfg.get("current") and self.cfg["instances"]:
            self.cfg["current"] = self.cfg["instances"][0]["path"]
        if self.cfg.get("current"):
            core.MC_DIR = Path(self.cfg["current"])

        core.ensure_dirs()

        self.title("CL 创造启动器")
        _ico = Path(__file__).with_name("icon.ico")
        if _ico.exists():
            try:
                self.iconbitmap(default=str(_ico))
            except Exception:
                pass
        _png = Path(__file__).with_name("icon.png")
        if _png.exists():
            try:
                self._icon_img = tk.PhotoImage(file=str(_png))
                self.iconphoto(True, self._icon_img)
            except Exception:
                pass

        self.geometry("1060x700")
        self.minsize(940, 620)
        self.configure(fg_color=BG_MAIN)
        # 注册窗口为拖放目标（拖入账号文件即可登录）
        if _HAS_DND:
            try:
                self.drop_target_register(DND_ALL)
                self.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                pass
        # ---- 底部总下载进度（全局）----
        self.gbar = ctk.CTkFrame(self, height=30, fg_color=BG_CARD, corner_radius=0)
        self.gbar.pack(side="bottom", fill="x")
        self.gbar_lbl = ctk.CTkLabel(self.gbar, text="就绪", anchor="w",
                                     font=("Microsoft YaHei", 10),
                                     text_color=TEXT_DIM)
        self.gbar_lbl.pack(side="left", padx=10)
        self.gbar_prog = ctk.CTkProgressBar(self.gbar, height=6, corner_radius=3,
                                            progress_color=ACCENT)
        self.gbar_prog.pack(side="left", fill="x", expand=True, padx=8)
        self.gbar_prog.set(0)
        self.gbar_pct = ctk.CTkLabel(self.gbar, text="", width=54, anchor="e",
                                     font=("Microsoft YaHei", 10),
                                     text_color=TEXT_SUB)
        self.gbar_pct.pack(side="left", padx=(0, 10))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(1200, lambda: threading.Thread(target=self._bedrock_boot_check, daemon=True).start())
        self.after(600, self._init_taskbar)

        core.MODE = "msa" if self.cfg.get("mode") == "正版" else "offline"
        core.ISOLATION = self.cfg.get("isolation", "all")
        self._build()
        self._drain_download()
        self._drain_server()
        self.after(120, self._drain)

        # 启动动画
        if self.cfg.get("animations", True):
            try:
                self.withdraw()
                self.update_idletasks()
                self.after(60, lambda: self._play_splash())
                self.after(1750, self._show_main_after_splash)
            except Exception:
                self.deiconify()

        # 检查更新（不阻塞，离线就跳过）
        def _late_check():
            if netutil.online():
                self._check_update()
            else:
                self._log("📡 当前离线：已跳过检查更新")
        self.after(2000, _late_check)

    def _show_main_after_splash(self):
        try:
            self.deiconify()
            self.lift()
        except Exception:
            pass

    def _check_update(self):
        """检查更新：有 update_url 用它，否则走 ntfy 公共更新通道"""
        url = (self.cfg.get("update_url") or "").strip()
        if not url:
            def work():
                try:
                    data = boardsrc.latest_update()
                    if data:
                        self._ui(lambda: self._show_update_dialog(data))
                except Exception:
                    pass
            threading.Thread(target=work, daemon=True).start()
            return

        def work():
            try:
                import urllib.request
                req = urllib.request.Request(url, headers={"User-Agent": "CL-Launcher/1.0"})
                with urllib.request.urlopen(req, timeout=12) as r:
                    data = json.loads(r.read().decode())
                self._ui(lambda: self._show_update_dialog(data))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _restart_app(self):
        """保存后重启自己（用于主题色生效）"""
        try:
            import os as _os
            import subprocess as _sp
            if getattr(sys, "frozen", False):
                _sp.Popen([sys.executable], cwd=str(apppaths.app_dir()),
                          creationflags=0x00000008)  # DETACHED_PROCESS
            else:
                init = Path(__file__).name
                _sp.Popen([sys.executable, init],
                          cwd=str(Path(__file__).parent),
                          creationflags=0x00000008)
        except Exception as e:
            messagebox.showwarning("重启失败", f"请手动关闭再打开\n{e}")
            return

        # 延迟退出，确保新进程已拉起、设置已落盘
        def bye():
            try:
                self.destroy()
            except Exception:
                pass
            try:
                import os as _os2
                _os2._exit(0)
            except Exception:
                pass

        try:
            self.after(400, bye)
        except Exception:
            bye()

    def _is_author(self):
        """是否作者账号：正版 uuid 或账号名匹配"""
        try:
            admin_uuid = (self.cfg.get("admin_uuid") or "").lower()
            admin_names = [n.lower() for n in (self.cfg.get("admin_names") or [])]
            acc = core.load_account() or {}
            if admin_uuid and str(acc.get("uuid", "")).lower() == admin_uuid:
                return True
            if acc.get("name", "").lower() in admin_names:
                return True
            bacc = (self.cfg.get("board_account") or {}).get("name", "").lower()
            if bacc and bacc in admin_names:
                return True
        except Exception:
            pass
        return False

    def _hash_pwd(self, pwd: str) -> str:
        return hashlib.sha256(("CL-ADMIN-" + (pwd or "")).encode()).hexdigest()

    def _require_admin(self, action_name="此操作"):
        """管理员操作前校验：密码 + 机器指纹。
        通过后 180 秒内不再重复询问（同一次运行内）。
        返回 True/False。
        """
        if not self._is_author():
            messagebox.showwarning("没有权限", f"{action_name}需要管理员身份。")
            return False

        # 机器指纹校验
        try:
            import machineid
            cur_fp = machineid.fingerprint()[:24].upper()
        except Exception:
            cur_fp = ""
        want_fp = (self.cfg.get("admin_fp") or "").upper()
        if want_fp and cur_fp and want_fp != cur_fp:
            messagebox.showerror(
                "机器不匹配",
                f"{action_name}只能在本机执行。\n\n"
                f"当前机器：{cur_fp[:8]}…\n授权机器：{want_fp[:8]}…\n\n"
                "换电脑请在设置里重新绑定。")
            return False

        # 3 分钟内已验证过
        import time as _t
        if _t.time() - getattr(self, "_admin_ok_at", 0) < 180:
            return True

        pwd = self._ask_admin_password(action_name)
        if pwd is None:
            return False
        if self._hash_pwd(pwd) != self.cfg.get("admin_pwd_hash"):
            messagebox.showerror("密码错误", f"{action_name}已取消：管理员密码不正确。")
            self._log(f"管理员操作被拒（密码错误）：{action_name}")
            return False

        self._admin_ok_at = _t.time()
        self._log(f"管理员验证通过：{action_name}")
        return True

    def _ask_admin_password(self, action_name="管理员操作"):
        """弹出密码输入框，返回密码或 None"""
        win = ctk.CTkToplevel(self)
        win.title("管理员验证")
        win.geometry("380x210")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        # 状态显示到对应页面的标签
        try:
            if kind in ("资源包", "光影包", "数据包"):
                _box = self._pack_online.get(kind) or {}
                _lbl = _box.get("status")
            elif kind == "plugin":
                _lbl = self.pl_status
            else:
                _lbl = self.ms_status
            if _lbl is not None:
                self._pick_status_cb = lambda txt, col, L=_lbl: self._ui(
                    lambda: L.configure(text=txt, text_color=col))
            else:
                self._pick_status_cb = None
        except Exception:
            self._pick_status_cb = None
        win.grab_set()

        ctk.CTkLabel(win, text="需要管理员验证", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=20, pady=(18, 2))
        ctk.CTkLabel(win, text=f"操作：{action_name}", anchor="w",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(fill="x", padx=20, pady=(0, 8))

        entry = ctk.CTkEntry(win, height=32, show="*",
                             placeholder_text="管理员密码")
        entry.pack(fill="x", padx=20)
        entry.focus_set()

        tip = ctk.CTkLabel(win, text="", anchor="w",
                           font=("Microsoft YaHei", 9), text_color=DANGER)
        tip.pack(fill="x", padx=20, pady=(4, 0))

        result = {"pwd": None}

        def ok():
            result["pwd"] = entry.get().strip()
            win.destroy()

        def cancel():
            result["pwd"] = None
            win.destroy()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(12, 0))
        ctk.CTkButton(row, text="确认", width=100, height=32, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=ok).pack(side="left")
        ctk.CTkButton(row, text="取消", width=80, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=cancel).pack(side="left", padx=8)

        entry.bind("<Return>", lambda e: ok())
        win.bind("<Escape>", lambda e: cancel())
        win.wait_window()
        return result["pwd"]

    def _verify_admin_then_publish(self):
        """管理员密码 + 机器指纹校验，通过后打开发布窗口"""
        from tkinter import simpledialog

        if not self.cfg.get("admin_pwd_hash"):
            p1 = simpledialog.askstring("设置管理员密码",
                                        "第一次发布，先设置管理员密码（至少 6 位）",
                                        show="●", parent=self)
            if not p1:
                return
            if len(p1) < 6:
                messagebox.showwarning("太短", "管理员密码至少 6 位")
                return
            p2 = simpledialog.askstring("确认密码", "再输一次", show="●", parent=self)
            if p1 != p2:
                messagebox.showwarning("不一致", "两次输入不一样")
                return
            self.cfg["admin_pwd_hash"] = self._hash_pwd(p1)
            save_cfg(self.cfg)
            self._log("管理员密码已设置")
        else:
            pwd = simpledialog.askstring("管理员密码",
                                         "请输入管理员密码才能发布更新",
                                         show="●", parent=self)
            if pwd is None:
                return
            if self._hash_pwd(pwd) != self.cfg.get("admin_pwd_hash"):
                messagebox.showerror("密码错误", "管理员密码不对，无法发布更新")
                self._log("发布更新：管理员密码错误")
                return

        try:
            fp_now = machineid.fingerprint()
        except Exception as e:
            messagebox.showerror("机器检查失败", str(e))
            return

        fp_saved = self.cfg.get("admin_fp") or ""
        if not fp_saved:
            self.cfg["admin_fp"] = fp_now
            self.cfg["admin_fp_info"] = machineid.raw_parts()
            save_cfg(self.cfg)
            self._log(f"已绑定当前机器指纹：{machineid.short(fp_now)}")
        elif fp_saved != fp_now:
            if not messagebox.askyesno(
                    "检测到换了机器",
                    f"发布更新只允许在作者本人的电脑上操作。\n\n"
                    f"绑定机器：{machineid.short(fp_saved)}\n"
                    f"当前机器：{machineid.short(fp_now)}\n\n"
                    "密码已验证通过。\n要在这台新电脑上启用发布权限吗？\n"
                    "（切换后旧电脑将失去发布权限）"):
                self._log("发布更新：已取消（机器指纹不匹配）")
                return
            self.cfg["admin_fp"] = fp_now
            self.cfg["admin_fp_info"] = machineid.raw_parts()
            save_cfg(self.cfg)
            self._log(f"授权已切换到新机器：{machineid.short(fp_now)}")
            messagebox.showinfo("已切换",
                                "发布权限已绑定到这台电脑。\n以后发布只需输密码。")

        self._publish_update_dialog()

    def _publish_update_dialog(self):
        win = ctk.CTkToplevel(self)
        win.title("发布更新通知")
        win.geometry("460x520")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="发布更新通知", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=18, pady=(16, 2))
        ctk.CTkLabel(win, text="所有在线用户下次启动会收到更新提示",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(win, text="新版本号（要比当前大）", anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(fill="x", padx=18)
        ver_e = ctk.CTkEntry(win, height=32, corner_radius=8, font=("Consolas", 11))
        ver_e.pack(fill="x", padx=18, pady=(2, 8))
        parts = APP_VERSION.split(".")
        try:
            parts[-1] = str(int(parts[-1]) + 1)
        except Exception:
            parts = ["1", "0", "1"]
        ver_e.insert(0, ".".join(parts))

        ctk.CTkLabel(win, text="下载链接", anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(fill="x", padx=18)
        url_e = ctk.CTkEntry(win, height=32, corner_radius=8,
                             placeholder_text="https://...", font=("Consolas", 10))
        url_e.pack(fill="x", padx=18, pady=(2, 8))

        ctk.CTkLabel(win, text="更新说明", anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(fill="x", padx=18)
        note_t = ctk.CTkTextbox(win, height=90, corner_radius=8,
                                font=("Microsoft YaHei", 10))
        note_t.pack(fill="x", padx=18, pady=(2, 6))
        note_t.insert("1.0", "• 修复若干问题\n• 新增功能：")

        msg = ctk.CTkLabel(win, text="", anchor="w",
                           font=("Microsoft YaHei", 10), text_color=DANGER)
        msg.pack(fill="x", padx=18)

        force_var = tk.BooleanVar(value=False)
        ctk.CTkCheckBox(win, text="强制更新（不更新就无法继续使用）",
                        variable=force_var, font=("Microsoft YaHei", 10),
                        text_color=TEXT_SUB).pack(fill="x", padx=20, pady=(0, 8))

        def do_publish():
            ver = ver_e.get().strip()
            url = url_e.get().strip()
            notes = note_t.get("1.0", "end").strip()
            if not ver:
                msg.configure(text="版本号不能空")
                return
            msg.configure(text="发布中…", text_color="#E0A800")
            win.update_idletasks()

            def work():
                try:
                    ok = boardsrc.publish_update(ver, url, notes, force=bool(force_var.get()))
                except TypeError:
                    ok = boardsrc.publish_update(ver, url, notes)
                def done():
                    if ok:
                        msg.configure(text=f"✅ 已发布 {ver}，用户下次启动会收到",
                                      text_color="#3FB950")
                        self._log(f"已发布更新通知：{ver}")
                        win.after(1200, win.destroy)
                    else:
                        msg.configure(text="❌ 发布失败（网络）", text_color=DANGER)
                win.after(0, done)
            threading.Thread(target=work, daemon=True).start()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(8, 14))
        ctk.CTkButton(row, text="发布", height=34, corner_radius=8,
                      fg_color="#8A5CF6", hover_color="#7C4DFF",
                      font=("Microsoft YaHei", 11, "bold"),
                      command=do_publish).pack(side="left")
        ctk.CTkButton(row, text="取消", width=80, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="left", padx=8)

    def _show_update_dialog(self, data):
        latest = str(data.get("version") or "").strip()
        if not latest or latest == APP_VERSION:
            return
        url = data.get("url") or ""
        notes = data.get("notes") or ""

        win = ctk.CTkToplevel(self)
        win.title("发现新版本")
        win.geometry("480x380")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="🎉 发现新版本", anchor="w",
                     font=("Microsoft YaHei", 16, "bold"),
                     text_color=ACCENT).pack(fill="x", padx=20, pady=(16, 4))
        ctk.CTkLabel(win, text=f"当前版本 {APP_VERSION}　→　最新版本 {latest}",
                     anchor="w", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=20, pady=(0, 8))

        box = ctk.CTkTextbox(win, corner_radius=10, fg_color=BG_INPUT,
                             font=("Microsoft YaHei", 10), text_color=TEXT_STRONG)
        box.pack(fill="both", expand=True, padx=18, pady=(0, 10))
        box.insert("1.0", notes or "（这个版本没有写更新说明）")
        box.configure(state="disabled")

        prog = ctk.CTkProgressBar(win, height=8, corner_radius=4, progress_color=ACCENT)
        prog.set(0)
        ptext = ctk.CTkLabel(win, text="", font=("Microsoft YaHei", 9), text_color=TEXT_DIM)

        def _force_quit():
            if data.get("force"):
                if not messagebox.askyesno(
                        "必须更新",
                        "这个版本要求必须更新后才能使用。\n\n现在退出启动器吗？",
                        parent=win):
                    return
            win.destroy()

        if data.get("force"):
            win.protocol("WM_DELETE_WINDOW", _force_quit)
            ctk.CTkLabel(win, text="⚠️ 此版本为强制更新，不更新无法继续使用",
                         font=("Microsoft YaHei", 10), text_color="#E0A800").pack(
                fill="x", padx=20, pady=(0, 6))

        def do_update():
            if not url:
                messagebox.showinfo("提示", "没有提供下载地址", parent=win)
                return
            import updater
            if not updater.is_zip(url):
                try:
                    import webbrowser
                    webbrowser.open(url)
                except Exception:
                    pass
                return
            prog.pack(fill="x", padx=20, pady=(0, 2))
            ptext.pack(fill="x", padx=20, pady=(0, 8))
            ptext.configure(text="正在下载更新…")

            def work():
                try:
                    z = updater.download_update(
                        url, log=lambda m: self._log(m),
                        progress=lambda d, t: self._ui(
                            lambda: (prog.set(d / t if t else 0),
                                     ptext.configure(text=f"下载中 {d/1048576:.1f}/{t/1048576:.1f} MB"))))
                    self._ui(lambda: ptext.configure(text="正在解压…"))
                    bat = updater.apply_update(z, log=lambda m: self._log(m))
                    self._ui(lambda: ptext.configure(text="即将重启完成更新…"))
                    time.sleep(1.0)
                    updater.launch_updater(bat)
                    self._ui(lambda: (win.destroy(), self._exit_for_update()))
                except Exception as e:
                    self._ui(lambda: ptext.configure(text=f"更新失败：{e}", text_color=DANGER))
                    self._log(f"自动更新失败：{e}")

            threading.Thread(target=work, daemon=True).start()
            win.destroy()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 14))
        ctk.CTkButton(row, text="立即更新", height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 12, "bold"),
                      command=do_update).pack(side="left", padx=4)
        ctk.CTkButton(row, text="以后再说", height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="left", padx=4)

    # ================= 界面 =================
    def _make_logo(self, size=160):
        """程序绘制干净 logo：圆角蓝底 + 白色 CL"""
        from PIL import Image, ImageDraw, ImageFont
        S = size * 4              # 超采样，缩小后边缘平滑
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        r = int(S * 0.22)
        d.rounded_rectangle([0, 0, S - 1, S - 1], radius=r, fill=(59, 130, 246, 255))
        # 顶部高光
        d.rounded_rectangle([int(S*0.06), int(S*0.06), int(S*0.94), int(S*0.5)],
                            radius=int(r*0.8), fill=(96, 165, 250, 90))
        # CL 字样
        txt = "CL"
        fs = int(S * 0.52)
        font = None
        for name in ("msyhbd.ttc", "msyh.ttc", "arialbd.ttf", "arial.ttf"):
            try:
                font = ImageFont.truetype(name, fs)
                break
            except Exception:
                continue
        if font is None:
            font = ImageFont.load_default()
        bbox = d.textbbox((0, 0), txt, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        d.text(((S - tw) / 2 - bbox[0], (S - th) / 2 - bbox[1] - S * 0.02),
               txt, font=font, fill=(255, 255, 255, 255))
        return img.resize((size, size), Image.LANCZOS)

    def _is_light(self):
        try:
            h = (BG_MAIN or "#0D0F14").lstrip("#")
            if len(h) == 3:
                h = "".join(c * 2 for c in h)
            r, g, b = (int(h[i:i+2], 16) for i in (0, 2, 4))
            return (0.299*r + 0.587*g + 0.114*b) / 255 > 0.6
        except Exception:
            return False

    def _apply_theme_now(self):
        """保存主题并立刻重启自身（视觉上等同热切换）"""
        save_cfg(self.cfg)
        try:
            import subprocess, sys
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable], close_fds=True)
            else:
                pyw = Path(sys.executable).with_name("pythonw.exe")
                exe = str(pyw if pyw.exists() else sys.executable)
                subprocess.Popen([exe, "ui.py"], cwd=str(apppaths.app_dir()), close_fds=True)
        except Exception as e:
            self._log(f"重启失败：{e}")
        try:
            os._exit(0)
        except Exception:
            pass

    def _onboarding(self):
        """首次启动向导：介绍 → 主题 → 账号 → 启动（可跳过）"""
        if self.cfg.get("onboarded"):
            return
        win = ctk.CTkToplevel(self)
        win.title("欢迎使用 CL 创造启动器")
        win.geometry("620x460")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        box = ctk.CTkFrame(win, fg_color=BG_CARD, corner_radius=12)
        box.pack(fill="both", expand=True, padx=18, pady=18)
        title = ctk.CTkLabel(box, text="", font=("Microsoft YaHei", 18, "bold"),
                             text_color=TEXT_STRONG)
        title.pack(pady=(18, 6))
        body = ctk.CTkLabel(box, text="", font=("Microsoft YaHei", 11),
                            text_color=TEXT_SUB, justify="left", wraplength=540)
        body.pack(padx=24)
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=20, pady=16)

        state = {"step": 0}

        def finish(skip=False):
            self.cfg["onboarded"] = True
            save_cfg(self.cfg)
            win.destroy()
            if skip:
                self._log("已跳过新手教程")

        ctk.CTkButton(row, text="跳过教程", width=96, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: finish(True)).pack(side="left")

        def next_btn(text, cmd):
            ctk.CTkButton(row, text=text, width=110, height=32, corner_radius=8,
                          fg_color=ACCENT, hover_color=ACCENT_HOVER,
                          font=("Microsoft YaHei", 11, "bold"),
                          command=cmd).pack(side="right")

        steps = [
            ("欢迎使用 CL 创造启动器",
             "这是一个免费的 Minecraft Java 版启动器。\n\n"
             "接下来用 3 步带你上手：了解页面 → 选主题 → 创建账号。\n"
             "随时可以点左下角「跳过教程」。"),
            ("主要页面",
             "启动：选版本、配内存、进游戏\n"
             "模组：管理已装模组（支持中文翻译）\n"
             "下载：版本 / 模组 / 资源包 / 光影 / 整合包 / 插件\n"
             "开服：一键开 Paper/原版/Fabric 服，带面板\n"
             "联机：陶瓦联机，房间码和 HMCL/PCL 互通\n"
             "在线讨论：发帖、看别人配置"),
            ("选择界面配色",
             "默认是深灰（推荐）。也可以换成浅色，重启后生效。"),
            ("创建账号",
             "任选一种：\n"
             "· 离线登录：随便填个玩家名就能玩\n"
             "· 微软登录：正版账号，用链接登录（手机也能登）\n"
             "· 第三方登录：LittleSkin 等，拖入账号文件"),
            ("准备完成",
             "配置已保存。点「启动游戏」开始玩吧！\n\n"
             "以后想改设置，点右上角「设置」。"),
        ]

        def render():
            i = state["step"]
            head, txt = steps[i]
            title.configure(text=head)
            body.configure(text=txt)
            for w in row.winfo_children():
                if isinstance(w, ctk.CTkButton) and w.cget("text") != "跳过教程":
                    w.destroy()
            if i == 2:
                for w in getattr(self, "_wiz_crow", [None])[:0]:
                    pass
                try:
                    if getattr(self, "_wiz_crow_frame", None) is not None:
                        self._wiz_crow_frame.destroy()
                except Exception:
                    pass
                ctk.CTkButton(row, text="深灰（默认）", width=120, height=32, corner_radius=8,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda: (self.cfg.__setitem__("light", False), save_cfg(self.cfg),
                                               messagebox.askyesno("应用主题", "现在重启启动器让配色生效吗？") and self._apply_theme_now(), render())
                              ).pack(side="right", padx=4)
                ctk.CTkButton(row, text="浅色", width=90, height=32, corner_radius=8,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda: (self.cfg.__setitem__("light", True), save_cfg(self.cfg),
                                               messagebox.askyesno("应用主题", "现在重启启动器让配色生效吗？") and self._apply_theme_now(), render())
                              ).pack(side="right", padx=4)
            elif i == 3:
                ctk.CTkButton(row, text="离线登录", width=100, height=32, corner_radius=8,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda: (self.cfg.__setitem__("acc_mode", "offline"), save_cfg(self.cfg), self._log("已选择离线登录"), render())
                              ).pack(side="right", padx=4)
                ctk.CTkButton(row, text="微软登录", width=100, height=32, corner_radius=8,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda: (self.cfg.__setitem__("acc_mode", "msa"), save_cfg(self.cfg),
                                               self._ms_login() if hasattr(self, "_ms_login") else None)
                              ).pack(side="right", padx=4)
                ctk.CTkButton(row, text="第三方", width=90, height=32, corner_radius=8,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda: (self.cfg.__setitem__("acc_mode", "3rd"), save_cfg(self.cfg),
                                               self._open_3rd_login() if hasattr(self, "_open_3rd_login") else None)
                              ).pack(side="right", padx=4)
            elif i == len(steps) - 1:
                next_btn("启动游戏", lambda: (finish(), self._launch() if hasattr(self, "_launch") else None))
            else:
                next_btn("下一步", lambda: (state.__setitem__("step", min(i + 1, len(steps) - 1)), render()))
            if i > 0:
                ctk.CTkButton(row, text="上一步", width=90, height=30, corner_radius=8,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda: (state.__setitem__("step", i - 1), render())
                              ).pack(side="right", padx=8)

        render()

    def _play_splash(self):
        """启动动画（splash.py：代码绘制 + 淡入淡出）"""
        try:
            import importlib
            import splash as _splash_mod
            importlib.reload(_splash_mod)
            self._splash_obj = _splash_mod.Splash(self, light=self._is_light())
            return self._splash_obj.win
        except Exception as e:
            try:
                self._log(f"启动动画失败：{e}")
            except Exception:
                pass
            return None

    def _build(self):
        # ---------- 顶栏：实例选择 ----------
        top = ctk.CTkFrame(self, height=52, corner_radius=0, fg_color=BG_CARD)
        top.pack(fill="x", side="top")
        top.pack_propagate(False)

        logo_box = ctk.CTkFrame(top, fg_color="transparent", width=64)
        logo_box.pack(side="left", padx=(18, 8))
        logo_box.pack_propagate(False)
        ctk.CTkLabel(logo_box, text="CL", font=("Segoe UI", 20, "bold"),
                     text_color=ACCENT, height=22).pack()
        ctk.CTkLabel(logo_box, text="Beta2.0.4", font=("Segoe UI", 8, "bold"),
                     text_color=ACCENT, height=12).pack()

        ctk.CTkLabel(top, text="实例", font=("Segoe UI", 12),
                     text_color=TEXT_SUB).pack(side="left", padx=(6, 4))

        self.inst_names = [f"{i['name']}  ·  {i['path']}" for i in self.cfg["instances"]]
        current_show = ""
        for i in self.cfg["instances"]:
            if i["path"] == self.cfg.get("current"):
                current_show = f"{i['name']}  ·  {i['path']}"
        self.inst_var = ctk.StringVar(value=current_show or "（无实例）")
        self.inst_menu = ctk.CTkOptionMenu(
            top, values=self.inst_names or ["（无实例）"], variable=self.inst_var,
            width=340, height=32, corner_radius=8, fg_color=BG_BTN,
            button_color=BG_BTN_HOVER, font=("Segoe UI", 12),
            command=self._switch_instance)
        self.inst_menu.pack(side="left", padx=4)
        tip(self.inst_menu, "切换 .minecraft 实例\n可以同时管理多个不同位置的 .minecraft 文件夹")

        ctk.CTkButton(top, text="＋ 新建 .minecraft", width=126, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER, font=("Segoe UI", 12),
                      command=self._create_instance).pack(side="left", padx=(6, 3))

        ctk.CTkButton(top, text="＋ 添加已有 .minecraft", width=150, height=32, corner_radius=8,
                      fg_color="transparent", hover_color=BG_BTN, border_width=1,
                      border_color=BG_BTN, font=("Segoe UI", 12),
                      command=self._add_instance).pack(side="left", padx=3)

        ctk.CTkButton(top, text="浏览器", width=80, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Segoe UI", 12),
                      command=self._open_browser).pack(side="left", padx=4)

        ctk.CTkButton(top, text="设置", width=70, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER, font=("Microsoft YaHei", 12),
                      command=self._open_settings).pack(side="left", padx=4)

        ctk.CTkButton(top, text="打开目录", width=90, height=32, corner_radius=8,
                      fg_color="transparent", hover_color=BG_BTN,
                      font=("Segoe UI", 12), text_color=TEXT_DIM,
                      command=self._open_mcdir).pack(side="left")

        # ---------- 左侧版本 ----------
        side = ctk.CTkFrame(self, width=250, corner_radius=0, fg_color=BG_CARD)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        ctk.CTkLabel(side, text="版本列表", font=("Segoe UI", 12, "bold"),
                     anchor="w", text_color=TEXT_SUB).pack(fill="x", padx=16, pady=(12, 4))

        self.list_frame = ctk.CTkScrollableFrame(side, fg_color="transparent")
        self.list_frame.pack(fill="both", expand=True, padx=8)

        ctk.CTkButton(side, text="打开日志文件夹", height=30, corner_radius=8,
                      fg_color="transparent", hover_color=BG_BTN,
                      font=("Segoe UI", 11), text_color=TEXT_DIM,
                      command=self._open_logs).pack(fill="x", padx=12, pady=10)

        # ---------- 右侧 Tab ----------
        self.tabs = ctk.CTkTabview(self, fg_color=BG_MAIN,
                                   segmented_button_selected_color=ACCENT,
                                   segmented_button_fg_color=BG_CARD,
                                   segmented_button_unselected_color=BG_CARD,
                                   command=self._on_tab_change)
        self.tabs.pack(side="left", fill="both", expand=True, padx=16, pady=12)
        self.tab_launch = self.tabs.add("启动")
        self.tab_mods = self.tabs.add("模组")
        self.tab_download = self.tabs.add("下载")
        self.tab_server = self.tabs.add("开服")
        self.tab_board = self.tabs.add("在线讨论")
        self.tab_room = self.tabs.add("联机")

        # 启动页立刻建；下载/开服页用到时再建（加快启动）
        self._built = set()
        self._build_launch_tab()
        # 启动时刷新一次账号显示（否则正版模式那栏是空的）
        try:
            self._refresh_account()
        except Exception:
            pass
        self._built.update({"启动"})
        try:
            self.tabs.configure(command=self._on_tab_change)
        except Exception:
            pass
        self._attach_tips()
        self._register_dnd_all()
        try:
            if self._apply_proxy_env():
                self._log("已启用代理：" + str(self.cfg.get("proxy_url")))
        except Exception:
            pass
        self._refresh_versions()

    def _fade_in(self):
        """切换页面时轻微淡入（可在设置里关）"""
        if not self.cfg.get("animations", True):
            return
        try:
            self.attributes("-alpha", 0.93)

            def step(i=0):
                try:
                    a = 0.93 + i * 0.0175
                    self.attributes("-alpha", min(1.0, a))
                except Exception:
                    return
                if i < 4:
                    self.after(25, lambda: step(i + 1))
                else:
                    try:
                        self.attributes("-alpha", 1.0)   # 确保完全不透明
                    except Exception:
                        pass
            step()
        except Exception:
            pass

    def _on_tab_change(self, name=None):
        """下载 / 开服页第一次点开时才创建（加快启动速度）"""
        _first = name not in getattr(self, "_built", set())
        if _first:
            self._fade_in()
        name = name or self.tabs.get()
        if name in getattr(self, "_built", set()):
            return
        try:
            if name == "下载":
                self._build_download_tab()
            elif name == "模组":
                self._build_mods_tab()
                self._refresh_mods()
            elif name == "联机":
                self._build_room_tab()
            elif name == "在线讨论":
                self._build_board_tab()
            elif name == "开服":
                self._build_server_tab()
                self._refresh_servers()
                # 网络类操作延后，避免卡住页面创建
                self.after(300, self._refresh_addresses)
                self.after(400, self._update_stats)
            self._built.add(name)
            self._attach_tips()
            self._register_dnd_all()
        except Exception as e:
            try:
                self._log(f"页面初始化失败：{e}")
            except Exception:
                pass

    def _build_launch_tab(self):
        p = self.tab_launch
        self.title_lbl = ctk.CTkLabel(p, text="未选择版本",
                                      font=("Segoe UI", 22, "bold"), anchor="w")
        self.title_lbl.pack(fill="x")
        self.sub_lbl = ctk.CTkLabel(p, text="", font=("Segoe UI", 11),
                                    text_color=TEXT_DIM, anchor="w")
        self.sub_lbl.pack(fill="x", pady=(2, 12))

        card = ctk.CTkFrame(p, corner_radius=14, fg_color=BG_CARD)
        card.pack(fill="x", pady=(0, 12))

        # 账号模式
        r0 = ctk.CTkFrame(card, fg_color="transparent")
        r0.pack(fill="x", padx=16, pady=(14, 4))
        ctk.CTkLabel(r0, text="账号", width=64, anchor="w", font=("Segoe UI", 13)).pack(side="left")
        acc = core.load_account()
        self.has_ms = bool(acc and core.account_valid(acc))
        self.mode_var = ctk.StringVar(value=self.cfg.get("mode", "离线"))
        seg = ctk.CTkSegmentedButton(r0, values=["离线", "正版", "第三方"],
                                     variable=self.mode_var,
                                     height=32, width=150,
                                     corner_radius=8,
                                     font=("Microsoft YaHei", 12),
                                     fg_color=BG_CARD,
                                     selected_color=ACCENT,
                                     selected_hover_color=ACCENT_HOVER,
                                     unselected_color=BG_BTN,
                                     unselected_hover_color=BG_BTN_HOVER,
                                     text_color=TEXT_STRONG,
                                     text_color_disabled=TEXT_DIM,
                                     command=self._switch_mode)
        seg.pack(side="left")
        tip(seg, "离线：不需要账号，只能玩本地存档\n正版：用微软账号登录，可以进正版服务器")
        self.acc_lbl = ctk.CTkLabel(r0, text="", font=("Segoe UI", 11), text_color=TEXT_DIM)
        self.acc_lbl.pack(side="left", padx=10)
        ctk.CTkButton(r0, text="退出", width=48, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color="#3A1D1F", text_color="#E5484D",
                      font=("Microsoft YaHei", 10),
                      command=self._ms_logout).pack(side="right", padx=(0, 4))
        ctk.CTkButton(r0, text="登录", width=56, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER, font=("Segoe UI", 11),
                      command=self._login_any).pack(side="right")

        bsk = ctk.CTkButton(r0, text="皮肤", width=56, height=28, corner_radius=8,
                            fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                            font=("Microsoft YaHei", 11), command=self._open_skin_dialog)
        bsk.pack(side="right", padx=(0, 4))
        tip(bsk, "管理正版账号的皮肤和披风")

        bsw = ctk.CTkButton(r0, text="切换账号", width=78, height=28, corner_radius=8,
                            fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                            font=("Microsoft YaHei", 11), command=self._login_any)
        bsw.pack(side="right", padx=(0, 4))
        tip(bsw, "重新打开登录窗口，换另一个微软账号\n"
                 "（登录成功后自动覆盖当前账号）")

        r1 = ctk.CTkFrame(card, fg_color="transparent")
        r1.pack(fill="x", padx=16, pady=(6, 6))
        ctk.CTkLabel(r1, text="玩家名", width=64, anchor="w", font=("Segoe UI", 13)).pack(side="left")
        self.name_entry = ctk.CTkEntry(r1, height=32, corner_radius=8, font=("Segoe UI", 13))
        self.name_entry.insert(0, self.cfg.get("player", "Player"))
        self.name_entry.pack(side="left", fill="x", expand=True)

        r2 = ctk.CTkFrame(card, fg_color="transparent")
        r2.pack(fill="x", padx=16, pady=(6, 14))
        ctk.CTkLabel(r2, text="内存", width=64, anchor="w", font=("Segoe UI", 13)).pack(side="left")
        self.mem_entry = ctk.CTkEntry(r2, height=32, width=150, corner_radius=8,
                                      font=("Microsoft YaHei", 12))
        self.mem_entry.insert(0, str(self.cfg.get("memory", 2048)))
        self.mem_entry.pack(side="left")
        ctk.CTkLabel(r2, text="MB（建议 2048，8G 内存别超过 3072）", anchor="w",
                     font=("Microsoft YaHei", 10), text_color=TEXT_FAINT).pack(side="left", padx=8)

        r3 = ctk.CTkFrame(card, fg_color="transparent")
        r3.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkLabel(r3, text="模组加载器", width=64, anchor="w",
                     font=("Microsoft YaHei", 13)).pack(side="left")
        self.loader_info_lbl = ctk.CTkLabel(r3, text="—", anchor="w",
                                            font=("Microsoft YaHei", 11),
                                            text_color=TEXT_SUB)
        self.loader_info_lbl.pack(side="left", padx=(0, 10))
        btn_ld = ctk.CTkButton(r3, text="修改加载器", width=100, height=28,
                               corner_radius=8, fg_color=BG_BTN,
                               hover_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11),
                               command=self._open_loader_dialog)
        btn_ld.pack(side="left")
        tip(btn_ld, "给当前版本换 / 升级模组加载器\n"
                    "支持 Fabric / Quilt / Forge / NeoForge\n"
                    "会新建一个版本，不动原来的")

        self.launch_btn = ctk.CTkButton(p, text="启 动 游 戏", height=50, corner_radius=12,
                                        font=("Segoe UI", 16, "bold"),
                                        fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                        command=self._launch)
        self.launch_btn.pack(fill="x", pady=(0, 8))

        bed_row = ctk.CTkFrame(p, fg_color="transparent")
        bed_row.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(bed_row, text="启动基岩版（商店版）", width=170, height=30,
                      corner_radius=8, fg_color="#2E7D5B", hover_color="#256B4D",
                      font=("Microsoft YaHei", 11), text_color="#E8F5EE",
                      command=self._launch_bedrock).pack(side="left")
        bed_upd = ctk.CTkButton(bed_row, text="更新基岩版", width=96, height=30,
                                corner_radius=8, fg_color=BG_BTN,
                                hover_color=BG_BTN_HOVER,
                                font=("Microsoft YaHei", 10),
                                command=self._bedrock_update)
        bed_upd.pack(side="left", padx=(8, 0))
        tip(bed_upd, "打开微软商店的「库 → 更新」页面\n基岩版只能由商店更新")
        self._bed_tip = ctk.CTkLabel(bed_row, text="只需要微软账号，不需要正版游戏",
                                     anchor="w", font=("Microsoft YaHei", 9),
                                     text_color=TEXT_DIM)
        self._bed_tip.pack(side="left", padx=8)

        self.status = ctk.CTkLabel(p, text="", anchor="w", font=("Segoe UI", 11),
                                   text_color=TEXT_DIM)
        self.status.pack(fill="x", pady=(0, 6))

        hdr = ctk.CTkFrame(p, fg_color="transparent")
        hdr.pack(fill="x")
        ctk.CTkLabel(hdr, text="运行日志", anchor="w", font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(side="left")
        ctk.CTkButton(hdr, text="导出运行日志", width=110, height=26, corner_radius=6,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=self._export_launch_logs).pack(side="right")
        self.log = ctk.CTkTextbox(p, corner_radius=12, fg_color=BG_INPUT,
                                  font=("Consolas", 10), text_color=TEXT_SUB)
        self.log.pack(fill="both", expand=True, pady=(4, 0))
        self.log.configure(state="disabled")

    PACK_KINDS = {
        "资源包": ("resourcepacks", "zip"),
        "光影包": ("shaderpacks", "zip"),
        "数据包": ("datapacks", "zip"),
    }

    def _pack_dir(self, kind):
        sub = self.PACK_KINDS[kind][0]
        d = core.MC_DIR / sub
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _build_packs_tab(self):
        p = self.tab_packs
        sub = ctk.CTkTabview(p, fg_color=BG_MAIN,
                             segmented_button_selected_color=ACCENT,
                             segmented_button_fg_color=BG_CARD,
                             segmented_button_unselected_color=BG_CARD)
        sub.pack(fill="both", expand=True)
        self.pack_sub = sub
        self._pack_lists = {}
        for kind in ("资源包", "光影包", "数据包"):
            tab = sub.add(kind)
            self._build_pack_page(tab, kind)

    def _build_pack_page(self, parent, kind):
        if not hasattr(self, "_pack_lists"):
            self._pack_lists = {}
        sub = ctk.CTkTabview(parent, fg_color=BG_MAIN,
                             segmented_button_selected_color=ACCENT,
                             segmented_button_fg_color=BG_CARD,
                             segmented_button_unselected_color=BG_CARD)
        sub.pack(fill="both", expand=True)
        tab_online = sub.add("在线下载")
        tab_local = sub.add("本地文件")

        # ---------------- 在线 ----------------
        top = ctk.CTkFrame(tab_online, fg_color="transparent")
        top.pack(fill="x", pady=(0, 6))
        entry = ctk.CTkEntry(top, height=30, corner_radius=8,
                             placeholder_text=f"搜{kind}（英文更准，中文也能搜）",
                             font=("Microsoft YaHei", 11))
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e, k=kind, en=entry: self._pack_search(k, en.get()))

        btn = ctk.CTkButton(top, text="搜索", width=70, height=30, corner_radius=8,
                            fg_color=ACCENT, hover_color=ACCENT_HOVER,
                            font=("Microsoft YaHei", 11),
                            command=lambda k=kind, en=entry: self._pack_search(k, en.get()))
        btn.pack(side="left", padx=6)

        ctk.CTkButton(top, text="★ 推荐", width=76, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda k=kind: self._show_recommend(
                          {"资源包": "resourcepack", "光影包": "shader",
                           "数据包": "datapack"}[k])).pack(side="left")
        tip(entry, f"从 Modrinth 搜索{kind}\n搜到后点「安装」直接放进 {self.PACK_KINDS[kind][0]} 目录")

        status = ctk.CTkLabel(tab_online, text="输入关键词搜索", anchor="w",
                              font=("Microsoft YaHei", 10), text_color=TEXT_DIM)
        status.pack(fill="x", pady=(0, 4))

        rlist = ctk.CTkScrollableFrame(tab_online, fg_color=BG_CARD, corner_radius=12)
        rlist.pack(fill="both", expand=True)

        if not hasattr(self, "_pack_online"):
            self._pack_online = {}
        self._pack_online[kind] = {"list": rlist, "status": status, "rows": []}

        # ---------------- 本地 ----------------
        bar = ctk.CTkFrame(tab_local, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 6))

        info = ctk.CTkLabel(bar, text="", anchor="w",
                            font=("Microsoft YaHei", 11), text_color=TEXT_SUB)
        info.pack(side="left")

        tip_txt = {
            "资源包": "改材质、音效、界面\n放进 resourcepacks，游戏里「选项 → 资源包」启用",
            "光影包": "让画面有真实光照\n需要 OptiFine 或 Iris 才生效",
            "数据包": "改玩法、加配方、加结构\n新建世界会读取 datapacks 目录",
        }[kind]

        b_open = ctk.CTkButton(bar, text="打开文件夹", width=96, height=28,
                               corner_radius=8, fg_color=BG_BTN,
                               hover_color=BG_BTN_HOVER, font=("Microsoft YaHei", 10),
                               command=lambda k=kind: os.startfile(str(self._pack_dir(k))))
        b_open.pack(side="right")
        tip(b_open, tip_txt)

        b_add = ctk.CTkButton(bar, text="＋ 添加", width=84, height=28, corner_radius=8,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda k=kind: self._add_pack(k))
        b_add.pack(side="right", padx=6)

        lst = ctk.CTkScrollableFrame(tab_local, fg_color=BG_CARD, corner_radius=12)
        lst.pack(fill="both", expand=True)
        self._pack_lists[kind] = (lst, info)
        self._refresh_packs(kind)

    def _pack_search(self, kind, query):
        _bx = self._pack_online.get(kind)
        if _bx:
            try:
                self._list_loading(_bx["list"])
            except Exception:
                pass
        query = (query or "").strip()
        box = self._pack_online.get(kind)
        if not box:
            return
        if not query:
            box["status"].configure(text="先输入关键词", text_color="#E0A800")
            return

        pt = {"资源包": "resourcepack", "光影包": "shader", "数据包": "datapack"}[kind]
        q_en = query
        note = ""
        if translate.has_chinese(query):
            box["status"].configure(text=f"正在翻译「{query}」…", text_color="#E0A800")
            self.update_idletasks()
            try:
                q_en = translate.to_english(query)
                if q_en != query:
                    note = f"（{query} → {q_en}）"
            except Exception:
                pass

        box["status"].configure(text=f"正在搜索「{q_en}」{note}…", text_color="#E0A800")
        for w in box["list"].winfo_children():
            w.destroy()
        box["rows"] = []

        def work():
            try:
                res = modsrc.search("Modrinth", q_en, "", "", project_type=pt)
                self.mod_q.put(("pack_results", kind, res))
            except Exception as e:
                self.mod_q.put(("pack_status", kind, f"❌ 搜索失败：{e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    LOADER_CN = {"fabric": "Fabric", "forge": "Forge", "neoforge": "NeoForge",
                 "quilt": "Quilt", "liteloader": "LiteLoader", "rift": "Rift",
                 "paper": "Paper", "spigot": "Spigot", "bukkit": "Bukkit",
                 "purpur": "Purpur", "folia": "Folia", "velocity": "Velocity",
                 "waterfall": "Waterfall", "bungeecord": "BungeeCord",
                 "minecraft": "原版", "datapack": "数据包",
                 "iris": "Iris", "optifine": "OptiFine", "canvas": "Canvas",
                 "vanilla": "原版"}

    @staticmethod
    def _ver_key(v):
        parts = []
        for p in str(v).replace("-", ".").split("."):
            parts.append(int(p) if p.isdigit() else 0)
        return tuple(parts)

    def _annotate_items(self, items, kinds=("mod", "modpack")):
        """给结果补上「所需加载器」和「支持版本区间」"""
        try:
            ids = [it.get("id") for it in items if it.get("id")]
            info = modsrc.projects_info(ids) if ids else {}
        except Exception:
            info = {}
        for it in items:
            d = info.get(it.get("id") or "") or {}
            loaders = [self.LOADER_CN.get(x, x.title()) for x in (d.get("loaders") or [])]
            vers = d.get("game_versions") or []
            ver_txt = ""
            if vers:
                try:
                    sv = sorted(vers, key=self._ver_key)
                    ver_txt = sv[0] if sv[0] == sv[-1] else f"{sv[0]} ~ {sv[-1]}"
                except Exception:
                    ver_txt = vers[0]
            bits = []
            if loaders:
                bits.append("/".join(loaders[:3]))
            if ver_txt:
                bits.append(f"MC {ver_txt}")
            it["meta"] = " · ".join(bits)
        return items

    def _list_loading(self, container):
        """列表加载中：显示一个来回滑动的进度条，并让任务栏小横杠也来回滑"""
        try:
            for w in container.winfo_children():
                w.destroy()
            import tkinter.ttk as ttk
            bar = ttk.Progressbar(container, mode="indeterminate", length=260)
            bar.pack(pady=26)
            bar.start(12)
            container._loadbar = bar
        except Exception:
            pass
        self._set_global_progress(frac=None, text="正在加载…")

    def _stop_list_loading(self, container=None):
        try:
            bar = getattr(container, "_loadbar", None)
            if bar is not None:
                bar.stop()
                bar.destroy()
        except Exception:
            pass

    def _dl_is_cards(self):
        return (self.cfg.get("dl_view") or "list") == "cards"

    def _dl_clear(self, container):
        for w in container.winfo_children():
            w.destroy()

    def _dl_render(self, container, res, install_cb, install_text="安装",
                   emoji="🧩", status=None, kind_hint=""):
        """
        通用结果渲染：按设置渲染成 列表 或 卡片。
        返回 [(标题label, 描述label, item, 图标label), ...] 便于后续回填图标/翻译。
        """
        self._dl_clear(container)
        out = []
        if not res:
            if status:
                status.configure(text="没搜到，换个关键词试试", text_color="#E0A800")
            return out

        cards = self._dl_is_cards()
        if cards:
            try:
                container.grid_columnconfigure(0, weight=1)
                container.grid_columnconfigure(1, weight=1)
            except Exception:
                pass

        for idx, item in enumerate(res):
            dl = item.get("downloads", 0)
            dl_txt = (f"下载 {dl/1000000:.1f}M" if dl >= 1000000
                      else f"下载 {dl//1000}K" if dl >= 1000 else f"下载 {dl}")

            if cards:
                r, c = idx // 2, idx % 2
                card = ctk.CTkFrame(container, fg_color=BG_INPUT, corner_radius=10,
                                    border_width=1, border_color=BG_BTN)
                card.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)

                top = ctk.CTkFrame(card, fg_color="transparent")
                top.pack(fill="x", padx=10, pady=(10, 2))
                ilbl = ctk.CTkLabel(top, text=emoji, width=52, height=52,
                                    fg_color=BG_CARD, corner_radius=10,
                                    font=("Segoe UI Emoji", 18))
                ilbl.pack(side="left", padx=(0, 10))

                mid = ctk.CTkFrame(top, fg_color="transparent")
                mid.pack(side="left", fill="both", expand=True)
                tlbl = ctk.CTkLabel(mid, text=item["title"], anchor="w",
                                    font=("Microsoft YaHei", 13, "bold"),
                                    text_color=TEXT_MAIN)
                tlbl.pack(fill="x")
                ctk.CTkLabel(mid, text=f"{item.get('source','')} · {dl_txt}", anchor="w",
                             font=("Microsoft YaHei", 9),
                             text_color=TEXT_FAINT).pack(fill="x")
                if item.get("meta"):
                    ctk.CTkLabel(mid, text=item["meta"], anchor="w",
                                 font=("Microsoft YaHei", 9),
                                 text_color="#7C8AA5").pack(fill="x")

                dlbl = ctk.CTkLabel(card, text=item.get("desc", ""), anchor="w",
                                    wraplength=440, justify="left",
                                    font=("Microsoft YaHei", 10),
                                    text_color=TEXT_SUB)
                dlbl.pack(fill="x", padx=10, pady=(2, 6))

                bottom = ctk.CTkFrame(card, fg_color="transparent")
                bottom.pack(fill="x", padx=10, pady=(0, 10))
                ctk.CTkButton(bottom, text=install_text, width=86, height=30,
                              corner_radius=8, fg_color=ACCENT,
                              hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 11, "bold"),
                              command=lambda it=item: install_cb(it)
                              ).pack(side="right")
            else:
                row = ctk.CTkFrame(container, fg_color=BG_INPUT, corner_radius=8,
                                   border_width=1, border_color=BG_BTN)
                row.pack(fill="x", padx=4, pady=2)
                ilbl = ctk.CTkLabel(row, text=emoji, width=44, height=44,
                                    fg_color=BG_CARD, corner_radius=8,
                                    font=("Segoe UI Emoji", 16))
                ilbl.pack(side="left", padx=(8, 2), pady=6)

                left = ctk.CTkFrame(row, fg_color="transparent")
                left.pack(side="left", fill="x", expand=True, padx=8, pady=6)
                tlbl = ctk.CTkLabel(left, text=item["title"], anchor="w",
                                    font=("Microsoft YaHei", 12, "bold"),
                                    text_color=TEXT_MAIN)
                tlbl.pack(fill="x")
                dlbl = ctk.CTkLabel(left, text=item.get("desc", ""), anchor="w",
                                    wraplength=520, justify="left",
                                    font=("Microsoft YaHei", 10),
                                    text_color=TEXT_SUB)
                dlbl.pack(fill="x")
                meta_txt = dl_txt + (("  ·  " + item["meta"]) if item.get("meta") else "")
                ctk.CTkLabel(left, text=meta_txt, anchor="w",
                             font=("Microsoft YaHei", 9),
                             text_color=TEXT_FAINT).pack(fill="x")

                ctk.CTkButton(row, text=install_text, width=76, height=28,
                              corner_radius=8, fg_color=ACCENT,
                              hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda it=item: install_cb(it)
                              ).pack(side="right", padx=8)

            out.append((tlbl, dlbl, item, ilbl))

        if status:
            status.configure(text=f"找到 {len(res)} 个{kind_hint}",
                             text_color="#3FB950")
        return out

    def _show_pack_results(self, kind, res):
        box = self._pack_online.get(kind)
        if box:
            self._stop_list_loading(box["list"])
            self._set_global_progress(frac=1.0, text="加载完成")
        if not box:
            return
        emoji = {"资源包": "🎨", "光影包": "✨", "数据包": "📦"}.get(kind, "📦")
        self._dl_render(box["list"], res,
                        install_cb=lambda it, k=kind: self._pack_install(k, it),
                        install_text="安装", emoji=emoji, status=box["status"],
                        kind_hint=kind)

    def _pack_install(self, kind, item):
        """资源包/光影包/数据包：同样弹出「版本 + 适用版本」选择窗"""
        self._mod_pick_dialog(item, kind=kind)

    def _pack_install_legacy(self, kind, item):
        box = self._pack_online.get(kind)
        dest = self._pack_dir(kind)
        if box:
            box["status"].configure(text=f"正在获取「{item['title']}」的下载链接…",
                                    text_color="#E0A800")

        def work():
            try:
                files = modsrc.files("Modrinth", item["id"])
                if not files:
                    self.mod_q.put(("pack_status", kind, "❌ 没有可下载文件", DANGER))
                    return
                f = files[0]
                out = dest / f["name"]
                self.mod_q.put(("pack_status", kind, f"下载 {f['name']}…", "#E0A800"))
                ok = fastdl.download(f["url"], out)
                if ok:
                    self.mod_q.put(("pack_status", kind,
                                    f"✅ 已安装 {f['name']}", "#3FB950"))
                    self.mod_q.put(("pack_refresh", kind, None))
                else:
                    self.mod_q.put(("pack_status", kind, "❌ 下载失败（需要代理）", DANGER))
            except Exception as e:
                self.mod_q.put(("pack_status", kind, f"❌ {e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _refresh_packs(self, kind):
        lst, info = self._pack_lists[kind]
        for w in lst.winfo_children():
            w.destroy()
        d = self._pack_dir(kind)
        files = []
        try:
            for f in sorted(d.iterdir()):
                if f.is_file() and f.suffix.lower() in (".zip", ".jar"):
                    files.append(f)
        except Exception:
            pass

        enabled = set()
        if kind == "资源包":
            try:
                opt = core.MC_DIR / "options.txt"
                if opt.exists():
                    txt = opt.read_text(encoding="utf-8", errors="replace")
                    import re
                    m = re.search(r"resourcePacks:(.+)", txt)
                    if m:
                        import json as _j
                        try:
                            enabled = {x.replace("file/", "") for x in _j.loads(m.group(1))}
                        except Exception:
                            pass
            except Exception:
                pass

        info.configure(text=f"{kind}：{len(files)} 个    |    {d}")

        if not files:
            ctk.CTkLabel(lst, text=f"还没有{kind}，点右上角「＋ 添加」",
                         font=("Microsoft YaHei", 11),
                         text_color=TEXT_FAINT).pack(pady=20)
            return

        for f in files:
            row = ctk.CTkFrame(lst, fg_color=BG_INPUT, corner_radius=8, height=36)
            row.pack(fill="x", padx=6, pady=2)
            ctk.CTkLabel(row, text=f.name, anchor="w", font=("Consolas", 10),
                         text_color=TEXT_STRONG).pack(side="left", padx=10)
            size = f.stat().st_size / 1024
            txt = f"{size:.0f} KB"
            if kind == "资源包":
                txt += "  ✅ 已启用" if f.name in enabled else "  未启用"
            ctk.CTkLabel(row, text=txt, font=("Microsoft YaHei", 9),
                         text_color=TEXT_DIM if kind != "资源包" else "#3FB950",
                         width=140, anchor="e").pack(side="right", padx=8)

            def remove(path=f, k=kind):
                if not messagebox.askyesno("删除", f"确定删除？\n{path.name}"):
                    return
                try:
                    path.unlink()
                    self._log(f"已删除{kind}：{path.name}")
                except Exception as e:
                    messagebox.showerror("删除失败", str(e))
                self._refresh_packs(k)
            ctk.CTkButton(row, text="删", width=38, height=24, corner_radius=6,
                          fg_color="transparent", hover_color="#3A1D1F",
                          text_color="#E5484D", font=("Microsoft YaHei", 10),
                          command=remove).pack(side="right", padx=2)

    def _add_pack(self, kind):
        from tkinter import filedialog
        import shutil
        d = self._pack_dir(kind)
        ps = filedialog.askopenfilenames(
            title=f"选择{kind}文件",
            filetypes=[("Zip 包", "*.zip"), ("所有文件", "*.*")])
        n = 0
        for p in ps:
            try:
                shutil.copy2(p, d / Path(p).name)
                n += 1
            except Exception as e:
                self._log(f"添加失败 {Path(p).name}: {e}")
        if n:
            self._log(f"✅ 已添加 {n} 个{kind}到 {d}")
        self._refresh_packs(kind)

    def _show_recommend(self, kind):
        """显示精选推荐（预先挑好的项目）"""
        pairs = recommend.list_for(kind)
        if not pairs:
            return

        # 决定显示到哪个列表、点安装走哪个函数
        if kind == "mod":
            lst, status = self.ms_list, self.ms_status
            install = self._mod_install
        elif kind == "plugin":
            lst, status = self.pl_list, self.pl_status
            install = self._plugin_install
        elif kind == "modpack":
            lst, status = self.mp_list, self.mp_status
            install = self._mp_install
        else:
            box = self._pack_online.get(
                {"resourcepack": "资源包", "shader": "光影包",
                 "datapack": "数据包"}[kind])
            if not box:
                return
            lst, status = box["list"], box["status"]
            install = lambda it, k=kind: self._pack_install(k, it)

        for w in lst.winfo_children():
            w.destroy()
        status.configure(text=f"正在加载{recommend.TITLES.get(kind, '推荐')}…",
                         text_color="#E0A800")

        def work():
            from concurrent.futures import ThreadPoolExecutor
            out = []

            def one(pair):
                slug, note = pair
                try:
                    info = modsrc.project_info(slug)
                    if info["title"] == slug:
                        return None
                    info["desc"] = note + "｜" + (info.get("desc") or "")
                    info["source"] = "Modrinth"
                    return info
                except Exception:
                    return None

            with ThreadPoolExecutor(max_workers=6) as ex:
                for r in ex.map(one, pairs):
                    if r:
                        out.append(r)
            self.mod_q.put(("rec_results", kind, out, status, lst, install))
        threading.Thread(target=work, daemon=True).start()

    def _show_rec_results(self, kind, items, status, lst, install):
        for w in lst.winfo_children():
            w.destroy()
        if not items:
            status.configure(text="推荐加载失败，检查网络", text_color=DANGER)
            return
        status.configure(text=f"★ {recommend.TITLES.get(kind, '推荐')}（{len(items)} 个）",
                         text_color="#3FB950")
        for item in items:
            row = ctk.CTkFrame(lst, fg_color=BG_INPUT, corner_radius=8)
            row.pack(fill="x", padx=4, pady=2)
            ilbl = ctk.CTkLabel(row, text="📦", width=44, height=44,
                                fg_color=BG_CARD, corner_radius=8,
                                font=("Segoe UI Emoji", 16))
            ilbl.pack(side="left", padx=(8, 2), pady=6)
            left = ctk.CTkFrame(row, fg_color="transparent")
            left.pack(side="left", fill="x", expand=True, padx=8, pady=6)
            ctk.CTkLabel(left, text=item["title"], anchor="w",
                         font=("Microsoft YaHei", 12, "bold"),
                         text_color=TEXT_MAIN).pack(fill="x")
            ctk.CTkLabel(left, text=item.get("desc", ""), anchor="w", wraplength=520,
                         justify="left", font=("Microsoft YaHei", 10),
                         text_color=TEXT_SUB).pack(fill="x")
            b = ctk.CTkButton(row, text="安装", width=64, height=28, corner_radius=8,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 11),
                              command=lambda it=item: install(it))
            b.pack(side="right", padx=8)
            # 图标异步补上
            try:
                url = item.get("icon") or ""
                if url:
                    def set_icon(u=url, lb=ilbl):
                        import tempfile
                        p = Path(tempfile.gettempdir()) / f"CL-ricon-{abs(hash(u)) % 100000}.png"
                        if not p.exists() and not auth_ms.download_image(u, p):
                            return
                        try:
                            from PIL import Image
                            im = Image.open(p).convert("RGBA")
                            img = ctk.CTkImage(light_image=im, dark_image=im, size=(44, 44))
                            lb.configure(image=img, text="")
                            lb._img = img
                        except Exception:
                            pass
                    threading.Thread(target=set_icon, daemon=True).start()
            except Exception:
                pass

    def _build_plugin_page(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", pady=(0, 6))
        entry = ctk.CTkEntry(top, height=30, corner_radius=8,
                             placeholder_text="搜插件（如 essentialsx / luckperms）",
                             font=("Microsoft YaHei", 11))
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: self._plugin_search(entry.get()))

        ctk.CTkButton(top, text="搜索", width=70, height=30, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=lambda: self._plugin_search(entry.get())).pack(side="left", padx=6)
        ctk.CTkButton(top, text="★ 推荐", width=76, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._show_recommend("plugin")).pack(side="left")

        r2 = ctk.CTkFrame(parent, fg_color="transparent")
        r2.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(r2, text="MC 版本", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.pl_mc = ctk.CTkComboBox(r2, values=["1.20.1"], width=110, height=28,
                                     corner_radius=8, fg_color=BG_BTN,
                                     border_width=0, button_color=BG_BTN_HOVER,
                                     font=("Microsoft YaHei", 10),
                                     dropdown_font=("Microsoft YaHei", 10),
                                     state="readonly")
        self.pl_mc.pack(side="left", padx=(4, 12))
        ctk.CTkLabel(r2, text="装到服务器", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.pl_target = ctk.CTkOptionMenu(r2, values=["（还没有服务器）"], width=200,
                                           height=28, corner_radius=8,
                                           fg_color=BG_BTN, button_color=BG_BTN_HOVER,
                                           font=("Microsoft YaHei", 10))
        self.pl_target.pack(side="left", padx=4)
        tip(self.pl_target, "插件只能装到服务器\n会放进 servers/<名字>/plugins")
        ctk.CTkButton(r2, text="刷新", width=64, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._refresh_plugin_targets).pack(side="left", padx=4)

        self.pl_status = ctk.CTkLabel(parent,
                                      text="插件只能装到服务器，不会装进客户端",
                                      anchor="w", font=("Microsoft YaHei", 10),
                                      text_color=TEXT_DIM)
        self.pl_status.pack(fill="x", pady=(0, 4))

        self.pl_list = ctk.CTkScrollableFrame(parent, fg_color=BG_CARD, corner_radius=12)
        self.pl_list.pack(fill="both", expand=True)
        self._pl_rows = []
        self._refresh_plugin_targets()

    def _refresh_plugin_targets(self):
        vals = []
        try:
            if srv.SERVER_DIR.exists():
                for d in sorted(srv.SERVER_DIR.iterdir()):
                    if d.is_dir():
                        vals.append(f"服务器 {d.name}")
        except Exception:
            pass
        if not vals:
            vals = ["（还没有服务器）"]
        self.pl_target.configure(values=vals)
        self.pl_target.set(vals[0])
        # MC 版本下拉
        mcs = []
        try:
            for v in getattr(self, "_all_vers", []) or []:
                if v["category"] == "原版（正式版）":
                    mcs.append(v["id"])
        except Exception:
            pass
        if not mcs:
            mcs = [self.cfg.get("version", "1.20.1")]
        self.pl_mc.configure(values=mcs[:60])
        self.pl_mc.set(mcs[0])

    def _plugin_search(self, query):
        try:
            self._list_loading(self.pl_list)
        except Exception:
            pass
        query = (query or "").strip()
        if not query:
            self.pl_status.configure(text="先输入插件名", text_color="#E0A800")
            return
        q_en = query
        if translate.has_chinese(query):
            self.pl_status.configure(text=f"正在翻译「{query}」…", text_color="#E0A800")
            self.update_idletasks()
            try:
                q_en = translate.to_english(query)
            except Exception:
                pass
        self.pl_status.configure(text=f"正在搜索「{q_en}」…", text_color="#E0A800")
        for w in self.pl_list.winfo_children():
            w.destroy()

        def work():
            try:
                res = modsrc.search("Modrinth", q_en, project_type="plugin")
                self.mod_q.put(("pl_results", res))
            except Exception as e:
                self.mod_q.put(("pl_status", f"❌ 搜索失败：{e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _show_plugin_results(self, res):
        self._stop_list_loading(self.pl_list)
        self._set_global_progress(frac=1.0, text="加载完成")
        rows = self._dl_render(self.pl_list, res,
                               install_cb=self._plugin_install,
                               install_text="装到服务器", emoji="🔌",
                               status=self.pl_status, kind_hint="插件（只能装到服务器）")
        self._pl_rows = [(it, il) for (_t, _d, it, il) in rows]

    def _plugin_install(self, item):
        """插件安装：打开与模组相同的版本选择窗（版本 + 平台 + 前置）"""
        target = self.pl_target.get()
        if not target.startswith("服务器 "):
            self.pl_status.configure(text="❌ 没有可用的服务器，先在开服页创建一个",
                                     text_color=DANGER)
            return
        self._mod_pick_dialog(item, kind="plugin")

    def _plugin_install_legacy(self, item):
        target = self.pl_target.get()
        if not target.startswith("服务器 "):
            self.pl_status.configure(text="❌ 没有可用的服务器，先在开服页创建一个",
                                     text_color=DANGER)
            return
        srv_name = target[len("服务器 "):]
        dest = srv.SERVER_DIR / srv_name / "plugins"
        mc = self.pl_mc.get().strip()
        self.pl_status.configure(text=f"正在获取「{item['title']}」…", text_color="#E0A800")

        def work():
            try:
                files = modsrc.files("Modrinth", item["id"], mc, "")
                if not files:
                    self.mod_q.put(("pl_status", "❌ 没有兼容文件", DANGER))
                    return
                f = files[0]
                dest.mkdir(parents=True, exist_ok=True)
                self.mod_q.put(("pl_status", f"下载 {f['name']} → {target}", "#E0A800"))
                ok = fastdl.download(f["url"], dest / f["name"])
                if ok:
                    self.mod_q.put(("pl_status",
                                    f"✅ {f['name']} 已装到 {target}/plugins", "#3FB950"))
                else:
                    self.mod_q.put(("pl_status", f"❌ {f['name']} 下载失败（需要代理）", DANGER))
            except Exception as e:
                self.mod_q.put(("pl_status", f"❌ {e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _build_modpack_page(self, parent):
        top = ctk.CTkFrame(parent, fg_color="transparent")
        top.pack(fill="x", pady=(0, 6))
        entry = ctk.CTkEntry(top, height=30, corner_radius=8,
                             placeholder_text="搜整合包（英文更准，如 fabulously optimized）",
                             font=("Microsoft YaHei", 11))
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: self._mp_search(entry.get()))

        ctk.CTkButton(top, text="搜索", width=70, height=30, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=lambda: self._mp_search(entry.get())).pack(side="left", padx=6)
        ctk.CTkButton(top, text="★ 推荐", width=76, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._show_recommend("modpack")).pack(side="left")
        ctk.CTkButton(top, text="导入本地", width=90, height=30, corner_radius=8,
                      fg_color="#8A5CF6", hover_color="#7C4DFF",
                      font=("Microsoft YaHei", 10, "bold"),
                      command=self._mp_import_local).pack(side="left", padx=6)

        # 分类栏
        cat_row = ctk.CTkFrame(parent, fg_color="transparent")
        cat_row.pack(fill="x", pady=(0, 4))
        ctk.CTkLabel(cat_row, text="分类", anchor="w",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(side="left", padx=(0, 6))
        self._mp_cat = ctk.CTkSegmentedButton(
            cat_row, values=["全部", "科技", "冒险", "魔法", "优化", "轻量"],
            height=28, font=("Microsoft YaHei", 10),
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER,
            command=lambda v: self._mp_store(category=v, query=""))
        self._mp_cat.set("全部")
        self._mp_cat.pack(side="left", fill="x", expand=True)

        self.mp_status = ctk.CTkLabel(parent, text="整合包 = 加载器 + 一堆模组 + 配置，一键装好",
                                      anchor="w", font=("Microsoft YaHei", 10),
                                      text_color=TEXT_DIM)
        self.mp_status.pack(fill="x", pady=(0, 4))

        self.mp_list = ctk.CTkScrollableFrame(parent, fg_color=BG_CARD, corner_radius=12)
        self.mp_list.pack(fill="both", expand=True)
        self._mp_rows = []
        self._mp_busy = False
        # 确保队列消费循环已启动（否则整合包商店只显示"加载中"）
        self._ensure_mod_drain()
        # 首次进入自动加载热门整合包
        self.after(400, lambda: self._mp_store(category="全部", query=""))

    def _mp_import_local(self):
        """导入本地整合包（.mrpack / .zip）"""
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="选择整合包文件",
            filetypes=[("整合包", "*.mrpack *.zip"), ("所有文件", "*.*")])
        if not path:
            return
        src = Path(path)
        name = src.stem.replace(" ", "-")[:40]
        self.mp_status.configure(text=f"正在解析 {src.name} …", text_color="#E0A800")
        self._log(f"开始导入本地整合包：{src}")

        def work():
            try:
                import zipfile
                import json as _json
                import shutil
                import modpack as mp

                if mp.is_mrpack(src):
                    info = mp.parse(src)
                    mc = info.get("mc") or ""
                    loader = (info.get("loader") or "").replace("-", "")
                    self.mod_q.put(("mp_status",
                                    f"是 .mrpack：{mc} / {loader}，开始安装…", "#E0A800"))
                    self._install_mrpack(src, name)
                    return

                with zipfile.ZipFile(src) as zf:
                    names = zf.namelist()
                    if "manifest.json" in names:
                        man = _json.loads(zf.read("manifest.json").decode("utf-8", "replace"))
                        mc = (man.get("minecraft") or {}).get("version", "?")
                        mods = len((man.get("files") or []))
                        self.mod_q.put(("mp_status",
                                        f"CurseForge 整合包：MC {mc}，{mods} 个模组", "#3FB950"))
                        self.mod_q.put(("mp_status",
                                        "CF 包需联网按清单下载，暂不自动装；"
                                        "可解压后把 mods 拖进模组页", "#E0A800"))
                        return

                dest = Path(core.MC_DIR) / "versions" / name
                if dest.exists():
                    self.mod_q.put(("mp_status", f"❌ 版本目录已存在：{name}", DANGER))
                    return
                dest.mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(src) as zf:
                    tops = {n.split("/")[0] for n in names if "/" in n}
                    strip = len(tops) == 1
                    for n in names:
                        if n.endswith("/"):
                            continue
                        rel = n.split("/", 1)[1] if strip and "/" in n else n
                        target = dest / rel
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with zf.open(n) as fp, open(target, "wb") as out:
                            shutil.copyfileobj(fp, out)
                self.mod_q.put(("mp_status", f"✅ 已导入为版本「{name}」", "#3FB950"))
                self.mod_q.put(("mp_status", "去「启动」页左侧选择它即可启动", TEXT_DIM))
                self.q.put(f"本地整合包已导入：{name}")
            except Exception as e:
                import traceback
                self.mod_q.put(("mp_status", f"❌ 导入失败：{e}", DANGER))
                self.q.put("导入失败：" + str(traceback.format_exc().splitlines()[-1]))

        threading.Thread(target=work, daemon=True).start()

    MP_CATS = {"科技": "technology", "冒险": "adventure", "魔法": "magic",
               "优化": "optimization", "轻量": "lightweight"}

    def _mp_store(self, category="全部", query=""):
        """整合包商店：按分类/搜索词加载（按下载量排序）"""
        cat = self.MP_CATS.get(category or "全部")
        label = category or "全部"
        try:
            self.mp_status.configure(text=f"正在加载「{label}」整合包…", text_color="#E0A800")
        except Exception:
            return
        try:
            self._list_loading(self.mp_list)
        except Exception:
            pass
        self._ensure_mod_drain()

        def work():
            try:
                res = modsrc.search("Modrinth", query or "",
                                    project_type="modpack", limit=30,
                                    categories=[cat] if cat else None,
                                    index="downloads")
                res.sort(key=lambda x: x.get("downloads", 0), reverse=True)
                self._annotate_items(res)
                for r in res:
                    if not r.get("meta"):
                        r["meta"] = "整合包 · 加载器见详情"
                self.mod_q.put(("mp_results", res))
            except Exception as e:
                self.mod_q.put(("mp_status", f"❌ 加载失败：{e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _mp_search(self, query):
        query = (query or "").strip()
        if not query:
            self.mp_status.configure(text="先输入整合包名字", text_color="#E0A800")
            return
        q_en = query
        if translate.has_chinese(query):
            self.mp_status.configure(text=f"正在翻译「{query}」…", text_color="#E0A800")
            self.update_idletasks()
            try:
                q_en = translate.to_english(query)
            except Exception:
                pass
        self.mp_status.configure(text=f"正在搜索「{q_en}」…", text_color="#E0A800")
        for w in self.mp_list.winfo_children():
            w.destroy()

        def work():
            try:
                res = modsrc.search("Modrinth", q_en, project_type="modpack")
                self.mod_q.put(("mp_results", res))
            except Exception as e:
                self.mod_q.put(("mp_status", f"❌ 搜索失败：{e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _show_mp_results(self, res):
        self._stop_list_loading(self.mp_list)
        self._set_global_progress(frac=1.0, text="加载完成")
        rows = self._dl_render(self.mp_list, res,
                               install_cb=self._mp_install,
                               install_text="一键安装", emoji="📦",
                               status=self.mp_status, kind_hint="整合包")
        self._mp_rows = rows
        self._start_mod_icons(rows, tag="mpicon")

    def _install_mrpack(self, src, name):
        """安装本地 .mrpack（导入本地整合包时调用）"""
        def work():
            try:
                info = modpack.parse(Path(src))
                self.mod_q.put(("mp_status",
                                f"包「{info['name']}」｜MC {info['mc']}｜{info['loader']} {info['loader_ver']}",
                                TEXT_SUB))
                self._set_global_progress(text=f"安装整合包「{info['name']}」")
                pack_dir_name = "".join(c for c in info["name"] if c not in '\\/:*?"<>|')[:40]
                if info["loader"] in ("Fabric", "Quilt"):
                    vid = loaders.install_fabric_like(
                        info["loader"], info["mc"], info["loader_ver"], core.MC_DIR,
                        log=lambda m: self.mod_q.put(("mp_log", m)), progress=None)
                elif info["loader"] in ("Forge", "NeoForge"):
                    java = loaders.find_java(core.MC_DIR)
                    vid = loaders.install_forge_like(
                        info["loader"], info["mc"], info["loader_ver"], core.MC_DIR, java,
                        log=lambda m: self.mod_q.put(("mp_log", m)))
                else:
                    vid = info["mc"]
                vdir = core.MC_DIR / "versions" / vid
                mods_dir = vdir / "mods"
                mods_dir.mkdir(parents=True, exist_ok=True)
                total = len([f for f in info["files"] if Path(f["path"]).name.endswith((".jar", ".zip"))])
                done = 0
                for f2 in info["files"]:
                    nm = Path(f2["path"]).name
                    if not nm.endswith((".jar", ".zip")):
                        continue
                    done += 1
                    self.mod_q.put(("mp_status", f"下载模组 {done}/{total}：{nm}", "#E0A800"))
                    fastdl.download(f2["url"], mods_dir / nm)
                    if total:
                        self._set_global_progress(frac=done / total,
                                                  text=f"整合包容模组 {done}/{total}")
                n = modpack.extract_overrides(Path(src), vdir)
                self.mod_q.put(("mp_status",
                                f"✅ 整合包「{info['name']}」安装完成（{n} 个配置文件）", "#3FB950"))
                self._set_global_progress(frac=1.0, text="整合包安装完成")
                self.mod_q.put(("mp_refresh", vid))
            except Exception as e:
                self.mod_q.put(("mp_status", f"❌ {e}", DANGER))
                self._set_global_progress(frac=1.0, text="整合包安装失败")
        threading.Thread(target=work, daemon=True).start()

    def _mp_install(self, item):
        if self._mp_busy:
            messagebox.showinfo("正在安装", "上一个整合包还在安装中，请稍等")
            return
        self._mp_busy = True
        self.mp_status.configure(text=f"正在下载整合包「{item['title']}」…", text_color="#E0A800")

        def work():
            try:
                files = modsrc.files("Modrinth", item["id"])
                if not files:
                    self.mod_q.put(("mp_status", "❌ 没有可下载文件", DANGER))
                    self.mod_q.put(("mp_done", None))
                    return
                f = files[0]
                tmp = Path(tempfile.gettempdir()) / f["name"]
                self.mod_q.put(("mp_status", f"下载 {f['name']}…", "#E0A800"))
                if not modpack.download(f["url"], tmp,
                                        progress=lambda d, t: (
                                            self.mod_q.put(("mp_prog", d / t if t else 0)),
                                            self._set_global_progress(
                                                frac=(d / t if t else 0),
                                                text=f"整合包 {f['name']}",
                                                done=d, total=t))):
                    self.mod_q.put(("mp_status", "❌ 整合包下载失败（需要代理）", DANGER))
                    self.mod_q.put(("mp_done", None))
                    return

                self.mod_q.put(("mp_status", "解析整合包…", "#E0A800"))
                info = modpack.parse(tmp)
                self.mod_q.put(("mp_status",
                                f"包「{info['name']}」｜MC {info['mc']}｜{info['loader']} {info['loader_ver']}"
                                f"｜{len(info['files'])} 个文件", TEXT_SUB))

                # 1. 安全名
                pack_dir_name = "".join(c for c in info["name"] if c not in '\\/:*?"<>|')[:40]
                self.mod_q.put(("mp_status", f"安装加载器 {info['loader']}…", "#E0A800"))
                if info["loader"] in ("Fabric", "Quilt"):
                    vid = loaders.install_fabric_like(
                        info["loader"], info["mc"], info["loader_ver"], core.MC_DIR,
                        log=lambda m: self.mod_q.put(("mp_log", m)),
                        progress=None)
                elif info["loader"] in ("Forge", "NeoForge"):
                    java = loaders.find_java(core.MC_DIR)
                    vid = loaders.install_forge_like(
                        info["loader"], info["mc"], info["loader_ver"], core.MC_DIR, java,
                        log=lambda m: self.mod_q.put(("mp_log", m)))
                else:
                    vid = info["mc"]

                # 2. 下载模组到版本目录
                vdir = core.MC_DIR / "versions" / vid
                vdir.mkdir(parents=True, exist_ok=True)
                mods_dir = vdir / "mods"
                mods_dir.mkdir(exist_ok=True)
                total = len(info["files"])
                for i, f2 in enumerate(info["files"], 1):
                    name = Path(f2["path"]).name
                    if not name.endswith((".jar", ".zip")):
                        continue
                    self.mod_q.put(("mp_status",
                                    f"下载模组 {i}/{total}：{name}", "#E0A800"))
                    fastdl.download(f2["url"], mods_dir / name)
                    self.mod_q.put(("mp_prog", i / total))
                    self._set_global_progress(frac=i / total,
                                              text=f"整合包容模组 {i}/{total}")

                # 3. 解压覆盖文件
                self.mod_q.put(("mp_status", "解压配置覆盖文件…", "#E0A800"))
                n = modpack.extract_overrides(tmp, vdir)
                self.mod_q.put(("mp_status",
                                f"✅ 整合包「{info['name']}」安装完成（{n} 个配置文件）", "#3FB950"))
                self._set_global_progress(frac=1.0, text=f"整合包「{info['name']}」安装完成")
                self.mod_q.put(("mp_refresh", vid))
            except Exception as e:
                self.mod_q.put(("mp_status", f"❌ {e}", DANGER))
            finally:
                self.mod_q.put(("mp_done", None))
        threading.Thread(target=work, daemon=True).start()

    def _build_room_tab(self):
        # 外层用普通 Frame：分页自己撑开，避免"只显示一半"
        outer = ctk.CTkFrame(self.tab_room, fg_color="transparent")
        outer.pack(fill="both", expand=True, padx=6, pady=4)
        p = outer

        # ---- 正版验证 ----
        card0 = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        card0.pack(fill="x", padx=8, pady=(4, 8))
        row0 = ctk.CTkFrame(card0, fg_color="transparent")
        row0.pack(fill="x", padx=16, pady=(12, 12))
        ctk.CTkLabel(row0, text="正版验证", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(side="left")
        self.rm_verify_lbl = ctk.CTkLabel(row0, text="未验证", anchor="w",
                                          font=("Microsoft YaHei", 11),
                                          text_color=TEXT_DIM)
        self.rm_verify_lbl.pack(side="left", padx=10)
        ctk.CTkButton(row0, text="验证我的正版账号", width=150, height=30,
                      corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=self._verify_official).pack(side="right")
        tip(row0.winfo_children()[-1], "调用 Mojang 官方接口验证你的账号\n"
                                        "会显示正版名字和 UUID\n"
                                        "离线模式无法通过验证")

        # ===== 三个联机方案分页 =====
        room_tabs = ctk.CTkTabview(p, fg_color="transparent",
                                   segmented_button_selected_color=ACCENT,
                                   segmented_button_fg_color=BG_CARD,
                                   segmented_button_unselected_color=BG_CARD)
        room_tabs.pack(fill="both", expand=True, pady=(2, 4))
        tab_tc = room_tabs.add("陶瓦联机")
        tab_rsl = room_tabs.add("红石联机")
        tab_direct = room_tabs.add("直连房间")

        def _scrolled(parent):
            f = ctk.CTkScrollableFrame(parent, fg_color="transparent")
            f.pack(fill="both", expand=True)
            return f

        _p_tc = _scrolled(tab_tc)
        _p_rsl = _scrolled(tab_rsl)
        _p_direct = _scrolled(tab_direct)
        p = _p_tc

        # ---- 陶瓦联机（推荐）----
        tc_card = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        tc_card.pack(fill="x", padx=8, pady=(4, 8))
        tc_head = ctk.CTkFrame(tc_card, fg_color="transparent")
        tc_head.pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(tc_head, text="陶瓦联机（推荐）", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(side="left")
        ctk.CTkLabel(tc_head, text="P2P 直连 · 延迟低 · 无需配置端口",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color="#3FB950").pack(side="left", padx=8)

        ctk.CTkLabel(tc_card, anchor="w", justify="left", wraplength=780,
                     text="房间码联机：房主在游戏里「对局域网开放」，然后点创建房间；"
                          "其他人输入房间码加入，多人游戏列表里会直接出现服务器。",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        self.tc_status = ctk.CTkLabel(tc_card, text="未启动", anchor="w",
                                      font=("Microsoft YaHei", 11),
                                      text_color=TEXT_SUB)
        self.tc_status.pack(fill="x", padx=16)
        self.tc_room = ctk.CTkLabel(tc_card, text="", anchor="w",
                                    font=("Consolas", 12, "bold"),
                                    text_color=ACCENT)
        self.tc_room.pack(fill="x", padx=16)
        self.tc_members = ctk.CTkLabel(tc_card, text="", anchor="w",
                                       font=("Microsoft YaHei", 9),
                                       text_color=TEXT_DIM)
        self.tc_members.pack(fill="x", padx=16, pady=(0, 4))

        tc_row = ctk.CTkFrame(tc_card, fg_color="transparent")
        tc_row.pack(fill="x", padx=16, pady=(0, 6))
        ctk.CTkButton(tc_row, text="创建房间", width=100, height=30, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=self._tc_create).pack(side="left")
        self.tc_input = ctk.CTkEntry(tc_row, width=250, height=30,
                                     placeholder_text="房间码，如 U/XXXX-XXXX-XXXX-XXXX")
        self.tc_input.pack(side="left", padx=8)
        ctk.CTkButton(tc_row, text="加入", width=70, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=self._tc_join).pack(side="left")
        ctk.CTkButton(tc_row, text="复制房间码", width=96, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._tc_copy).pack(side="left", padx=6)

        tc_row2 = ctk.CTkFrame(tc_card, fg_color="transparent")
        tc_row2.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(tc_row2, text="返回待机", width=90, height=26, corner_radius=6,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._tc_reset).pack(side="left")
        ctk.CTkButton(tc_row2, text="退出陶瓦", width=90, height=26, corner_radius=6,
                      fg_color=BG_BTN, hover_color="#3A1D1F", text_color=DANGER,
                      font=("Microsoft YaHei", 10),
                      command=self._tc_stop).pack(side="left", padx=8)

        p = _p_rsl

        # ---- 红石联机（模组）----
        rsl_card = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        rsl_card.pack(fill="x", padx=8, pady=(4, 8))
        rsl_head = ctk.CTkFrame(rsl_card, fg_color="transparent")
        rsl_head.pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(rsl_head, text="红石联机", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(side="left")
        ctk.CTkLabel(rsl_head, text="作者 hongshi · 一键开连 · 无需配置",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color="#3FB950").pack(side="left", padx=8)
        ctk.CTkButton(rsl_head, text="爱发电主页", width=96, height=24,
                      corner_radius=6, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 9),
                      command=lambda: self._open_url(
                          "https://www.ifdian.net/a/RedstoneOnline")
                      ).pack(side="right")

        ctk.CTkLabel(rsl_card, anchor="w", justify="left", wraplength=780,
                     text="专为 Minecraft Java 版开发的联机模组：无需端口转发、无需公网 IP，"
                          "正版离线都能连。\n用法：装好后进游戏 → ESC →「对局域网开放」→ 自动创建隧道 → "
                          "复制地址发朋友。\n⚠️ 作者已于 7 月停止更新，联机服务端接口（shithub.site）现已不可用；"
                          "目前仅 1.20.1 + Fabric 有文件，建议优先用上面的「陶瓦联机」。",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        self.rsl_status = ctk.CTkLabel(rsl_card, text="未安装", anchor="w",
                                       font=("Microsoft YaHei", 11),
                                       text_color=TEXT_SUB)
        self.rsl_status.pack(fill="x", padx=16, pady=(0, 6))

        rsl_row = ctk.CTkFrame(rsl_card, fg_color="transparent")
        rsl_row.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(rsl_row, text="一键安装红石联机", width=150, height=30,
                      corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=self._rsl_install).pack(side="left")
        ctk.CTkButton(rsl_row, text="打开模组页面", width=120, height=30,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._open_url(
                          "https://modrinth.com/mod/redstoneonline")
                      ).pack(side="left", padx=8)

        # ---- 红石联机（雷石东联机器）----
        rl_card = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        rl_card.pack(fill="x", padx=8, pady=(4, 8))
        rl_head = ctk.CTkFrame(rl_card, fg_color="transparent")
        rl_head.pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(rl_head, text="红石联机（雷石东联机器）", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(side="left")
        ctk.CTkLabel(rl_head, text="红石皮肤站出品 · P2P 直连", anchor="w",
                     font=("Microsoft YaHei", 10),
                     text_color="#3FB950").pack(side="left", padx=8)

        ctk.CTkLabel(rl_card, anchor="w", justify="left", wraplength=780,
                     text="独立的小工具（不是模组）：房主填 localhost:端口 → 启动联机 → "
                          "把「设备代码 + 连接密码」发给朋友；朋友填代码加入即可。\n"
                          "官方下载页需要自己点进去下载（我们这边下载域名连不上）。",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        self.rl_status = ctk.CTkLabel(rl_card, text="未指定程序", anchor="w",
                                      font=("Microsoft YaHei", 11),
                                      text_color=TEXT_SUB)
        self.rl_status.pack(fill="x", padx=16, pady=(0, 6))
        try:
            if self.cfg.get("redstone_link_exe"):
                self.rl_status.configure(text=f"已指定：{Path(self.cfg['redstone_link_exe']).name}",
                                         text_color="#3FB950")
        except Exception:
            pass

        rl_row = ctk.CTkFrame(rl_card, fg_color="transparent")
        rl_row.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkButton(rl_row, text="打开官方下载页", width=140, height=30,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._open_url("https://mcskin.cn")
                      ).pack(side="left")
        ctk.CTkButton(rl_row, text="选择已下载的程序", width=150, height=30,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._rsl_tool_pick).pack(side="left", padx=8)
        ctk.CTkButton(rl_row, text="启动红石联机", width=120, height=30,
                      corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=self._rsl_tool_launch).pack(side="left")

        p = _p_direct

        # ---- 创建房间 ----
        card1 = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        card1.pack(fill="x", padx=8, pady=(4, 8))
        ctk.CTkLabel(card1, text="创建房间（我当房主）", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(card1,
                     text="先在游戏里「对局域网开放」或开好服务器，再点下面创建\n"
                          "会自动打穿内网，生成一个房间号给朋友",
                     anchor="w", justify="left", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 8))

        row1 = ctk.CTkFrame(card1, fg_color="transparent")
        row1.pack(fill="x", padx=16, pady=(0, 8))
        ctk.CTkLabel(row1, text="本地端口", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.rm_port = ctk.CTkEntry(row1, width=90, height=30, corner_radius=8,
                                    font=("Consolas", 11))
        self.rm_port.pack(side="left", padx=6)
        self.rm_port.insert(0, "25565")
        tip(self.rm_port, "服务器的端口，默认 25565\n"
                          "如果是「对局域网开放」，看游戏聊天栏里显示的端口")

        self.rm_btn = ctk.CTkButton(row1, text="创建房间", width=110, height=30,
                                    corner_radius=8, fg_color=ACCENT,
                                    hover_color=ACCENT_HOVER,
                                    font=("Microsoft YaHei", 11, "bold"),
                                    command=self._room_create)
        self.rm_btn.pack(side="left", padx=6)

        self.rm_code_lbl = ctk.CTkLabel(card1, text="房间号：—", anchor="w",
                                        font=("Consolas", 26, "bold"),
                                        text_color=ACCENT)
        self.rm_code_lbl.pack(fill="x", padx=16, pady=(4, 0))
        self.rm_addr_lbl = ctk.CTkLabel(card1, text="公网地址：—", anchor="w",
                                        font=("Consolas", 12),
                                        text_color=TEXT_SUB)
        self.rm_addr_lbl.pack(fill="x", padx=16, pady=(2, 6))

        self.rm_qr = ctk.CTkLabel(card1, text="", width=150, height=150,
                                  fg_color="transparent", corner_radius=8)
        self._qr_hint = ctk.CTkLabel(card1, text="", anchor="w",
                                     font=("Microsoft YaHei", 9), text_color=TEXT_DIM)
        ctk.CTkLabel(card1, text="手机扫这个码就能拿到地址", anchor="w",
                     font=("Microsoft YaHei", 9), text_color=TEXT_DIM).pack(
            fill="x", padx=16, pady=(0, 6))

        brow = ctk.CTkFrame(card1, fg_color="transparent")
        brow.pack(fill="x", padx=16, pady=(0, 14))
        self.rm_copy_btn = ctk.CTkButton(brow, text="复制地址", width=96, height=28,
                                         corner_radius=8, fg_color=BG_BTN,
                                         hover_color=BG_BTN_HOVER,
                                         font=("Microsoft YaHei", 10),
                                         command=self._room_copy_addr)
        self.rm_copy_btn.pack(side="left")
        self.rm_stop_btn = ctk.CTkButton(brow, text="关闭房间", width=96, height=28,
                                         corner_radius=8, fg_color=BG_BTN,
                                         hover_color="#3A1D1F", text_color=DANGER,
                                         font=("Microsoft YaHei", 10),
                                         command=self._room_close)
        self.rm_stop_btn.pack(side="left", padx=8)

        # ---- 加入房间 ----
        card2 = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        card2.pack(fill="x", padx=8, pady=(0, 8))
        ctk.CTkLabel(card2, text="加入房间（我当玩家）", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(card2, text="输入朋友给你的 6 位房间号",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 8))

        row2 = ctk.CTkFrame(card2, fg_color="transparent")
        row2.pack(fill="x", padx=16, pady=(0, 8))
        self.rm_input = ctk.CTkEntry(row2, width=160, height=34, corner_radius=8,
                                     placeholder_text="房间号",
                                     font=("Consolas", 15))
        self.rm_input.pack(side="left")
        self.rm_input.bind("<Return>", lambda e: self._room_join())
        ctk.CTkButton(row2, text="加入", width=90, height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=self._room_join).pack(side="left", padx=8)

        self.rm_join_lbl = ctk.CTkLabel(card2, text="", anchor="w",
                                        font=("Microsoft YaHei", 11),
                                        text_color=TEXT_SUB)
        self.rm_join_lbl.pack(fill="x", padx=16, pady=(0, 6))

        jrow = ctk.CTkFrame(card2, fg_color="transparent")
        jrow.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(jrow, text="复制连接地址", width=120, height=28,
                      corner_radius=8, fg_color=BG_BTN,
                      hover_color=BG_BTN_HOVER, font=("Microsoft YaHei", 10),
                      command=self._room_copy_join).pack(side="left")
        ctk.CTkButton(jrow, text="退出房间", width=96, height=28,
                      corner_radius=8, fg_color=BG_BTN,
                      hover_color="#3A1D1F", text_color=DANGER,
                      font=("Microsoft YaHei", 10),
                      command=self._room_leave).pack(side="left", padx=8)

        # ---- 说明 ----
        note = ctk.CTkLabel(
            p, anchor="w", justify="left", wraplength=820,
            font=("Microsoft YaHei", 10), text_color=TEXT_DIM,
            text=("说明：\n"
                  "· 房主不用路由器设置，自动穿透（走 bore.pub 免费中继）\n"
                  "· 房间号 10 分钟内有效，房主保持启动器开着就行\n"
                  "· 玩家拿到地址后，在游戏里「多人游戏 → 直接连接」粘贴\n"
                  "· 同一 WiFi 下不用开房间，直接用局域网地址更快"))
        note.pack(fill="x", padx=12, pady=(0, 8))

        self._room_tunnel = None
        self._room_code = ""
        self._room_addr = ""
        self._room_join_addr = ""
        self._room_beat = None

    def _verify_official(self):
        """调用 Mojang 接口验证当前账号是否正版"""
        acc = core.load_account() or {}
        if not acc or not acc.get("access_token"):
            self.rm_verify_lbl.configure(text="❌ 没有登录账号（离线模式无法验证）",
                                         text_color=DANGER)
            return
        self.rm_verify_lbl.configure(text="验证中…", text_color="#E0A800")

        def work():
            try:
                prof = auth_ms.get_profile_full(acc.get("access_token"))
                name = prof.get("name")
                uid = prof.get("id") or ""
                if name:
                    self._ui(lambda: self.rm_verify_lbl.configure(
                        text=f"✅ 正版有效：{name}（{uid[:8]}…）", text_color="#3FB950"))
                    self.q.put(f"正版验证通过：{name} / {uid}")
                else:
                    self._ui(lambda: self.rm_verify_lbl.configure(
                        text="❌ 账号无效（token 可能过期，请重新登录）", text_color=DANGER))
            except Exception as e:
                msg = str(e)
                if "401" in msg or "403" in msg:
                    self._ui(lambda: self.rm_verify_lbl.configure(
                        text="❌ 验证失败：token 已过期，请点「登录」重新授权",
                        text_color=DANGER))
                else:
                    self._ui(lambda: self.rm_verify_lbl.configure(
                        text=f"❌ 验证失败：{msg[:40]}", text_color=DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _tc_ensure(self):
        """确保陶瓦进程在跑，返回 Terracotta 实例"""
        try:
            import terracotta as tc
        except Exception as e:
            self.tc_status.configure(text=f"模块加载失败：{e}", text_color=DANGER)
            return None
        if not hasattr(self, "_tc") or self._tc is None:
            self._tc = tc.Terracotta(log=lambda m: self._ui(lambda mm=m: self._log(mm)))
        try:
            self._tc.start()
        except Exception as e:
            msg = str(e)
            if "下载" in msg or "获取" in msg:
                messagebox.showwarning("陶瓦联机", msg + "\n\n需要联网下载一次（约 9MB）。")
            else:
                messagebox.showerror("陶瓦联机启动失败", msg)
            self.tc_status.configure(text=f"启动失败：{msg[:40]}", text_color=DANGER)
            return None
        if not getattr(self, "_tc_polling", False):
            self._tc_polling = True
            threading.Thread(target=self._tc_poll_loop, daemon=True).start()
        return self._tc

    def _tc_poll_loop(self):
        """每 1 秒查一次状态，更新界面"""
        import terracotta as tc
        last_index = -1
        fail = 0
        while getattr(self, "_tc_polling", False):
            try:
                st = self._tc.state()
                fail = 0
                idx = int(st.get("index", -1))
                if idx != last_index:
                    last_index = idx
                    txt = tc.describe(st)
                    color = TEXT_SUB
                    if st.get("state") == "host-ok":
                        color = "#3FB950"
                    elif st.get("state") == "guest-ok":
                        color = "#3FB950"
                    elif st.get("state") == "exception":
                        color = DANGER
                    room = st.get("room") or ""
                    profs = st.get("profiles") or []
                    members = "、".join(p.get("name") or "?" for p in profs)
                    self._ui(lambda: self.tc_status.configure(text=txt, text_color=color))
                    self._ui(lambda: self.tc_room.configure(text=room))
                    self._ui(lambda: self.tc_members.configure(
                        text=("成员：" + members) if members else ""))
            except Exception:
                fail += 1
                if fail >= 5:
                    self._tc_polling = False
                    self._ui(lambda: self.tc_status.configure(
                        text="陶瓦联机已退出", text_color=TEXT_DIM))
                    break
            time.sleep(1.0)

    def _tc_player_name(self):
        try:
            acc = core.load_account("msa")
            if acc and core.account_valid(acc):
                return acc.get("name", "")[:16]
        except Exception:
            pass
        return (self.cfg.get("player") or "Player")[:16]

    def _rsl_tool_pick(self):
        """选择用户自己下载好的红石联机程序"""
        from tkinter import filedialog
        p = filedialog.askopenfilename(
            title="选择红石联机程序（redstone-link*.exe）",
            filetypes=[("程序", "*.exe"), ("所有文件", "*.*")])
        if not p:
            return
        self.cfg["redstone_link_exe"] = p
        save_cfg(self.cfg)
        self.rl_status.configure(text=f"已指定：{Path(p).name}", text_color="#3FB950")
        self._log(f"红石联机程序：{p}")

    def _rsl_tool_launch(self):
        """启动红石联机（外部程序）"""
        p = self.cfg.get("redstone_link_exe") or ""
        if not p or not Path(p).exists():
            messagebox.showinfo(
                "还没指定程序",
                "先点「打开官方下载页」下载红石联机，\n"
                "下载后点「选择已下载的程序」指定它的 exe。")
            return
        try:
            import subprocess
            subprocess.Popen([p], cwd=str(Path(p).parent),
                             creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
            self._log(f"已启动红石联机：{p}")
            self.rl_status.configure(text="已启动红石联机", text_color="#3FB950")
        except Exception as e:
            messagebox.showerror("启动失败", str(e))

    def _rsl_install(self):
        """下载红石联机模组到当前版本的 mods 目录"""
        import modsrc
        try:
            ver = getattr(self, "selected", "") or ""
            if not ver:
                messagebox.showinfo("先选版本", "请先在左侧选一个游戏版本。")
                return
            vdir = Path(core.MC_DIR) / "versions" / ver
            try:
                import loaders
                info = loaders.detect_loader(vdir)
                mc = info.get("mc") or ""
                loader = (info.get("loader") or "").lower()
            except Exception:
                mc, loader = "", ""
            if not loader or loader in ("vanilla", "原版", "optifine"):
                messagebox.showwarning(
                    "需要模组加载器",
                    "红石联机是模组，需要 Fabric 或 NeoForge 版本。\n\n"
                    "解决办法：\n"
                    "1. 去「下载」页装一个 Fabric/NeoForge 版本\n"
                    "2. 或者用上面的「陶瓦联机」（不需要装模组）")
                return

            self.rsl_status.configure(text="正在查询可用文件…", text_color="#E0A800")
            fs = modsrc.files("Modrinth", "1SHzl05S", mc, loader)
            if not fs:
                self.rsl_status.configure(
                    text=f"你这个组合（{mc} / {loader}）暂时没有官方文件", text_color="#E0A800")
                messagebox.showinfo(
                    "没有对应版本",
                    f"红石联机目前没有 {mc} + {loader} 的文件。\n\n"
                    "可以去模组页面看看作者最新支持范围，\n"
                    "或者先用「陶瓦联机」。")
                return
            f = fs[0]
            url = f.get("url") or ""
            name = f.get("name") or "redstoneonline.jar"
            if not url:
                raise RuntimeError("拿不到下载地址")

            mods = vdir / "mods"
            mods.mkdir(parents=True, exist_ok=True)
            dst = mods / name
            self._log(f"开始下载红石联机：{name}")
            self.rsl_status.configure(text="下载中…", text_color="#E0A800")

            def work():
                try:
                    import urllib.request
                    req = urllib.request.Request(url, headers={"User-Agent": "CL-Launcher"})
                    with urllib.request.urlopen(req, timeout=60) as r, open(dst, "wb") as fp:
                        total = int(r.headers.get("Content-Length") or 0)
                        done = 0
                        while True:
                            chunk = r.read(262144)
                            if not chunk:
                                break
                            fp.write(chunk)
                            done += len(chunk)
                            if total:
                                pct = int(done * 100 / total)
                                self._ui(lambda p=pct: self.rsl_status.configure(
                                    text=f"下载中… {p}%", text_color="#E0A800"))
                    self._ui(lambda: self.rsl_status.configure(
                        text=f"✅ 已安装：{name}", text_color="#3FB950"))
                    self._log(f"红石联机已安装到 {dst}")
                    self._ui(lambda: messagebox.showinfo(
                        "安装完成",
                        f"红石联机已装到：\n{dst}\n\n"
                        "用法：\n"
                        "1. 启动游戏，进入世界\n"
                        "2. 按 ESC →「对局域网开放」\n"
                        "3. 聊天框输入 /rs\n"
                        "4. 把生成的地址发给朋友加入"))
                except Exception as e:
                    self._ui(lambda: self.rsl_status.configure(
                        text=f"❌ 下载失败：{e}", text_color=DANGER))
            threading.Thread(target=work, daemon=True).start()
        except Exception as e:
            messagebox.showerror("安装失败", str(e))

    def _tc_create(self):
        tc = self._tc_ensure()
        if not tc:
            return
        try:
            tc.create_room(self._tc_player_name())
            self.tc_status.configure(text="已请求创建房间…（先在游戏里对局域网开放）",
                                     text_color="#E0A800")
            self.tc_room.configure(text="")
        except Exception as e:
            messagebox.showerror("创建房间失败", str(e))

    def _tc_join(self):
        code = self.tc_input.get().strip()
        if not code:
            messagebox.showinfo("加入房间", "请先输入房间码（形如 U/XXXX-XXXX-XXXX-XXXX）")
            return
        tc = self._tc_ensure()
        if not tc:
            return
        try:
            tc.join_room(code, self._tc_player_name())
            self.tc_status.configure(text="正在加入房间…", text_color="#E0A800")
        except Exception as e:
            messagebox.showerror("加入失败", str(e) + "\n\n检查房间码是否正确。")

    def _tc_reset(self):
        if getattr(self, "_tc", None):
            try:
                self._tc.reset()
                self.tc_status.configure(text="已返回待机", text_color=TEXT_SUB)
                self.tc_room.configure(text="")
                self.tc_members.configure(text="")
            except Exception as e:
                messagebox.showerror("操作失败", str(e))

    def _tc_copy(self):
        code = (self.tc_room.cget("text") or "").strip()
        if not code:
            messagebox.showinfo("没有房间码", "先创建房间，等状态变成「房间已就绪」")
            return
        self.clipboard_clear()
        self.clipboard_append(code)
        self.tc_status.configure(text="房间码已复制到剪贴板", text_color="#3FB950")

    def _tc_stop(self):
        self._tc_polling = False
        if getattr(self, "_tc", None):
            try:
                self._tc.stop()
            except Exception:
                pass
            self._tc = None
        self.tc_status.configure(text="已退出陶瓦联机", text_color=TEXT_DIM)
        self.tc_room.configure(text="")
        self.tc_members.configure(text="")

    def _room_create(self):
        if getattr(self, "_room_busy", False):
            self._log("房间正在创建中，请稍候…")
            return
        self._room_busy = True
        self.after(8000, lambda: setattr(self, "_room_busy", False))
        if not netutil.online():
            self.rm_addr_lbl.configure(text="📡 请检查你的网络连接", text_color="#E0A800")
            self.rm_code_lbl.configure(text="房间号：—", text_color=TEXT_SUB)
            self._log("创建房间失败：当前离线")
            return
        if self._room_tunnel and self._room_tunnel.running():
            messagebox.showinfo("已经在开房", "先关闭当前房间再创建新的")
            return
        try:
            port = int(self.rm_port.get().strip() or 25565)
        except Exception:
            messagebox.showwarning("端口不对", "端口要是数字，比如 25565")
            return

        self.rm_btn.configure(state="disabled", text="创建中…")
        self.rm_code_lbl.configure(text="房间号：准备中…", text_color=TEXT_SUB)

        def work():
            try:
                # 先试直连（UPnP 开端口）
                direct_addr = ""
                try:
                    mapped = nat.upnp_map(port)
                    if mapped:
                        direct_addr = f"{mapped[0]}:{mapped[1]}"
                        self.q.put(f"✅ 路由器支持直连：{direct_addr}")
                    else:
                        self.q.put("ℹ️ 路由器不支持自动开端口（或 CGNAT），将走中转")
                except Exception:
                    pass

                tn = tunnel.Tunnel(
                    port,
                    on_log=lambda s: self._log(f"[穿透] {s}"),
                    on_addr=lambda a: None)
                addr = tn.start()
                if not addr:
                    self.q.put("❌ 穿透失败：没能连上中继服务器")
                    return
                code = rooms.new_code()
                host = self._board_user()
                ok = rooms.publish(code, addr, port, host, direct=direct_addr)
                if not ok:
                    self.q.put("❌ 房间号上报失败（网络）")
                    tn.stop()
                    return
                self._room_tunnel = tn
                self._room_code = code
                self._room_addr = addr
                self._room_direct = direct_addr
                self.q.put(f"✅ 房间已创建：{code} → {addr}"
                           + (f"（直连 {direct_addr}）" if direct_addr else ""))
                self._ui(lambda: self._room_show(code, addr, direct_addr))
                self._room_start_beat()
            except Exception as e:
                self.q.put(f"❌ 创建房间失败：{e}")
            finally:
                self._ui(lambda: self.rm_btn.configure(state="normal", text="创建房间"))
        threading.Thread(target=work, daemon=True).start()

    def _make_qr(self, text):
        try:
            import qrcode as _qr
            qr = _qr.QRCode(box_size=6, border=2)
            qr.add_data(text)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white").convert("RGBA")
            img = img.resize((150, 150))
            return ctk.CTkImage(light_image=img, dark_image=img, size=(150, 150))
        except Exception:
            return None

    def _room_show(self, code, addr, direct=""):
        self.rm_code_lbl.configure(text=f"房间号：{code}", text_color=ACCENT)
        target = direct or addr
        if target:
            img = self._make_qr(target)
            if img:
                self.rm_qr.configure(image=img, text="", fg_color="#FFFFFF")
                self.rm_qr._img = img
                self.rm_qr.pack(pady=(2, 6))
                self._qr_hint.configure(text="手机扫这个码就能拿到地址")
                self._qr_hint.pack(fill="x", padx=16, pady=(0, 6))
        if direct:
            self.rm_addr_lbl.configure(
                text=f"直连地址：{direct}   （备用中转 {addr}）", text_color="#3FB950")
        else:
            self.rm_addr_lbl.configure(
                text=f"公网地址：{addr}（中转）", text_color="#3FB950")

    def _room_start_beat(self):
        """每分钟续一次房间，保持 10 分钟内有效"""
        def beat():
            if not self._room_code or not self._room_tunnel or not self._room_tunnel.running():
                return
            try:
                rooms.publish(self._room_code, self._room_addr,
                              int(self.rm_port.get() or 25565), self._board_user())
            except Exception:
                pass
            self._room_beat = self.after(60000, beat)
        self._room_beat = self.after(60000, beat)

    def _room_copy_addr(self):
        if not self._room_addr:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self._room_addr)
            self._log(f"已复制：{self._room_addr}")
        except Exception:
            pass

    def _room_close(self):
        if self._room_beat:
            try:
                self.after_cancel(self._room_beat)
            except Exception:
                pass
            self._room_beat = None
        if self._room_code:
            try:
                rooms.close(self._room_code, self._board_user())
            except Exception:
                pass
        if self._room_tunnel:
            self._room_tunnel.stop()
            self._room_tunnel = None
        self._room_code = ""
        self._room_addr = ""
        self.rm_code_lbl.configure(text="房间号：—", text_color=TEXT_SUB)
        self.rm_addr_lbl.configure(text="公网地址：—", text_color=TEXT_SUB)
        # 清掉二维码（CTkLabel 要同时清 image 和内部引用）
        try:
            self.rm_qr.configure(image=None, text="", fg_color="transparent")
            self.rm_qr._image = None
            self.rm_qr.pack_forget()
            self._qr_hint.configure(text="")
            self._qr_hint.pack_forget()
            if hasattr(self.rm_qr, "_img"):
                delattr(self.rm_qr, "_img")
        except Exception:
            pass
        self._log("房间已关闭")

    def _room_join(self):
        if not netutil.online():
            self.rm_join_lbl.configure(text="📡 请检查你的网络连接",
                                       text_color="#E0A800")
            return
        code = self.rm_input.get().strip().upper()
        if not code:
            return
        self.rm_join_lbl.configure(text="查询中…", text_color="#E0A800")

        def work():
            d = rooms.lookup(code)
            if not d:
                if not netutil.online():
                    self._ui(lambda: self.rm_join_lbl.configure(
                        text="📡 请检查你的网络连接", text_color="#E0A800"))
                else:
                    self._ui(lambda: self.rm_join_lbl.configure(
                        text=f"没找到房间 {code}（可能已关闭或超过 10 分钟）",
                        text_color=DANGER))
                return
            relay = d.get("addr", "")
            direct = d.get("direct", "")
            addr = relay
            mode = "中转"
            if direct:
                host, _, port_s = direct.rpartition(":")
                try:
                    port_i = int(port_s)
                except Exception:
                    port_i = 0
                if host and port_i and nat.tcp_reachable(host, port_i, timeout=3):
                    addr = direct
                    mode = "直连"
            self._room_join_addr = addr
            self._ui(lambda: self.rm_join_lbl.configure(
                text=f"✅ 房间 {code} 在线｜{mode}｜房主 {d.get('host','?')}｜地址 {addr}",
                text_color="#3FB950"))
            self.q.put(f"加入房间 {code} → {addr}")
            try:
                img = self._make_qr(addr)
                if img:
                    self._ui(lambda: (self.rm_qr.configure(image=img, text=""),
                                      setattr(self.rm_qr, "_img", img)))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _room_leave(self):
        """玩家退出已加入的房间（清空状态，不影响房主）"""
        if not self._room_join_addr:
            self.rm_join_lbl.configure(text="还没加入任何房间", text_color=TEXT_DIM)
            return
        if not messagebox.askyesno("退出房间", "确定退出当前房间吗？\n（游戏里已经连上的不影响）"):
            return
        self._room_join_addr = ""
        self.rm_join_lbl.configure(text="已退出房间", text_color=TEXT_DIM)
        try:
            self.rm_input.delete(0, "end")
        except Exception:
            pass
        self._log("已退出房间")

    def _room_copy_join(self):
        if not self._room_join_addr:
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(self._room_join_addr)
            self._log(f"已复制：{self._room_join_addr}")
        except Exception:
            pass

    def _build_board_tab(self):
        p = self.tab_board
        top = ctk.CTkFrame(p, fg_color="transparent")
        top.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(top, text="玩家讨论区（公共，无需注册）", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(side="left")
        ctk.CTkButton(top, text="刷新", width=64, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._board_refresh).pack(side="right")
        self.board_acc_lbl = ctk.CTkLabel(top, text="", font=("Microsoft YaHei", 10),
                                          text_color="#3FB950")
        self.board_acc_lbl.pack(side="right", padx=8)
        if self._is_author():
            ctk.CTkButton(top, text="整理今日反馈", width=110, height=28,
                          corner_radius=8, fg_color="#8A5CF6", hover_color="#7C4DFF",
                          font=("Microsoft YaHei", 10),
                          command=self._make_feedback_report).pack(side="right", padx=(0, 6))

        self.board_id_btn = ctk.CTkButton(
            top, text="身份：正版 ⇄", width=132, height=28, corner_radius=8,
            fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
            font=("Microsoft YaHei", 10),
            command=self._toggle_board_identity)
        self.board_id_btn.pack(side="right", padx=(0, 6))

        ctk.CTkButton(top, text="注册账号", width=86, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._board_register).pack(side="right")
        ctk.CTkButton(top, text="登录", width=64, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._board_login).pack(side="right", padx=(0, 4))
        ctk.CTkLabel(top, text="消息保留约 12 小时", font=("Microsoft YaHei", 9),
                     text_color=TEXT_FAINT).pack(side="right", padx=8)

        self._refresh_board_identity_label()

        self.board_list = ctk.CTkScrollableFrame(p, fg_color=BG_CARD, corner_radius=12)
        self.board_list.pack(fill="both", expand=True, pady=(0, 6))

        self.board_status = ctk.CTkLabel(p, text="点「刷新」加载讨论", anchor="w",
                                         font=("Microsoft YaHei", 10),
                                         text_color=TEXT_DIM)
        self.board_status.pack(fill="x")

        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        self.board_input = ctk.CTkEntry(row, height=34, corner_radius=8,
                                        placeholder_text="说点什么…（可以反馈 bug、提问、讨论）",
                                        font=("Microsoft YaHei", 11))
        self.board_input.pack(side="left", fill="x", expand=True)
        self.board_input.bind("<Return>", lambda e: self._board_send())
        self.board_reply_to = None

        ctk.CTkButton(row, text="发送", width=70, height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=self._board_send).pack(side="left", padx=6)

        self._board_msgs = []
        self.board_q = queue.Queue()
        self.after(200, self._board_drain)
        self._board_update_acc_label()
        self._board_timer = self.after(800, self._board_refresh)

    def _board_drain(self):
        try:
            while True:
                item = self.board_q.get_nowait()
                kind = item[0]
                if kind == "status":
                    self.board_status.configure(
                        text=item[1],
                        text_color=item[2] if len(item) > 2 else TEXT_DIM)
                elif kind == "render":
                    self._board_render(item[1])
                elif kind == "offline":
                    self.board_status.configure(
                        text="📡 请检查你的网络连接（无法加载在线讨论）",
                        text_color="#E0A800")
                    for w in self.board_list.winfo_children():
                        w.destroy()
                    ctk.CTkLabel(self.board_list,
                                 text="📡 请检查你的网络连接\n\n"
                                      "联网后点「刷新」重新加载",
                                 font=("Microsoft YaHei", 12),
                                 text_color="#E0A800").pack(pady=40)
        except queue.Empty:
            pass
        try:
            if self.board_list.winfo_exists():
                self.after(180, self._board_drain)
        except Exception:
            pass

    def _board_login(self):
        """账号名 + 密码登录"""
        win = ctk.CTkToplevel(self)
        win.title("登录讨论区账号")
        win.geometry("420x340")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="登录讨论区账号", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=18, pady=(16, 2))
        ctk.CTkLabel(win, text="用注册时的账号名 + 密码；不登录也能匿名发言",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(win, text="账号名", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18)
        name_e = ctk.CTkEntry(win, height=32, corner_radius=8,
                              placeholder_text="注册时填的账号名",
                              font=("Microsoft YaHei", 11))
        name_e.pack(fill="x", padx=18, pady=(2, 8))

        ctk.CTkLabel(win, text="密码", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18)
        pwd_e = ctk.CTkEntry(win, height=32, corner_radius=8, show="●",
                             placeholder_text="密码", font=("Consolas", 11))
        pwd_e.pack(fill="x", padx=18, pady=(2, 6))
        pwd_e.bind("<Return>", lambda e: do_login())

        msg = ctk.CTkLabel(win, text="", anchor="w",
                           font=("Microsoft YaHei", 10), text_color="#E5484D")
        msg.pack(fill="x", padx=18)

        def do_login():
            nm = name_e.get().strip()
            pwd = pwd_e.get().strip()
            ok, m = board_account.check_name(nm)
            if not ok:
                msg.configure(text=m, text_color="#E5484D")
                return
            ok, m = board_account.check_password(pwd)
            if not ok:
                msg.configure(text=m, text_color="#E5484D")
                return
            msg.configure(text="登录中…", text_color="#E0A800")
            win.update_idletasks()

            def work():
                success, res = board_account.login(nm, pwd)
                def done():
                    if not success:
                        msg.configure(text=res, text_color="#E5484D")
                        return
                    self.cfg["board_account"] = {"name": res}
                    save_cfg(self.cfg)
                    self._board_update_acc_label()
                    messagebox.showinfo("登录成功",
                                        f"欢迎回来，{res}", parent=win)
                    win.destroy()
                win.after(0, done)
            threading.Thread(target=work, daemon=True).start()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(12, 14))
        ctk.CTkButton(row, text="登录", height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=do_login).pack(side="left")
        ctk.CTkButton(row, text="取消", width=80, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="left", padx=8)

    def _board_register(self):
        """注册讨论区账号（账号名 + 密码，账号名永久锁定）"""
        acc = self.cfg.get("board_account") or {}
        if acc.get("name"):
            if not messagebox.askyesno(
                    "已经注册过",
                    f"你当前的讨论区账号是「{acc['name']}」\n\n"
                    "账号名一旦注册就永久锁定，不能更换。\n要重新注册吗？（不建议）"):
                return

        if not messagebox.askyesno(
                "注册前请读一遍",
                "注册需要填：账号名 + 密码\n\n"
                "⚠️ 账号名一旦注册就【永久锁定，不能更换】\n"
                "⚠️ 没有短信验证，密码丢了找不回来，记牢\n"
                "⚠️ 没注册也能发言，只是显示为「匿名玩家」\n\n"
                "确认继续注册？"):
            return

        win = ctk.CTkToplevel(self)
        win.title("注册讨论区账号")
        win.geometry("460x480")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="注册讨论区账号", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=18, pady=(14, 2))
        ctk.CTkLabel(win, text="账号名永久锁定，注册后无法更换",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color="#E5484D").pack(fill="x", padx=18, pady=(0, 10))

        ctk.CTkLabel(win, text="账号名（2-16 字，中文/字母/数字/下划线）", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18)
        name_e = ctk.CTkEntry(win, height=32, corner_radius=8,
                              placeholder_text="起一个想长期用的名字",
                              font=("Microsoft YaHei", 11))
        name_e.pack(fill="x", padx=18, pady=(2, 8))

        ctk.CTkLabel(win, text="密码（4-32 位，记牢，没有找回功能）", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18)
        pwd_e = ctk.CTkEntry(win, height=32, corner_radius=8, show="●",
                             placeholder_text="设置密码", font=("Consolas", 11))
        pwd_e.pack(fill="x", padx=18, pady=(2, 8))

        ctk.CTkLabel(win, text="再输一次密码", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18)
        pwd2_e = ctk.CTkEntry(win, height=32, corner_radius=8, show="●",
                              placeholder_text="确认密码", font=("Consolas", 11))
        pwd2_e.pack(fill="x", padx=18, pady=(2, 6))

        err = ctk.CTkLabel(win, text="", anchor="w",
                           font=("Microsoft YaHei", 10), text_color="#E5484D")
        err.pack(fill="x", padx=18)

        def check_now():
            nm = name_e.get().strip()
            if not nm:
                err.configure(text="")
                return
            ok, msg = board_account.check_name(nm)
            if not ok:
                err.configure(text=msg, text_color="#E5484D")
                return
            err.configure(text="正在检查名字是否被占用…", text_color="#E0A800")
            win.update_idletasks()

            def work():
                try:
                    taken = board_account.is_taken(nm)
                except Exception:
                    taken = False
                def show():
                    if taken:
                        err.configure(text=f"「{nm}」已被别人注册，换一个名字",
                                      text_color="#E5484D")
                    else:
                        err.configure(text=f"「{nm}」可以使用 ✅", text_color="#3FB950")
                win.after(0, show)
            threading.Thread(target=work, daemon=True).start()

        name_e.bind("<FocusOut>", lambda e: check_now())

        def do_register():
            nm = name_e.get().strip()
            p1 = pwd_e.get().strip()
            p2 = pwd2_e.get().strip()
            ok, msg = board_account.check_name(nm)
            if not ok:
                err.configure(text=msg, text_color="#E5484D")
                return
            if p1 != p2:
                err.configure(text="两次密码不一样", text_color="#E5484D")
                return
            ok, msg = board_account.check_password(p1)
            if not ok:
                err.configure(text=msg, text_color="#E5484D")
                return
            err.configure(text="正在注册…", text_color="#E0A800")
            win.update_idletasks()

            def work():
                success, m2 = board_account.register(nm, p1)
                def done():
                    if not success:
                        err.configure(text=m2, text_color="#E5484D")
                        return
                    self.cfg["board_account"] = {"name": nm}
                    save_cfg(self.cfg)
                    self._board_update_acc_label()
                    messagebox.showinfo("注册成功",
                                        f"账号「{nm}」已注册并锁定。\n\n"
                                        "以后用「账号名 + 密码」登录。", parent=win)
                    win.destroy()
                win.after(0, done)
            threading.Thread(target=work, daemon=True).start()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(10, 14))
        ctk.CTkButton(row, text="确认注册（永久锁定）", height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=do_register).pack(side="left")
        ctk.CTkButton(row, text="取消", width=80, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="left", padx=8)

    def _board_update_acc_label(self):
        try:
            nm, verified, _u = self._board_identity()
            if verified:
                self.board_acc_lbl.configure(text=f"当前身份：{nm}（正版 ✔）",
                                             text_color="#3FB950")
            else:
                acc = self.cfg.get("board_account") or {}
                if acc.get("name"):
                    self.board_acc_lbl.configure(text=f"当前账号：{acc['name']}（离线）",
                                                 text_color="#E0A800")
                else:
                    self.board_acc_lbl.configure(text="未注册账号（匿名发言）",
                                                 text_color=TEXT_DIM)
        except Exception:
            pass

    def _board_identity(self):
        """返回 (显示名, 是否正版验证, uuid前8位)
        身份可切换：正版账号 / 讨论区账号（cfg.board_identity）
        """
        want = self.cfg.get("board_identity", "official")

        # 想用正版身份，且确实登录了微软账号
        if want == "official":
            try:
                acc = core.load_account("msa") or {}
                if acc and core.account_valid(acc) and acc.get("name"):
                    return acc["name"], True, str(acc.get("uuid", ""))[:8]
            except Exception:
                pass

        # 讨论区账号
        bac = self.cfg.get("board_account")
        if bac and bac.get("name"):
            return bac["name"], False, ""

        # 兜底：离线名字
        name = self.cfg.get("player") or "匿名玩家"
        return name, False, ""

    def _toggle_board_identity(self):
        """切换发言身份：正版账号 ↔ 讨论区账号"""
        cur = self.cfg.get("board_identity", "official")
        acc = core.load_account("msa") or {}
        has_msa = bool(acc and core.account_valid(acc))
        bac = self.cfg.get("board_account") or {}
        has_local = bool(bac.get("name"))

        if cur == "official":
            if not has_local:
                messagebox.showinfo("没有讨论区账号",
                                    "你还没注册讨论区账号。\n"
                                    "先点「注册账号」，注册完就能切换成讨论区身份。")
                return
            self.cfg["board_identity"] = "local"
            self._log(f"发言身份：讨论区账号（{bac.get('name')}）")
        else:
            if not has_msa:
                messagebox.showinfo("没有正版账号",
                                    "当前没有登录微软正版账号。\n"
                                    "先点「登录」完成微软登录，才能用正版身份发言。")
                return
            self.cfg["board_identity"] = "official"
            self._log(f"发言身份：正版账号（{acc.get('name')}）")
        save_cfg(self.cfg)
        self._refresh_board_identity_label()
        self._board_refresh()

    def _refresh_board_identity_label(self):
        try:
            cur = self.cfg.get("board_identity", "official")
            acc = core.load_account("msa") or {}
            has_msa = bool(acc and core.account_valid(acc))
            bac = self.cfg.get("board_account") or {}
            if cur == "official":
                label = f"正版 {acc.get('name')}" if has_msa else "正版（未登录）"
            else:
                label = f"讨论区 {bac.get('name')}" if bac.get("name") else "讨论区（未注册）"
            self.board_id_btn.configure(text=f"身份：{label} ⇄")
        except Exception:
            pass

    def _board_user(self):
        name, verified, _u = self._board_identity()
        return name

    def _board_limit_check(self, is_reply):
        """每日限制：发帖 2 条、回复 5 条"""
        import datetime as _dt
        today = _dt.date.today().isoformat()
        lim = self.cfg.get("board_limits") or {}
        if lim.get("date") != today:
            lim = {"date": today, "posts": 0, "replies": 0}
        posts, replies = lim.get("posts", 0), lim.get("replies", 0)
        if is_reply:
            if replies >= 5:
                return False, f"今天回复已达上限（5 条），明天再来吧"
        else:
            if posts >= 2:
                return False, f"今天发帖已达上限（2 条），明天再来吧"
        return True, ""

    def _board_limit_bump(self, is_reply):
        import datetime as _dt
        today = _dt.date.today().isoformat()
        lim = self.cfg.get("board_limits") or {}
        if lim.get("date") != today:
            lim = {"date": today, "posts": 0, "replies": 0}
        if is_reply:
            lim["replies"] = lim.get("replies", 0) + 1
        else:
            lim["posts"] = lim.get("posts", 0) + 1
        self.cfg["board_limits"] = lim
        save_cfg(self.cfg)

    def _board_send(self):
        txt = self.board_input.get().strip()
        if not txt:
            return
        reply_to = self.board_reply_to
        is_reply = bool(reply_to)
        ok, msg = self._board_limit_check(is_reply)
        if not ok:
            self.board_status.configure(text=msg, text_color="#E5484D")
            return
        self.board_input.delete(0, "end")
        self.board_reply_to = None
        self.board_status.configure(text="发送中…", text_color="#E0A800")

        nm, verified, uuid_short = self._board_identity()

        try:
            _geo = ipinfo.lookup() if self.cfg.get("board_show_ip", True) else {}
        except Exception:
            _geo = {}

        # 主帖附带电脑配置（回复不带）
        _pc = ""
        if not reply_to and self.cfg.get("board_show_pc", True):
            try:
                _pc = sysinfo.summary()
            except Exception:
                _pc = ""

        def work():
            ok = boardsrc.post(nm, txt, reply_to or "", verified, uuid_short,
                               "", _geo.get("loc", ""), _pc)
            self.board_q.put(("status", "✅ 已发送" if ok else "❌ 发送失败（网络）",
                              "#3FB950" if ok else DANGER))
            if ok:
                time.sleep(0.6)
                self.board_q.put(("bump", is_reply))
                self.board_q.put(("render", boardsrc.fetch("all")))
        threading.Thread(target=work, daemon=True).start()

    def _board_refresh(self):
        def work():
            if not netutil.online():
                self.board_q.put(("offline", None))
                return
            msgs = boardsrc.fetch("all")
            if not msgs and not netutil.online():
                self.board_q.put(("offline", None))
            else:
                self.board_q.put(("render", msgs))
        threading.Thread(target=work, daemon=True).start()
        try:
            self.after(20000, self._board_refresh)
        except Exception:
            pass

    def _board_render(self, msgs):
        if not hasattr(self, "board_list"):
            return
        # 数据没变化就跳过重建（滚动位置也不会跳）
        sig = tuple((m.get("id"), m.get("t")) for m in msgs[-80:])
        if sig == getattr(self, "_board_sig", None):
            return
        self._board_sig = sig
        self._board_msgs = msgs
        for w in self.board_list.winfo_children():
            w.destroy()

        if not msgs:
            ctk.CTkLabel(self.board_list, text="还没有人发言，来当第一个？",
                         font=("Microsoft YaHei", 11),
                         text_color=TEXT_FAINT).pack(pady=24)
            self.board_status.configure(text="0 条讨论", text_color=TEXT_DIM)
            return

        me = self._board_user()
        _me_name, _me_verified, _me_uuid = self._board_identity()
        import time as _t

        # 分离置顶/删除标记与正常消息
        pins = {}
        dels = {}
        posts = []
        for m in msgs:
            if m.get("pin"):
                mid = m["pin"]
                if mid not in pins or m.get("t", 0) >= pins[mid].get("t", 0):
                    pins[mid] = m
                continue
            if m.get("del"):
                did = m["del"]
                if did not in dels or m.get("t", 0) >= dels[did].get("t", 0):
                    dels[did] = m
                continue
            posts.append(m)

        # 过滤掉已删除的
        posts = [m for m in posts if m.get("id") not in dels]

        by_id = {m.get("id"): m for m in posts}
        roots = [m for m in posts if not m.get("reply_to") or m.get("reply_to") not in by_id]
        replies = {}
        for m in posts:
            rp = m.get("reply_to")
            if rp:
                replies.setdefault(rp, []).append(m)

        # 排序：置顶在最前，其余按时间从新到旧
        def is_pinned(m):
            p = pins.get(m.get("id"))
            return bool(p and p.get("on"))

        roots.sort(key=lambda m: (0 if is_pinned(m) else 1,
                                  -pins.get(m.get("id"), {}).get("t", 0) if is_pinned(m) else 0,
                                  -m.get("t", 0)))

        mine = set(self.cfg.get("board_mine", []))
        new_unread = 0
        author = self._is_author()

        for root in roots:
            rid = root.get("id")
            is_mine = (root.get("user") == me) or (_me_uuid and root.get("u") == _me_uuid)
            if is_mine:
                mine.add(rid)
            rlist = replies.get(rid, [])
            # 回复里有人回我
            for r in rlist:
                if (r.get("reply_to") in mine) and r.get("user") != me:
                    if r.get("id") not in set(self.cfg.get("board_seen", [])):
                        new_unread += 1

            card = ctk.CTkFrame(self.board_list, fg_color=BG_INPUT, corner_radius=10)
            card.pack(fill="x", padx=6, pady=4)

            head = ctk.CTkFrame(card, fg_color="transparent")
            head.pack(fill="x", padx=10, pady=(8, 0))

            if is_pinned(root):
                ctk.CTkLabel(head, text="📌 置顶", font=("Microsoft YaHei", 9),
                             text_color="#E5484D").pack(side="left", padx=(0, 6))

            name_txt = root.get("user", "?") + (" ✔" if root.get("v") else "")
            ctk.CTkLabel(head, text=name_txt, anchor="w",
                         font=("Microsoft YaHei", 11, "bold"),
                         text_color=ACCENT if is_mine else ("#3FB950" if root.get("v") else TEXT_SUB)
                         ).pack(side="left")
            _loc = (root.get("loc") or "").split(" ")[0]
            if _loc:
                ctk.CTkLabel(head, text=f" · {_loc}", font=("Microsoft YaHei", 9),
                             text_color=TEXT_FAINT).pack(side="left")
            ts = root.get("t", 0)
            ctk.CTkLabel(head, text=_t.strftime("%m-%d %H:%M", _t.localtime(ts)) if ts else "",
                         font=("Segoe UI", 9), text_color=TEXT_FAINT).pack(side="right")

            # 删除自己的帖子（3 分钟内）
            _age = _t.time() - root.get("t", 0)
            _can_del = author or (is_mine and _age < 180)
            if _can_del:
                _admin_del = (not is_mine)      # 删别人的才用管理员措辞

                def do_del(mid=rid, adm=_admin_del, mine=is_mine, age=_age):
                    if adm and not self._require_admin("删除他人帖子"):
                        return
                    if adm:
                        tip_txt = "以管理员身份删除这条帖子吗？\n（可删除任何人的帖子）"
                    elif mine and author:
                        tip_txt = "确定删除自己的这条帖子吗？\n（作者身份：永久可删）"
                    else:
                        tip_txt = "确定删除这条帖子吗？\n（3 分钟内可删）"
                    if not messagebox.askyesno("删除帖子", tip_txt):
                        return
                    ok = boardsrc.post_del(mid, self._board_user())
                    self._log("已删除帖子" if ok else "删除失败")
                    if ok:
                        self._board_refresh()
                ctk.CTkButton(head, text="删除", width=56, height=20, corner_radius=6,
                              fg_color="#3A1D1F" if _admin_del else BG_BTN,
                              hover_color="#5A2A2E", text_color=DANGER,
                              font=("Microsoft YaHei", 9),
                              command=do_del).pack(side="right", padx=6)

            # 作者置顶按钮
            if author:
                def toggle_pin(mid=rid, now=is_pinned(root)):
                    if not self._require_admin("置顶/取消置顶"):
                        return
                    ok = boardsrc.post_pin(mid, not now, self._board_user())
                    self._log(("已置顶" if not now else "已取消置顶") if ok else "操作失败")
                    self._board_refresh()
                ctk.CTkButton(head, text=("取消置顶" if is_pinned(root) else "置顶"),
                              width=64, height=20, corner_radius=6,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 9),
                              command=toggle_pin).pack(side="right", padx=6)

            _pc = (root.get("pc") or "").strip()
            if _pc:
                ctk.CTkLabel(card, text=f"💻 {_pc}", anchor="w", wraplength=760,
                             justify="left", font=("Microsoft YaHei", 9),
                             text_color="#6B7A90").pack(fill="x", padx=10, pady=(0, 2))

            ctk.CTkLabel(card, text=root.get("text", ""), anchor="w", wraplength=760,
                         justify="left", font=("Microsoft YaHei", 11),
                         text_color=TEXT_MAIN).pack(fill="x", padx=10, pady=(4, 6))

            # 回复区（默认折叠）
            rbox = ctk.CTkFrame(card, fg_color="transparent")

            def build_replies(box=rbox, items=rlist):
                for w in box.winfo_children():
                    w.destroy()
                for r in sorted(items, key=lambda x: -x.get("t", 0)):
                    row = ctk.CTkFrame(box, fg_color=BG_CARD, corner_radius=8)
                    row.pack(fill="x", padx=6, pady=2)
                    rh = ctk.CTkFrame(row, fg_color="transparent")
                    rh.pack(fill="x", padx=8, pady=(4, 0))
                    ctk.CTkLabel(rh, text=r.get("user", "?") + (" ✔" if r.get("v") else ""),
                                 font=("Microsoft YaHei", 10, "bold"),
                                 text_color="#3FB950" if r.get("v") else TEXT_SUB
                                 ).pack(side="left")
                    _rl = (r.get("loc") or "").split(" ")[0]
                    if _rl:
                        ctk.CTkLabel(rh, text=f" · {_rl}", font=("Microsoft YaHei", 8),
                                     text_color=TEXT_FAINT).pack(side="left")
                    rt = r.get("t", 0)
                    ctk.CTkLabel(rh,
                                 text=_t.strftime("%m-%d %H:%M", _t.localtime(rt)) if rt else "",
                                 font=("Segoe UI", 8), text_color=TEXT_FAINT).pack(side="right")
                    _rare = _t.time() - r.get("t", 0)
                    _r_mine = (r.get("user") == me) or (_me_uuid and r.get("u") == _me_uuid)
                    _can_del_reply = author or (_r_mine and _rare < 180)
                    if _can_del_reply:
                        _adm = (not _r_mine)

                        def del_reply(mid=r.get("id"), adm=_adm, mine=_r_mine):
                            if adm and not self._require_admin("删除他人回复"):
                                return
                            if adm:
                                tip_txt = "以管理员身份删除这条回复吗？（任何人的都能删）"
                            elif mine and author:
                                tip_txt = "确定删除自己的这条回复吗？（作者：永久可删）"
                            else:
                                tip_txt = "确定删除这条回复吗？（3 分钟内可删）"
                            if not messagebox.askyesno("删除回复", tip_txt):
                                return
                            ok = boardsrc.post_del(mid, self._board_user())
                            self._log("已删除回复" if ok else "删除失败")
                            if ok:
                                self._board_refresh()
                        ctk.CTkButton(rh, text="删", width=34, height=18, corner_radius=5,
                                      fg_color="#3A1D1F" if _adm else "transparent",
                                      hover_color="#5A2A2E",
                                      text_color=DANGER, font=("Microsoft YaHei", 8),
                                      command=del_reply).pack(side="right", padx=2)
                    ctk.CTkLabel(row, text=r.get("text", ""), anchor="w", wraplength=700,
                                 justify="left", font=("Microsoft YaHei", 10),
                                 text_color=TEXT_STRONG).pack(fill="x", padx=8, pady=(2, 6))

            def toggle_replies(box=rbox, items=rlist, btn=None):
                if box.winfo_ismapped():
                    box.pack_forget()
                else:
                    build_replies(box, items)
                    box.pack(fill="x", padx=4, pady=(0, 4))

            foot = ctk.CTkFrame(card, fg_color="transparent")
            foot.pack(fill="x", padx=10, pady=(0, 6))
            cnt = len(rlist)
            ctk.CTkButton(foot, text=(f"💬 查看 {cnt} 条回复" if cnt else "💬 还没有回复"),
                          width=150, height=22, corner_radius=6,
                          fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                          font=("Microsoft YaHei", 9),
                          command=toggle_replies).pack(side="left")

            # 行内回复框
            entry = ctk.CTkEntry(foot, height=26, corner_radius=6,
                                 placeholder_text="写回复…", font=("Microsoft YaHei", 10))
            entry.pack(side="left", fill="x", expand=True, padx=6)

            def send_reply(e=entry, mid=rid):
                txt = e.get().strip()
                if not txt:
                    return
                ok, _msg = self._board_limit_check(True)
                if not ok:
                    self.board_status.configure(text=_msg, text_color="#E5484D")
                    return
                nm, verified, uuid_short = self._board_identity()
                try:
                    geo = ipinfo.lookup() if self.cfg.get("board_show_ip", True) else {}
                except Exception:
                    geo = {}

                def work():
                    okk = boardsrc.post(nm, txt, mid, verified, uuid_short,
                                        "", geo.get("loc", ""))
                    if okk:
                        self.board_q.put(("bump", True))
                        self.board_q.put(("render", boardsrc.fetch("all")))
                threading.Thread(target=work, daemon=True).start()
                e.delete(0, "end")

            entry.bind("<Return>", lambda ev, f=send_reply: f())
            ctk.CTkButton(foot, text="发送", width=56, height=22, corner_radius=6,
                          fg_color=ACCENT, hover_color=ACCENT_HOVER,
                          font=("Microsoft YaHei", 9),
                          command=send_reply).pack(side="left")

            rbox.pack(fill="x", padx=4, pady=(0, 4))
            rbox.pack_forget()

        self.cfg["board_mine"] = list(mine)[-200:]
        if new_unread:
            self.cfg["board_seen"] = [m.get("id") for m in posts][-200:]
        save_cfg(self.cfg)
        self.board_status.configure(
            text=f"{len(roots)} 条讨论（最新在上）"
                 + (f"　🔴 {new_unread} 条新回复" if new_unread else ""),
            text_color="#E5484D" if new_unread else TEXT_DIM)
        if new_unread and not author:
            self._board_flash_tab()

        # 作者自动回复（仅作者账号 + 开启时）
        if author and self.cfg.get("auto_reply", False):
            self._auto_reply_scan(roots, replies, posts)

    def _auto_reply_scan(self, roots, replies, posts):
        """扫描新帖，命中规则就自动回复一次"""
        try:
            autoreply.ensure_template()
            my = self._board_user()
            done = set(self.cfg.get("auto_replied", []))
            for root in roots:
                rid = root.get("id")
                if not rid or rid in done:
                    continue
                # 已有人回复（不管是谁）就跳过——人家可能已经解决了
                if replies.get(rid):
                    done.add(rid)
                    continue
                hit = autoreply.match(root.get("text", ""))
                if not hit:
                    continue
                nm, verified, uid = self._board_identity()
                try:
                    geo = ipinfo.lookup() if self.cfg.get("board_show_ip", True) else {}
                except Exception:
                    geo = {}
                body = autoreply.MARK + hit
                ok = boardsrc.post(nm, body, rid, verified, uid,
                                   "", geo.get("loc", ""))
                if ok:
                    done.add(rid)
                    self._log(f"已自动回复：{root.get('user','?')} 的帖子")
            self.cfg["auto_replied"] = list(done)[-300:]
            save_cfg(self.cfg)
        except Exception as e:
            self._log(f"自动回复失败：{e}")

    def _make_feedback_report(self):
        """整理今天的反馈，生成 Markdown 清单"""
        if not self._require_admin("整理今日反馈"):
            return
        self.board_status.configure(text="正在整理今日反馈…", text_color="#E0A800")

        def work():
            try:
                msgs = boardsrc.fetch("all")
                md, fp = feedback.build_report(msgs)
                self.q.put(f"✅ 反馈清单已生成：{fp}")
                self._ui(lambda: self.board_status.configure(
                    text=f"✅ 已生成：{fp.name}（已打开）", text_color="#3FB950"))
                try:
                    import os as _os
                    _os.startfile(str(fp))
                except Exception:
                    pass
            except Exception as e:
                self.q.put(f"❌ 整理失败：{e}")
                self._ui(lambda: self.board_status.configure(
                    text=f"❌ 整理失败：{e}", text_color=DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _board_start_reply(self, msg):
        self.board_reply_to = msg.get("id")
        self.board_input.delete(0, "end")
        self.board_input.insert(0, "")
        self.board_input.focus_set()
        self.board_status.configure(
            text=f"正在回复 {msg.get('user','?')}…（直接输入内容回车发送）",
            text_color=ACCENT)

    def _board_flash_tab(self):
        """在标签上标红点"""
        try:
            btn = self.tabs._segmented_button._buttons_dict.get("在线讨论")
            if btn and "●" not in btn.cget("text"):
                btn.configure(text="● 在线讨论", text_color="#E5484D")
        except Exception:
            pass

    def _build_mods_tab(self):
        p = self.tab_mods
        tab_local = ctk.CTkFrame(p, fg_color="transparent")
        tab_local.pack(fill="both", expand=True)

        # ---------- 本地 ----------
        bar = ctk.CTkFrame(tab_local, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        # 先摆右侧按钮（否则长路径会把他们挤出可视区）
        b_mod_ref = ctk.CTkButton(bar, text="刷新", width=70, height=28, corner_radius=8,
                                  fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                                  font=("Microsoft YaHei", 11),
                                  command=self._refresh_mods)
        b_mod_ref.pack(side="right")
        tip(b_mod_ref, "重新读取当前版本的 mods 文件夹\n手动往里丢 jar 后点这个")
        b_retrans = ctk.CTkButton(bar, text="刷新翻译", width=88, height=28,
                                  corner_radius=8, fg_color="#8A5CF6",
                                  hover_color="#7C4DFF",
                                  font=("Microsoft YaHei", 11),
                                  command=self._retranslate_mods)
        b_retrans.pack(side="right", padx=6)
        tip(b_retrans, "重新翻译所有模组的名称和简介\n（清掉缓存重翻，慢一点）")
        b_open = ctk.CTkButton(bar, text="打开 mods", width=96, height=28, corner_radius=8,
                               fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                               font=("Microsoft YaHei", 11),
                               command=self._open_mods)
        b_open.pack(side="right", padx=6)
        tip(b_open, "用资源管理器打开当前的 mods 文件夹")

        self.mod_info = ctk.CTkLabel(bar, text="选择一个版本查看模组",
                                     font=("Microsoft YaHei", 12),
                                     text_color=TEXT_SUB, anchor="w")
        self.mod_info.pack(side="left", fill="x", expand=True)

        self.mod_list = ctk.CTkScrollableFrame(tab_local, fg_color=BG_CARD,
                                               corner_radius=12)
        self.mod_list.pack(fill="both", expand=True)

        # 在线下载已合并到「下载」页的「模组」子标签

    def _build_mod_online(self, parent):
        r1 = ctk.CTkFrame(parent, fg_color="transparent")
        r1.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(r1, text="来源", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.ms_src = ctk.StringVar(value=self.cfg.get("mod_source", "全部来源"))
        msrc = ctk.CTkOptionMenu(r1, values=["全部来源", "Modrinth", "CurseForge"],
                                 variable=self.ms_src, width=120, height=30,
                                 corner_radius=8, fg_color=BG_BTN,
                                 button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 10),
                                 command=self._on_mod_source)
        msrc.pack(side="left", padx=(4, 12))
        tip(msrc, "Modrinth：模组多、更新快\n"
                  "CurseForge：老牌模组更全\n"
                  "两个都走国内镜像，不用 Key、不用代理")

        self.ms_query = ctk.CTkEntry(r1, height=30, corner_radius=8,
                                     placeholder_text="搜模组名，如 sodium / jei / 机械动力",
                                     font=("Microsoft YaHei", 11))
        self.ms_query.pack(side="left", fill="x", expand=True)
        self.ms_query.bind("<Return>", lambda e: self._mod_search())
        tip(self.ms_query, "输入模组名字（英文更准），回车搜索\n"
                           "搜中文也可以，但 Modrinth 中文结果少")

        ctk.CTkButton(r1, text="搜索", width=70, height=30, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=self._mod_search).pack(side="left", padx=6)
        self.ms_cn = ctk.CTkCheckBox(r1, text="中文", width=60,
                                     font=("Microsoft YaHei", 10),
                                     checkbox_width=16, checkbox_height=16,
                                     fg_color=ACCENT)
        self.ms_cn.pack(side="left", padx=(8, 0))
        if self.cfg.get("mod_translate", True):
            self.ms_cn.select()
        tip(self.ms_cn, "把模组名和简介自动翻成中文\n"
                        "用免费翻译接口，速度约每条约 1 秒\n"
                        "翻过的会缓存在本地，下次秒出")

        brec = ctk.CTkButton(r1, text="★ 推荐", width=76, height=30, corner_radius=8,
                             fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                             font=("Microsoft YaHei", 10),
                             command=lambda: self._show_recommend("mod"))
        brec.pack(side="left", padx=(6, 0))
        tip(brec, "列出新手最常用的模组\n不用自己搜，点安装就行")

        bkey = ctk.CTkButton(r1, text="🔑", width=34, height=30, corner_radius=8,
                             fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                             font=("Microsoft YaHei", 11),
                             command=self._set_cf_key)
        bkey.pack(side="left")
        tip(bkey, "填 CurseForge API Key（可选）\n"
                  "现在走国内镜像，不填也能用\n"
                  "填了会直连官方接口")

        r2 = ctk.CTkFrame(parent, fg_color="transparent")
        r2.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(r2, text="游戏版本", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.ms_mc = ctk.CTkComboBox(r2, values=[""], width=110, height=28,
                                     corner_radius=8, fg_color=BG_BTN,
                                     border_width=0, button_color=BG_BTN_HOVER,
                                     font=("Microsoft YaHei", 10),
                                     dropdown_font=("Microsoft YaHei", 10),
                                     state="readonly")
        self.ms_mc.pack(side="left", padx=(4, 12))
        ctk.CTkLabel(r2, text="加载器", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.ms_loader = ctk.CTkOptionMenu(r2, values=["Fabric", "Forge", "Quilt",
                                                       "NeoForge", "不限"],
                                           width=100, height=28, corner_radius=8,
                                           fg_color=BG_BTN, button_color=BG_BTN_HOVER,
                                           font=("Microsoft YaHei", 10))
        self.ms_loader.pack(side="left", padx=(4, 12))

        ctk.CTkLabel(r2, text="下载到", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left")
        self.ms_target = ctk.CTkOptionMenu(r2, values=["（先刷新）"], width=200,
                                           height=28, corner_radius=8,
                                           fg_color=BG_BTN, button_color=BG_BTN_HOVER,
                                           font=("Microsoft YaHei", 10))
        self.ms_target.pack(side="left", padx=4)
        tip(self.ms_target, "选「游戏版本 xxx」→ 装进那个版本的 mods\n"
                            "选「服务器 xxx」→ 装进那个服务端的 mods")
        b_tgt = ctk.CTkButton(r2, text="刷新目标", width=76, height=28, corner_radius=8,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=self._refresh_mod_targets)
        b_tgt.pack(side="left", padx=4)
        tip(b_tgt, "重新列出所有可安装的版本和服务器\n新建了版本/服务器后点这个")

        self.ms_status = ctk.CTkLabel(parent, text="输入名字后回车搜索",
                                      anchor="w", font=("Microsoft YaHei", 10),
                                      text_color=TEXT_DIM)
        self.ms_status.pack(fill="x", pady=(0, 4))

        self.ms_list = ctk.CTkScrollableFrame(parent, fg_color=BG_CARD,
                                              corner_radius=12)
        self.ms_list.pack(fill="both", expand=True)

        self._ensure_mod_drain()
        self._refresh_mod_targets()
        # 进入下载页时把目标对齐到当前版本
        try:
            cv = getattr(self, "selected", "") or self.cfg.get("version", "")
            if cv:
                self._choose_version(cv) if False else None
                want = f"游戏版本 {cv}"
                vals = list(self.ms_target.cget("values") or [])
                if want not in vals:
                    vals.insert(0, want)
                    self.ms_target.configure(values=vals)
                self.ms_target.set(want)
        except Exception:
            pass

    # ---------- 在线模组逻辑 ----------
    def _cf_key(self):
        return self.cfg.get("curseforge_key", "")

    def _set_cf_key(self):
        from tkinter import simpledialog
        cur = self._cf_key()
        k = simpledialog.askstring(
            "CurseForge API Key",
            "把 Key 粘贴到这里（免费申请）：\n"
            "console.curseforge.com → API Keys → 新建\n\n"
            "留空则清除。",
            initialvalue=cur, parent=self)
        if k is None:
            return
        self.cfg["curseforge_key"] = k.strip()
        save_cfg(self.cfg)
        messagebox.showinfo("已保存", "Key 已保存" if k.strip() else "已清除 Key")

    def _on_mod_source(self, val):
        self.cfg["mod_source"] = val
        save_cfg(self.cfg)
        if val == "CurseForge":
            if self._cf_key():
                self.ms_status.configure(
                    text="CurseForge：已填 Key，走官方接口",
                    text_color="#3FB950")
            else:
                self.ms_status.configure(
                    text="CurseForge：走国内镜像，无需 Key（有 Key 也行，会自动优先用官方）",
                    text_color="#6B7280")

    def _refresh_mod_targets(self):
        vals = []
        try:
            if (core.MC_DIR / "versions").exists():
                for d in sorted((core.MC_DIR / "versions").iterdir(), reverse=True):
                    if d.is_dir():
                        vals.append(f"游戏版本 {d.name}")
        except Exception:
            pass
        try:
            if srv.SERVER_DIR.exists():
                for d in sorted(srv.SERVER_DIR.iterdir()):
                    if d.is_dir():
                        vals.append(f"服务器 {d.name}")
        except Exception:
            pass
        if not vals:
            vals = ["（没有可用的版本或服务器）"]
        # 默认下载到「当前在左侧选中的版本」，不用手动挑
        cur_ver = getattr(self, "selected", "") or self.cfg.get("version", "") or ""
        want = f"游戏版本 {cur_ver}" if cur_ver else ""
        self.ms_target.configure(values=vals)
        self.ms_target.set(want if want in vals else vals[0])
        # 顺便刷新 MC 版本下拉
        mcs = []
        try:
            for v in getattr(self, "_all_vers", []) or []:
                if v["category"] == "原版（正式版）":
                    mcs.append(v["id"])
        except Exception:
            pass
        if not mcs:
            mcs = [self.cfg.get("version", "")] if self.cfg.get("version") else [""]
        self.ms_mc.configure(values=mcs[:80])
        if not self.ms_mc.get() or self.ms_mc.get() not in mcs:
            cur = self.cfg.get("version", "")
            self.ms_mc.set(cur if cur in mcs else mcs[0])

    def _resolve_target_dir(self):
        val = self.ms_target.get()
        if val.startswith("游戏版本 "):
            name = val[len("游戏版本 "):]
            return core.MC_DIR / "versions" / name / "mods", f"版本 {name}"
        if val.startswith("服务器 "):
            name = val[len("服务器 "):]
            return srv.SERVER_DIR / name / "mods", f"服务器 {name}"
        return None, ""

    def _mod_search(self):
        q = self.ms_query.get().strip()
        try:
            self._list_loading(self.ms_list)
        except Exception:
            pass
        if not q:
            self.ms_status.configure(text="先输入要搜的模组名", text_color="#E0A800")
            return
        src = self.ms_src.get()
        mc = self.ms_mc.get().strip()
        loader = self.ms_loader.get()
        if loader == "不限":
            loader = ""
        key = self._cf_key()   # 现在走镜像，不需要 Key 也能搜

        # 中文关键词 → 英文（下载站只认英文）
        q_en = q
        note = ""
        if translate.has_chinese(q):
            self.ms_status.configure(text=f"正在把「{q}」翻译成英文…", text_color="#E0A800")
            self.update_idletasks()
            try:
                q_en = translate.to_english(q)
                if q_en and q_en != q:
                    note = f"（中文「{q}」→ 英文「{q_en}」）"
            except Exception:
                pass

        self.ms_status.configure(text=f"正在 {src} 搜索「{q_en}」{note}…",
                                 text_color="#E0A800")
        for w in self.ms_list.winfo_children():
            w.destroy()

        def work():
            try:
                if src == "全部来源":
                    res = modsrc.search_all(q_en, mc, loader, key)
                else:
                    res = modsrc.search(src, q_en, mc, loader, key)
                if note:
                    for r in res:
                        r["note"] = note
                self._annotate_items(res)
                # 兜底：拿不到项目信息时，用当前筛选条件补上
                ld_cn = self.LOADER_CN.get((loader or "").lower(), loader or "")
                for r in res:
                    if not r.get("meta"):
                        bits = []
                        if ld_cn and ld_cn not in ("全部加载器", "全部"):
                            bits.append(ld_cn)
                        if mc:
                            bits.append(f"MC {mc}")
                        r["meta"] = " · ".join(bits)
                self.mod_q.put(("results", res))
            except Exception as e:
                self.mod_q.put(("mstatus", f"❌ 搜索失败：{e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _mod_install(self, item):
        """点击安装：打开 PCL 风格的版本/加载器选择窗"""
        if item.get("source") != "Modrinth":
            return self._mod_install_quick(item)
        self._mod_pick_dialog(item)

    def _mod_pick_dialog(self, item, kind="mod"):
        pack_kinds = ("资源包", "光影包", "数据包")
        if kind in pack_kinds:
            dest = self._pack_dir(kind)
            label = f"{kind}目录"
        elif kind == "plugin":
            target = self.pl_target.get()
            if not target.startswith("服务器 "):
                self.pl_status.configure(text="❌ 没有可用的服务器，先在开服页创建",
                                         text_color=DANGER)
                return
            srv_name = target[len("服务器 "):]
            dest = srv.SERVER_DIR / srv_name / "plugins"
            label = f"服务器 {srv_name}/plugins"
        else:
            dest, label = self._resolve_target_dir()
            if not dest:
                self.ms_status.configure(text="先选「下载到」的目标", text_color=DANGER)
                return

        win = ctk.CTkToplevel(self)
        win.title(f"安装模组 · {item['title']}")
        win.geometry("820x600")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)

        ctk.CTkLabel(win, text=item["title"], anchor="w",
                     font=("Microsoft YaHei", 17, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=20, pady=(16, 2))
        ctk.CTkLabel(win, text=(item.get("desc") or "")[:160], anchor="w",
                     justify="left", wraplength=760,
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(fill="x", padx=20)
        ctk.CTkLabel(win, text=f"安装到：{label}", anchor="w",
                     font=("Microsoft YaHei", 10),
                     text_color="#3FB950").pack(fill="x", padx=20, pady=(2, 8))

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(0, 6))
        ctk.CTkLabel(row, text="游戏版本", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(side="left")
        mc_box = ctk.CTkComboBox(row, values=["加载中…"], width=130, height=30,
                                 font=("Microsoft YaHei", 10))
        mc_box.pack(side="left", padx=(6, 14))
        ctk.CTkLabel(row, text="加载器", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(side="left")
        ld_seg = ctk.CTkSegmentedButton(row, values=["全部"], height=28,
                                        font=("Microsoft YaHei", 10),
                                        selected_color=ACCENT,
                                        selected_hover_color=ACCENT_HOVER)
        ld_seg.set("全部")
        ld_seg.pack(side="left", padx=6, fill="x", expand=True)

        dep_lbl = ctk.CTkLabel(win, text="", anchor="w", justify="left",
                               wraplength=770, font=("Microsoft YaHei", 10),
                               text_color="#E0A800")
        dep_lbl.pack(fill="x", padx=20, pady=(0, 4))

        box = ctk.CTkScrollableFrame(win, fg_color=BG_INPUT, corner_radius=10)
        box.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        state = {"vs": [], "names": {}, "slugs": {}, "mc": "", "ld": "全部",
                 "rows": [], "jars": []}

        def scan_jars():
            """扫描目标 mods 目录，返回已装 jar 文件名（小写）"""
            try:
                return [p.name.lower() for p in dest.glob("*.jar")]
            except Exception:
                return []

        def dep_owned(pid):
            """判断前置是否已经装过：用 slug/title 匹配 jar 文件名"""
            slug = (state["slugs"].get(pid) or "").lower()
            name = (state["names"].get(pid) or "").lower()
            tokens = set()
            for raw in (slug, name):
                for part in raw.replace("_", "-").replace(" ", "-").split("-"):
                    if len(part) >= 3:
                        tokens.add(part)
            if not tokens:
                return None
            for jar in state["jars"]:
                hit = sum(1 for tk in tokens if tk in jar)
                if hit >= max(2, len(tokens) - 1):
                    return jar
            return None

        def render(*_):
            for w in box.winfo_children():
                w.destroy()
            mc = state["mc"]
            ld = state["ld"]
            rows = []
            for v in state["vs"]:
                if mc and mc not in v["mc"]:
                    continue
                ld_cn = [self.LOADER_CN.get(x, x.title()) for x in v["loaders"]]
                if ld != "全部" and ld not in ld_cn:
                    continue
                rows.append(v)
            if not rows:
                ctk.CTkLabel(box, text="这个组合没有可用文件，换个版本或加载器试试",
                             font=("Microsoft YaHei", 11),
                             text_color="#E0A800").pack(pady=30)
                dep_lbl.configure(text="")
                return

            deps_all = []
            for v in rows[:40]:
                for d in v["deps"]:
                    if d not in deps_all:
                        deps_all.append(d)
            if deps_all:
                state["jars"] = scan_jars()
                parts = []
                missing = 0
                for d in deps_all[:6]:
                    nm = state["names"].get(d, "未知前置")
                    if dep_owned(d):
                        parts.append(f"{nm} ✅已拥有")
                    else:
                        missing += 1
                        parts.append(f"{nm} ❌需要此前置依赖才能运行")
                dep_lbl.configure(text="前置：" + "｜".join(parts))
            else:
                dep_lbl.configure(text="")

            for v in rows[:300]:
                r = ctk.CTkFrame(box, fg_color=BG_CARD, corner_radius=8,
                                 border_width=1, border_color=BG_BTN)
                r.pack(fill="x", padx=4, pady=3)
                left = ctk.CTkFrame(r, fg_color="transparent")
                left.pack(side="left", fill="x", expand=True, padx=10, pady=6)
                ctk.CTkLabel(left, text=v["version"] or v["name"], anchor="w",
                             font=("Microsoft YaHei", 12, "bold"),
                             text_color=TEXT_MAIN).pack(fill="x")
                info_txt = " · ".join(["/".join(self.LOADER_CN.get(x, x.title())
                                                for x in v["loaders"]),
                                       "MC " + (v["mc"][0] if v["mc"] else "?"),
                                       v["date"]])
                ctk.CTkLabel(left, text=info_txt, anchor="w",
                             font=("Microsoft YaHei", 9),
                             text_color=TEXT_FAINT).pack(fill="x")
                ctk.CTkButton(r, text="安装", width=76, height=30, corner_radius=8,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 11, "bold"),
                              command=lambda vv=v: self._mod_install_ver(
                                  item, vv, dest, label, win, kind=kind)
                              ).pack(side="right", padx=10)

        def on_mc(choice):
            state["mc"] = "" if choice in ("不限", "加载中…") else choice
            render()

        def on_ld(choice):
            state["ld"] = choice
            render()

        mc_box.configure(command=on_mc)
        ld_seg.configure(command=on_ld)

        def load():
            # 当前实例的 MC 版本与加载器（用于默认筛选，方便 Sodium+Iris 搭配）
            want_mc, want_ld = "", ""
            try:
                cur = getattr(self, "selected", "") or ""
                vdir = Path(core.MC_DIR) / "versions" / cur
                info2 = loaders.detect_loader(vdir)
                want_mc = info2.get("mc") or ""
                want_ld = self.LOADER_CN.get((info2.get("loader") or "").lower(), "")
            except Exception:
                pass
            try:
                cache = getattr(self, "_ver_cache", None)
                if cache is None:
                    cache = self._ver_cache = {}
                if item["id"] in cache:
                    vs = cache[item["id"]]
                else:
                    vs = modsrc.versions(item["id"])
                    cache[item["id"]] = vs
            except Exception:
                vs = []
            dep_ids = []
            for v in vs:
                for d in v["deps"]:
                    if d not in dep_ids:
                        dep_ids.append(d)
            names = {}
            try:
                if dep_ids:
                    info = modsrc.projects_info(dep_ids[:40])
                    for pid, dat in info.items():
                        names[pid] = dat.get("title") if isinstance(dat, dict) else None
                    # projects_info 不含 title，用 project_info 补
                    for pid in dep_ids[:8]:
                        if not names.get(pid):
                            try:
                                names[pid] = modsrc.project_info(pid)["title"]
                            except Exception:
                                names[pid] = "未知前置"
            except Exception:
                pass
            state["vs"] = vs
            state["names"] = names

            def apply():
                if not vs:
                    ctk.CTkLabel(box, text="没取到版本列表（可能是网络问题）",
                                 font=("Microsoft YaHei", 11),
                                 text_color=DANGER).pack(pady=30)
                    return
                vers = []
                for v in vs:
                    for g in v["mc"]:
                        if g not in vers:
                            vers.append(g)
                vers.sort(key=self._ver_key, reverse=True)
                mc_box.configure(values=["不限"] + vers)
                pick = want_mc if want_mc in vers else (vers[0] if vers else "不限")
                mc_box.set(pick)
                state["mc"] = "" if pick == "不限" else pick
                lds = []
                for v in vs:
                    for x in v["loaders"]:
                        cn = self.LOADER_CN.get(x, x.title())
                        if cn not in lds:
                            lds.append(cn)
                ld_seg.configure(values=["全部"] + lds)
                pick_ld = want_ld if want_ld in lds else "全部"
                ld_seg.set(pick_ld)
                state["ld"] = pick_ld
                render()

            self._ui(apply)

        import threading as _th
        _th.Thread(target=load, daemon=True).start()

    def _mod_install_ver(self, item, v, dest, label, win=None, kind="mod"):

        """安装指定版本：先检查前置是否已拥有，只补缺失的"""
        status_kind = "pl_status" if kind == "plugin" else "mstatus"

        def say(txt, col):
            cb = getattr(self, "_pick_status_cb", None)
            if cb:
                try:
                    cb(txt, col)
                    return
                except Exception:
                    pass
            self.mod_q.put((status_kind, txt, col))
        f = {"name": v["name"], "url": v["url"]}
        dep_ids = list(v.get("deps") or [])
        mc = v["mc"][0] if v["mc"] else ""
        loader = v["loaders"][0] if v["loaders"] else ""

        def finish():
            if win is not None:
                try:
                    self._ui(win.destroy)
                except Exception:
                    pass

        if not dep_ids:
            threading.Thread(target=lambda: self._download_mod_file(item, f, dest, label),
                             daemon=True).start()
            finish()
            return

        def match_owned(info, pid, jars):
            d = info.get(pid) or {}
            tokens = set()
            for raw in ((d.get("slug") or "") + " " + (d.get("title") or "")).lower().split():
                for part in raw.replace("_", "-").split("-"):
                    if len(part) >= 3:
                        tokens.add(part)
            if not tokens:
                return False
            for jar in jars:
                if sum(1 for tk in tokens if tk in jar) >= max(2, len(tokens) - 1):
                    return True
            return False

        def work():
            try:
                info = modsrc.projects_info(dep_ids)
                try:
                    jars = [x.name.lower() for x in dest.glob("*.jar")]
                except Exception:
                    jars = []
                missing = [pid for pid in dep_ids if not match_owned(info, pid, jars)]
                if not missing:
                    say("前置都已拥有，直接安装本体…", "#3FB950")
                    self._download_mod_file(item, f, dest, label)
                    finish()
                    return
                deps, names = [], []
                for pid in missing:
                    nm = (info.get(pid) or {}).get("title") or "未知前置"
                    deps.append({"project_id": pid, "title": nm})
                    names.append(nm)
                self.mod_q.put(("mod_deps", item, f, deps, names, dest, label, mc, loader))
                finish()
            except Exception as e:
                say(f"❌ {e}", DANGER)
        threading.Thread(target=work, daemon=True).start()

    def _mod_install_quick(self, item):
        src = item["source"]
        mc = self.ms_mc.get().strip()
        loader = self.ms_loader.get()
        if loader == "不限":
            loader = ""
        key = self._cf_key()
        dest, label = self._resolve_target_dir()
        if not dest:
            self.ms_status.configure(text="先选「下载到」的目标", text_color=DANGER)
            return
        self.ms_status.configure(text=f"正在获取「{item['title']}」的下载链接…",
                                 text_color="#E0A800")

        def work():
            try:
                files = modsrc.files(src, item["id"], mc, loader, key)
                if not files:
                    self.mod_q.put(("mstatus",
                                    f"❌ 没有兼容 {mc} / {loader or '任意加载器'} 的文件",
                                    DANGER))
                    return
                f = files[0]
                deps = f.get("deps") or []
                if deps and src == "Modrinth":
                    # 查前置名字
                    names = []
                    for d in deps[:6]:
                        info = modsrc.project_info(d["project_id"])
                        names.append(info["title"])
                        d["title"] = info["title"]
                    self.mod_q.put(("mod_deps", item, f, deps, names, dest, label, mc, loader))
                    return
                self._download_mod_file(item, f, dest, label)
            except Exception as e:
                self.mod_q.put(("mstatus", f"❌ {e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _download_mod_file(self, item, f, dest, label, quiet=False):
        """真正下载并报告结果（后台线程内调用）"""
        try:
            dest.mkdir(parents=True, exist_ok=True)
            out = dest / f["name"]
            if not quiet:
                self.mod_q.put(("mstatus", f"下载 {f['name']} → {label}", "#E0A800"))
            _st = {"t0": time.time(), "last": 0.0, "last_d": 0}

            def _prog(d, t):
                frac = (d / t) if t else 0
                self.mod_q.put(("mprog", frac))
                self._set_global_progress(frac=frac, text=f["name"], done=d, total=t)
                # 每 0.5 秒报一次速度
                now = time.time()
                if now - _st["last"] >= 0.5:
                    dt = now - (_st["t0"] if _st["last"] == 0 else _st["last"])
                    dd = d - _st["last_d"]
                    _st["last"], _st["last_d"] = now, d
                    sp = dd / dt if dt > 0 else 0
                    unit = "MB/s" if sp >= 1048576 else "KB/s"
                    val = sp / 1048576 if sp >= 1048576 else sp / 1024
                    self.mod_q.put(("mstatus",
                                    f"{f['name']}  {d/1048576:.1f}/{t/1048576:.1f} MB  "
                                    f"{val:.1f} {unit}  {frac*100:.0f}%", "#E0A800"))
                elif _st["last"] == 0 and d:
                    _st["t0"] = now

            ok = fastdl.download(f["url"], out, connections=32, progress=_prog)
            if ok:
                self._set_global_progress(frac=1.0, text=f"{f['name']} 下载完成")
                self.mod_q.put(("mstatus",
                                f"✅ {f['name']} 已装到 {label}", "#3FB950"))
            else:
                self.mod_q.put(("mstatus", f"❌ {f['name']} 下载失败", DANGER))
            return ok
        except Exception as e:
            self.mod_q.put(("mstatus", f"❌ {e}", DANGER))
            return False

    def _ask_mod_deps(self, item, f, deps, names, dest, label, mc, loader):
        """弹窗：提示需要前置，并让用户选择"""
        win = ctk.CTkToplevel(self)
        win.title("需要前置模组")
        win.geometry("460x420")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="⚠️ 这个模组需要前置", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color="#E0A800").pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(win, text=f"「{item['title']}」依赖以下前置模组：",
                     anchor="w", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18, pady=(0, 8))

        box = ctk.CTkScrollableFrame(win, fg_color=BG_INPUT, corner_radius=10, height=180)
        box.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        for i, nm in enumerate(names):
            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"• {nm}", anchor="w",
                         font=("Microsoft YaHei", 12),
                         text_color=TEXT_STRONG).pack(side="left", padx=6)

        info = ctk.CTkLabel(win, text="建议选「一起安装」，否则模组会加载失败",
                            font=("Microsoft YaHei", 10), text_color=TEXT_DIM)
        info.pack(pady=(0, 8))

        def do_both():
            win.destroy()
            self._install_with_deps(item, f, deps, dest, label, mc, loader)

        def do_only():
            win.destroy()
            threading.Thread(target=lambda: self._download_mod_file(item, f, dest, label),
                             daemon=True).start()

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(btns, text="一起安装（推荐）", height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 12, "bold"),
                      command=do_both).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="只装本体", height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=do_only).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="取消", height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="right", padx=4)

    def _install_with_deps(self, item, f, deps, dest, label, mc, loader):
        """先装前置，再装本体"""
        def work():
            try:
                for d in deps:
                    try:
                        dfiles = modsrc.files("Modrinth", d["project_id"], mc, loader)
                        if not dfiles:
                            self.mod_q.put(("mstatus",
                                            f"⚠️ 前置 {d.get('title','?')} 没有兼容文件",
                                            "#E0A800"))
                            continue
                        df = dfiles[0]
                        self.mod_q.put(("mstatus",
                                        f"安装前置 {d.get('title','?')}…", "#E0A800"))
                        self._download_mod_file({"title": d.get("title", "")}, df,
                                                dest, label, quiet=True)
                    except Exception as e:
                        self.mod_q.put(("mstatus", f"⚠️ 前置安装失败：{e}", DANGER))
                self._download_mod_file(item, f, dest, label)
            except Exception as e:
                self.mod_q.put(("mstatus", f"❌ {e}", DANGER))
        threading.Thread(target=work, daemon=True).start()

    def _start_mod_icons(self, rows=None, tag="icon"):
        """后台下载图标（模组/整合包/资源包通用）"""
        rows = list(rows if rows is not None else getattr(self, "_mod_rows", []))
        if not rows:
            return
        import tempfile

        def one(idx):
            try:
                url = rows[idx][2].get("icon") or ""
                if not url:
                    return
                p = Path(tempfile.gettempdir()) / f"CL-modicon-{abs(hash(url)) % 100000}.png"
                if not p.exists():
                    if not auth_ms.download_image(url, p):
                        return
                self.mod_q.put((tag, idx, str(p)))
            except Exception:
                pass

        def work():
            from concurrent.futures import ThreadPoolExecutor
            limit = min(len(rows), 15)
            with ThreadPoolExecutor(max_workers=6) as ex:
                list(ex.map(one, range(limit)))
        threading.Thread(target=work, daemon=True).start()

    def _start_mod_translate(self):
        """后台把模组名/简介翻成中文（前 10 条，4 线程并行）"""
        if not getattr(self, "ms_cn", None) or not self.ms_cn.get():
            return
        rows = list(getattr(self, "_mod_rows", []))
        if not rows:
            return
        self.cfg["mod_translate"] = True
        save_cfg(self.cfg)
        limit = min(len(rows), 10)
        self.ms_status.configure(
            text=f"找到 {len(rows)} 个结果，正在翻译前 {limit} 条…",
            text_color="#E0A800")

        def one(idx):
            tlbl, dlbl, item = rows[idx][0], rows[idx][1], rows[idx][2]
            try:
                t_cn = translate.translate(item["title"])
                d_cn = translate.translate(item["desc"]) if idx < 6 else ""
                self.mod_q.put(("trans", idx, t_cn, d_cn, limit))
            except Exception:
                pass

        def work():
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=4) as ex:
                list(ex.map(one, range(limit)))
            self.mod_q.put(("trans_done", len(rows)))
        threading.Thread(target=work, daemon=True).start()

    def _ensure_mod_drain(self):
        """确保 mod_q 与 drain 循环已启动（模组页/整合包页共用）"""
        if getattr(self, "mod_q", None) is None or not hasattr(self, "mod_q"):
            self.mod_q = queue.Queue()
        if not getattr(self, "_mod_drain_on", False):
            self._mod_drain_on = True
            self.after(140, self._drain_mod)

    def _drain_mod(self):
        try:
            while True:
                item = self.mod_q.get_nowait()
                kind = item[0]
                if kind == "mstatus":
                    self.ms_status.configure(text=item[1],
                                             text_color=item[2] if len(item) > 2 else TEXT_DIM)
                elif kind == "mprog":
                    self.ms_status.configure(text=f"下载中 {item[1]*100:.0f}%",
                                             text_color="#E0A800")
                elif kind == "results":
                    self._show_mod_results(item[1])
                elif kind == "trans":
                    _, idx, t_cn, d_cn, total = item
                    rows = getattr(self, "_mod_rows", [])
                    if idx < len(rows):
                        tlbl, dlbl, it = rows[idx][0], rows[idx][1], rows[idx][2]
                        orig = it.get("title", "")
                        if t_cn and t_cn != orig:
                            tlbl.configure(text=f"{orig}（{t_cn}）")
                        if d_cn:
                            dlbl.configure(text=d_cn)
                        self.ms_status.configure(text=f"翻译中… {idx + 1}/{total}",
                                                 text_color="#E0A800")
                elif kind == "mpicon":
                    _, idx, path = item
                    rows = getattr(self, "_mp_rows", [])
                    if idx < len(rows):
                        try:
                            from PIL import Image
                            im = Image.open(path).convert("RGBA")
                            img = ctk.CTkImage(light_image=im, dark_image=im, size=(44, 44))
                            rows[idx][3].configure(image=img, text="")
                            rows[idx][3]._img = img
                            self._keep_img(img)
                        except Exception:
                            pass
                elif kind == "icon":
                    _, idx, path = item
                    rows = getattr(self, "_mod_rows", [])
                    if idx < len(rows):
                        try:
                            from PIL import Image
                            im = Image.open(path).convert("RGBA")
                            img = ctk.CTkImage(light_image=im, dark_image=im, size=(44, 44))
                            rows[idx][3].configure(image=img, text="")
                            rows[idx][3]._img = img
                        except Exception:
                            pass
                elif kind == "mod_deps":
                    self._ask_mod_deps(item[1], item[2], item[3], item[4],
                                       item[5], item[6], item[7], item[8])
                elif kind == "pl_results":
                    self._show_plugin_results(item[1])
                elif kind == "pl_status":
                    self.pl_status.configure(text=item[1],
                                             text_color=item[2] if len(item) > 2 else TEXT_DIM)
                elif kind == "rec_results":
                    self._show_rec_results(item[1], item[2], item[3], item[4], item[5])
                elif kind == "mp_results":
                    self._show_mp_results(item[1])
                elif kind == "mp_status":
                    self.mp_status.configure(text=item[1],
                                             text_color=item[2] if len(item) > 2 else TEXT_DIM)
                elif kind == "mp_refresh":
                    self._refresh_versions()
                elif kind == "mp_done":
                    self._mp_busy = False
                elif kind == "pack_results":
                    self._show_pack_results(item[1], item[2])
                elif kind == "pack_status":
                    box = getattr(self, "_pack_online", {}).get(item[1])
                    if box:
                        box["status"].configure(text=item[2],
                                                text_color=item[3] if len(item) > 3 else TEXT_DIM)
                elif kind == "pack_refresh":
                    self._refresh_packs(item[1])
                elif kind == "trans_done":
                    self.ms_status.configure(text=f"找到 {item[1]} 个结果（中文已翻译）",
                                             text_color="#3FB950")
        except queue.Empty:
            pass
        self.after(140, self._drain_mod)

    def _show_mod_results(self, res):
        self._stop_list_loading(self.ms_list)
        self._set_global_progress(frac=1.0, text="加载完成")
        rows = self._dl_render(self.ms_list, res,
                               install_cb=self._mod_install,
                               install_text="安装", emoji="🧩",
                               status=self.ms_status, kind_hint="结果")
        self._mod_rows = rows
        self._start_mod_icons()
        self._start_mod_translate()

    # ================= 新手提示 =================
    TIPS = {
        "＋ 新建 .minecraft": "创建一个全新的 .minecraft 文件夹\n会自动建好 versions、mods、resourcepacks 等子目录\n适合第一次用的新手",
        "＋ 添加已有 .minecraft": "选择一个你电脑上【已经有】的 .minecraft 文件夹\n只会读取，不会修改里面的任何文件",
        "浏览器": "打开内置的 CL 浏览器\n里面有微软登录、MC 百科、Modrinth 等入口",
        "打开目录": "在文件管理器里打开当前 .minecraft 文件夹",
        "登录": "打开微软登录窗口\n用有 Minecraft 的微软账号登录",
        "启 动 游 戏": "启动下面日志区会实时显示游戏输出\n点一次只能开一个，关掉游戏后才能再点",
        "刷新": "重新读取模组列表\n（手动往 mods 里放文件后点这个）",
        "打开 mods": "在文件管理器里打开当前版本的 mods 文件夹",
        "删除": "把这个模组文件删掉\n删了就找不回来了，删之前想清楚",
        "打开日志文件夹": "打开 logs 文件夹\n每次启动的完整日志都在里面",
    }

    # 「刷新」类按钮：按绑定的命令给不同说明（避免全都一个提示）
    REFRESH_TIP_BY_CMD = {
        "_refresh_versions": "重新扫描当前实例下已安装的版本\n（往 .minecraft 里放了新版本后点）",
        "_board_refresh": "重新拉取在线讨论区的帖子和回复",
        "_refresh_mods": "重新读取 mods 文件夹\n（手动放模组文件后点）",
        "_refresh_servers": "重新加载服务器列表",
        "_refresh_srv_mods": "重新加载服务器模组列表",
        "_refresh_srv_plugins": "重新加载服务器插件列表",
        "_refresh_addresses": "重新检测本机可用地址（局域网 / IPv6 / 公网）",
        "_load_version_list": "重新拉取可下载的版本列表",
        "_refresh_stats": "刷新服务器资源占用数据",
        "_load_srv_versions": "重新拉取可安装的服务端版本",
        "_refresh_mod_targets": "重新扫描可作为安装目标的游戏版本",
        "_refresh_plugin_targets": "重新扫描可作为目标的服务器",
    }

    def _attach_tips(self):
        """只给按钮本身挂提示，避免内部子控件重复触发"""
        seen = set()

        def walk(w):
            try:
                if isinstance(w, ctk.CTkButton):
                    txt = w.cget("text")
                    tip = None
                    # 刷新类按钮：按命令区分
                    if txt.startswith("刷新"):
                        cmd = getattr(w, "_command", None)
                        if cmd is None:
                            try:
                                cmd = w.cget("command")
                            except Exception:
                                cmd = None
                        cname = getattr(cmd, "__name__", "") if cmd else ""
                        tip = self.REFRESH_TIP_BY_CMD.get(cname)
                    tip = tip or self.TIPS.get(txt)
                    if tip and id(w) not in seen:
                        seen.add(id(w))
                        Tooltip(w, tip)
                    return           # 不往按钮内部走
            except Exception:
                pass
            for c in w.winfo_children():
                walk(c)

        walk(self)
    # ================= 实例 =================
    def _register_dnd_late(self):
        try:
            self.after(300, self._register_dnd_all)
        except Exception:
            pass

    def _switch_instance(self, shown):
        for i in self.cfg["instances"]:
            if f"{i['name']}  ·  {i['path']}" == shown:
                self.cfg["current"] = i["path"]
                core.MC_DIR = Path(i["path"])
                save_cfg(self.cfg)
                self._refresh_versions()
                self._refresh_target_lbl()
                return

    def _create_instance(self):
        """创建一个全新的 .minecraft 文件夹"""
        dlg = ctk.CTkInputDialog(text="新建 .minecraft 的完整路径：",
                                 title="新建 .minecraft")
        default = str(Path.home() / "AppData" / "Roaming" / ".minecraft")
        dlg._entry.delete(0, "end")
        dlg._entry.insert(0, default)
        path = dlg.get_input()
        if not path:
            return
        base = Path(path)
        if base.exists() and any(base.iterdir()):
            if not messagebox.askyesno("目录非空", f"{base}\n\n这个目录已经有东西了，仍要在这里创建结构吗？"):
                return
        if not core.create_mc_structure(base, log=lambda m: None):
            messagebox.showerror("失败", "创建目录失败，检查路径是否合法")
            return
        # 注册为实例并切换
        for i in self.cfg["instances"]:
            if Path(i["path"]) == base:
                self.cfg["current"] = str(base)
                core.MC_DIR = base
                save_cfg(self.cfg)
                self._rebuild_instance_menu()
                self._refresh_versions()
                return
        self.cfg["instances"].append({"name": base.name or "新建", "path": str(base)})
        self.cfg["current"] = str(base)
        core.MC_DIR = base
        save_cfg(self.cfg)
        self._rebuild_instance_menu()
        self._refresh_versions()
        messagebox.showinfo("完成", f"已创建：\n{base}")

    def _add_instance(self):
        p = filedialog.askdirectory(title="选择 .minecraft 文件夹")
        if not p:
            return
        base = Path(p)
        if not (base / "versions").exists():
            if not messagebox.askyesno("确认", "这个目录下没有 versions 文件夹，仍要添加吗？"):
                return
        for i in self.cfg["instances"]:
            if Path(i["path"]) == base:
                messagebox.showinfo("提示", "这个实例已经添加过了")
                return
        name = base.parent.name if base.name == ".minecraft" else base.name
        self.cfg["instances"].append({"name": name, "path": str(base)})
        self.cfg["current"] = str(base)
        core.MC_DIR = base
        save_cfg(self.cfg)
        self._rebuild_instance_menu()
        self._refresh_versions()

    def _rebuild_instance_menu(self):
        self.inst_names = [f"{i['name']}  ·  {i['path']}" for i in self.cfg["instances"]]
        self.inst_menu.configure(values=self.inst_names or ["（无实例）"])
        for i in self.cfg["instances"]:
            if i["path"] == self.cfg.get("current"):
                self.inst_var.set(f"{i['name']}  ·  {i['path']}")
                break

    def _switch_mode(self, val):
        self.cfg["mode"] = val
        save_cfg(self.cfg)
        if val == "正版":
            core.MODE = "msa"
        elif val == "第三方":
            core.MODE = "3rd"
        else:
            core.MODE = "offline"
        self._refresh_account()
        # 选第三方但还没登录 → 直接弹登录窗
        if val == "第三方":
            acc = core.load_account()
            if not (acc and acc.get("mode") == "3rd" and acc.get("access_token")):
                self.after(200, self._open_3rd_login)

    def _refresh_account(self):
        acc = core.load_account()
        ok = bool(acc and core.account_valid(acc))
        mode = self.mode_var.get()
        if mode == "正版":
            if ok:
                self.acc_lbl.configure(text=f"✅ {acc['name']}", text_color="#3FB950")
            else:
                self.acc_lbl.configure(text="未登录或已过期，点右侧登录", text_color="#E5484D")
        elif mode == "第三方":
            if acc and acc.get("mode") == "3rd" and acc.get("access_token"):
                site = acc.get("server_name") or "第三方"
                self.acc_lbl.configure(text=f"✅ {acc.get('name','?')}（{site}）",
                                       text_color="#3FB950")
            else:
                self.acc_lbl.configure(text="未登录第三方账号，点右侧登录", text_color="#E5484D")
        else:
            self.acc_lbl.configure(text="离线模式（仅本地）", text_color=TEXT_DIM)

    def _register_dnd_all(self):
        """把主窗口里所有控件都注册为拖放目标（否则拖到子控件上没反应）"""
        if not _HAS_DND:
            return
        n = 0

        def walk(w):
            nonlocal n
            try:
                w.drop_target_register(DND_ALL)
                w.dnd_bind("<<Drop>>", self._on_drop)
                n += 1
            except Exception:
                pass
            try:
                for c in w.winfo_children():
                    walk(c)
            except Exception:
                pass

        try:
            walk(self)
            self._dnd_count = n
        except Exception:
            pass

    def _import_account_file(self):
        """手动选择账号文件（拖拽失败时的兜底）"""
        from tkinter import filedialog
        p = filedialog.askopenfilename(
            title="选择账号文件",
            filetypes=[("账号文件", "*.json *.txt"), ("所有文件", "*.*")])
        if p:
            self._handle_account_file(p)

    def _on_drop(self, event):
        """拖入内容：
        · authlib-injector:yggdrasil-server:<url>  → 识别为第三方服务器
        · 账号文件（.json/.txt）                    → 确认登录
        · authlib-injector.jar                     → 安装
        """
        import re
        raw = (getattr(event, "data", "") or "").strip()
        # 记录原始内容，便于排查（logs/drop_raw.txt）
        try:
            from pathlib import Path as _P
            import datetime as _dt
            _log_dir = _P(r"D:\CL-Launcher\logs")
            _log_dir.mkdir(exist_ok=True)
            with open(_log_dir / "drop_raw.txt", "a", encoding="utf-8") as f:
                f.write(f"[{_dt.datetime.now():%H:%M:%S}] {raw!r}\n")
        except Exception:
            pass
        if not raw:
            return

        # ---- 情况 A：authlib-injector 链接（LittleSkin 的"拖到启动器"）----
        if "authlib-injector:" in raw:
            self._handle_authlib_link(raw)
            return

        # ---- 情况 B：纯 URL ----
        m = re.search(r"https?://[^\s\]}]+", raw)
        if m and (".json" not in m.group(0)) and ("{" not in raw[:2]):
            api = m.group(0).rstrip("/")
            if "/api/yggdrasil" in api or "yggdrasil" in api:
                self._handle_authlib_link(
                    "authlib-injector:yggdrasil-server:" + api)
                return

        # ---- 情况 C：文件路径 ----
        paths = re.findall(r"\{([^}]+)\}|(\S+)", raw)
        files = [a or b for a, b in paths]
        if not files:
            self._log(f"无法识别的拖入内容：{raw[:60]}")
            return
        self._handle_account_file(files[0])

    def _remember_3rd(self, api: str, user: str, pwd: str):
        """本机记住第三方账号（仅存本机）"""
        try:
            import base64
            saved = self.cfg.get("saved_accounts") or {}
            saved[api.rstrip("/")] = {
                "username": user,
                "password": base64.b64encode(pwd.encode("utf-8")).decode("ascii"),
            }
            self.cfg["saved_accounts"] = saved
            save_cfg(self.cfg)
        except Exception:
            pass

    def _get_saved_3rd(self, api: str):
        import base64
        saved = (self.cfg.get("saved_accounts") or {}).get(api.rstrip("/"))
        if not saved:
            return None
        try:
            pwd = base64.b64decode(saved.get("password", "")).decode("utf-8")
            return saved.get("username"), pwd
        except Exception:
            return None

    def _auto_login_3rd(self, api: str, user: str, pwd: str):
        """用记住的账号直接登录"""
        import auth3rd
        self._log(f"正在用已保存的账号登录 {api}…")
        self.acc_lbl.configure(text="登录中…", text_color="#E0A800")

        def work():
            try:
                acc = auth3rd.authenticate(api, user, pwd)
                core.save_account(acc)
                core.MODE = "3rd"
                self.cfg["mode"] = "第三方"
                save_cfg(self.cfg)
                self._ui(lambda: self.mode_var.set("第三方"))
                self._ui(self._refresh_account)
                self.q.put(f"✅ 已自动登录：{acc['name']}（{acc.get('server_name','')}）")
            except Exception as e:
                msg = str(e)
                if "401" in msg or "403" in msg:
                    msg = "保存的密码失效了，请手动重新登录"
                self.q.put(f"❌ 自动登录失败：{msg}")
                self._ui(self._refresh_account)
                self._ui(lambda: self._open_3rd_login(preset={"api": api}))
        threading.Thread(target=work, daemon=True).start()

    def _handle_authlib_link(self, raw):
        """解析 authlib-injector:yggdrasil-server:<encodeURIComponent(url)>"""
        import re
        from urllib.parse import unquote
        m = re.search(r"authlib-injector:yggdrasil-server:(\S+)", raw)
        if not m:
            self._log(f"链接格式不对：{raw[:80]}")
            return
        url = unquote(m.group(1).strip())
        if not url.startswith("http"):
            self._log(f"链接里的地址无效：{url[:80]}")
            return
        self._log(f"识别到外置登录服务器：{url}")
        self.cfg["yggdrasil_api"] = url
        self.cfg["mode"] = "第三方"
        save_cfg(self.cfg)
        try:
            self.mode_var.set("第三方")
            core.MODE = "3rd"
        except Exception:
            pass
        # 有记住的账号 → 直接问要不要自动登录
        saved = self._get_saved_3rd(url)
        if saved:
            user, pwd = saved
            if messagebox.askyesno(
                    "自动登录",
                    f"已记住这个服务器的账号：\n\n  {user}\n  {url}\n\n"
                    "直接用这个账号登录吗？（选否 = 手动输入）"):
                self._auto_login_3rd(url, user, pwd)
                return

        # 没有记住的账号，提示去登录
        ok = messagebox.askyesno(
            "识别到外置登录",
            f"已识别外置登录服务器：\n\n  {url}\n\n"
            "现在打开登录窗口，输入这个服务器上的账号密码吗？")
        if ok:
            self._open_3rd_login(preset={"api": url})
        else:
            self._log("已记录服务器地址，你可以随时点「登录」")

    def _handle_account_file(self, path):
        """处理一个拖入/选择的文件"""
        name = Path(path).name.lower()

        # 快捷方式：解析出指向的文件再处理
        if name.endswith(".lnk"):
            resolved = self._resolve_lnk(path)
            if resolved:
                self._log(f"快捷方式指向：{resolved}")
                path = resolved
                name = Path(path).name.lower()
            else:
                self._log("无法解析这个快捷方式（可能已失效）")
                return

        # authlib-injector.jar：直接装到启动器目录
        if name.endswith(".jar") and "authlib" in name:
            try:
                import shutil
                dst = apppaths.app_dir() / "authlib-injector.jar"
                shutil.copy2(path, dst)
                self._log(f"✅ 已安装 authlib-injector：{dst.name}")
                messagebox.showinfo("安装成功",
                                    "authlib-injector.jar 已就位。\n"
                                    "第三方登录启动时会自动注入皮肤。")
            except Exception as e:
                self._log(f"❌ 安装 authlib-injector 失败：{e}")
            return

        # 账号文件
        try:
            import auth3rd
            info = auth3rd.parse_drop_file(path)
        except Exception as e:
            self._log(f"拖入文件解析失败：{e}")
            return
        if not info:
            messagebox.showwarning(
                "无法识别",
                f"这个文件里没有账号信息：\n{Path(path).name}\n\n"
                "支持的格式：\n· JSON：{\"api\":\"…\",\"username\":\"…\",\"password\":\"…\"}\n"
                "· 文本：第一行服务器地址，第二行邮箱，第三行密码")
            return

        site = "LittleSkin" if "littleskin" in (info.get("api") or "").lower() else "第三方服务器"
        who = info.get("name") or info.get("username") or "未知账号"
        ok = messagebox.askyesno(
            "确认登录",
            f"检测到账号信息：\n\n"
            f"  账号：{who}\n"
            f"  服务器：{site}\n"
            f"  {info.get('api','')}\n\n"
            f"要用这个账号登录启动器吗？")
        if not ok:
            self._log("已取消拖入登录")
            return

        self._log(f"正在用拖入的账号登录 {site}…")
        self.acc_lbl.configure(text="登录中…", text_color="#E0A800")

        def work():
            try:
                import auth3rd, json as _json
                if info.get("mode") == "3rd-token" and info.get("access_token"):
                    acc = {"mode": "3rd", "api": info.get("api"),
                           "access_token": info["access_token"],
                           "client_token": info.get("client_token", ""),
                           "name": info.get("name", who),
                           "uuid": info.get("uuid", "")}
                else:
                    acc = auth3rd.authenticate(info["api"], info["username"], info["password"])
                core.save_account(acc)
                core.MODE = "3rd"
                self.cfg["mode"] = "第三方"
                save_cfg(self.cfg)
                self._ui(lambda: self.mode_var.set("第三方"))
                self._ui(self._refresh_account)
                self.q.put(f"✅ 拖入登录成功：{acc['name']}")
            except Exception as e:
                msg = str(e)
                if "401" in msg or "403" in msg:
                    msg = "账号或密码错误"
                self.q.put(f"❌ 拖入登录失败：{msg}")
                self._ui(self._refresh_account)
        threading.Thread(target=work, daemon=True).start()

    def _export_account_file(self):
        """导出账号：可选保存路径 + 可创建桌面快捷方式（快捷方式也能拖入登录）"""
        acc = core.load_account("3rd")
        if not acc or not acc.get("access_token"):
            messagebox.showinfo(
                "没有可导出的账号",
                "当前没有登录第三方账号（LittleSkin 等）。\n\n"
                "微软账号不支持导出（token 只在授权设备有效），\n"
                "换电脑重新点「登录」授权即可。")
            return

        name = acc.get("name") or "account"
        site = acc.get("server_name") or "3rd"
        default_name = f"CL账号-{site}-{name}.json"
        desktop = Path.home() / "Desktop"
        if not desktop.exists():
            desktop = Path.home()
        default_path = str(desktop / default_name)

        win = ctk.CTkToplevel(self)
        win.title("导出账号文件")
        win.geometry("580x340")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="导出账号文件", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=20, pady=(16, 2))
        ctk.CTkLabel(win, text=f"{site} · {name}", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color="#3FB950").pack(fill="x", padx=20, pady=(0, 10))

        ctk.CTkLabel(win, text="保存位置", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=20)
        prow = ctk.CTkFrame(win, fg_color="transparent")
        prow.pack(fill="x", padx=20, pady=(2, 8))
        path_var = ctk.StringVar(value=default_path)
        ctk.CTkEntry(prow, textvariable=path_var, height=30).pack(
            side="left", fill="x", expand=True)

        def browse():
            from tkinter import filedialog
            p = filedialog.asksaveasfilename(
                parent=win, title="选择保存位置", defaultextension=".json",
                initialfile=default_name, initialdir=str(desktop),
                filetypes=[("账号文件", "*.json")])
            if p:
                path_var.set(p)
        ctk.CTkButton(prow, text="浏览…", width=64, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=browse).pack(side="left", padx=(6, 0))

        sc_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(win, text="在桌面创建快捷方式（拖进启动器也能登录）",
                        variable=sc_var, checkbox_width=18, checkbox_height=18,
                        font=("Microsoft YaHei", 11), fg_color=ACCENT).pack(
            fill="x", padx=20, pady=(4, 4))
        ctk.CTkLabel(win, text="⚠️ 文件含登录凭证，别人拿到就能登录你的账号，请勿外传",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color="#E0A800").pack(fill="x", padx=20, pady=(0, 6))

        status = ctk.CTkLabel(win, text="", anchor="w",
                              font=("Microsoft YaHei", 10), text_color=TEXT_DIM)
        status.pack(fill="x", padx=20)

        def do_export():
            p = path_var.get().strip()
            if not p:
                status.configure(text="请选择保存位置", text_color="#E5484D")
                return
            try:
                target = Path(p)
                target.parent.mkdir(parents=True, exist_ok=True)
                import json as _json
                payload = {
                    "api": acc.get("api", ""),
                    "accessToken": acc.get("access_token", ""),
                    "clientToken": acc.get("client_token", ""),
                    "name": acc.get("name", ""),
                    "uuid": acc.get("uuid", ""),
                    "_note": "CL 启动器导出的账号文件；拖进启动器窗口即可登录",
                }
                target.write_text(_json.dumps(payload, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
                self._log(f"账号文件已导出：{target}")
            except Exception as e:
                status.configure(text=f"导出失败：{e}", text_color="#E5484D")
                return

            msg = f"✅ 已导出到：\n{target}"
            if sc_var.get():
                lnk = self._make_account_shortcut(target, desktop)
                if lnk:
                    msg += (f"\n\n✅ 桌面快捷方式已创建：\n{lnk.name}\n"
                            "把这个快捷方式拖进启动器窗口也能登录")
                    self._log(f"快捷方式已创建：{lnk.name}")
                else:
                    msg += "\n\n⚠️ 快捷方式创建失败（可以直接拖那个 json 文件）"
            win.destroy()
            messagebox.showwarning("导出成功", msg + "\n\n⚠️ 含登录凭证，请勿外传")

        brow = ctk.CTkFrame(win, fg_color="transparent")
        brow.pack(fill="x", padx=20, pady=(10, 14))
        ctk.CTkButton(brow, text="导出", width=110, height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 12, "bold"),
                      command=do_export).pack(side="left")
        ctk.CTkButton(brow, text="取消", width=80, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="left", padx=8)

    def _make_account_shortcut(self, target_file, desktop=None):
        """创建桌面快捷方式（指向导出的账号 json）"""
        try:
            import subprocess
            desktop = desktop or (Path.home() / "Desktop")
            lnk = Path(desktop) / (Path(target_file).stem + ".lnk")
            ps = (
                f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
                f"$s.TargetPath='{target_file}';"
                f"$s.WorkingDirectory='{Path(target_file).parent}';"
                f"$s.Description='CL 启动器账号（拖入即可登录）';"
                f"$s.Save()"
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, timeout=20,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            return lnk if lnk.exists() else None
        except Exception:
            return None

    def _resolve_lnk(self, lnk_path):
        """解析 Windows 快捷方式指向的目标"""
        try:
            import subprocess
            ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%s');"
                  "$s.TargetPath" % lnk_path)
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                               capture_output=True, timeout=15,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = (r.stdout or b"").decode("utf-8", "replace").strip()
            return out if out else None
        except Exception:
            return None

    def _logout_all(self):
        """退出所有账号并清除本机凭据（发布前用这个）"""
        if not messagebox.askyesno(
                "退出全部账号",
                "会清除：\n"
                "· 微软正版账号（account_msa.json）\n"
                "· 第三方账号（account_3rd.json）\n"
                "· 记住的账号密码（saved_accounts）\n"
                "· 讨论区登录状态（board_ids.json）\n\n"
                "确定吗？"):
            return
        removed = []
        try:
            for p in list(core.ACCOUNT_PATHS.values()):
                if p.exists():
                    p.unlink()
                    removed.append(p.name)
            for name in ("account.json", "account.json.migrated", "board_ids.json"):
                f = core.ACCOUNT_DIR / name
                if f.exists():
                    f.unlink()
                    removed.append(name)
        except Exception as e:
            self._log(f"清理失败：{e}")
        self.cfg.pop("saved_accounts", None)
        self.cfg.pop("board_account", None)
        self.cfg["board_identity"] = "official"
        if self.mode_var.get() in ("正版", "第三方"):
            self.mode_var.set("离线")
            self._switch_mode("离线")
        save_cfg(self.cfg)
        self._refresh_account()
        self._refresh_board_identity_label()
        self._log(f"已退出全部账号，清理了 {len(removed)} 个文件：{', '.join(removed) or '无'}")
        messagebox.showinfo("已清理",
                            "所有账号已退出。\n\n现在这个目录可以安全打包/分享：\n"
                            "· exe 不含账号\n· 配置里也没有凭据")

    def _ms_logout(self):
        """退出微软账号：清 token，回离线；讨论区正版身份同时失效"""
        acc = core.load_account("msa")
        if not acc:
            messagebox.showinfo("未登录", "当前没有微软账号可退出。")
            return
        if not messagebox.askyesno("退出登录",
                                   f"确定退出微软账号 {acc.get('name','?')} 吗？\n\n"
                                   "· 需要重新授权才能再用正版启动\n"
                                   "· 讨论区的正版身份（✔）会一起失效"):
            return
        try:
            p = core.ACCOUNT_PATHS["msa"]
            if p.exists():
                p.unlink()
        except Exception as e:
            messagebox.showerror("退出失败", str(e))
            return
        if self.mode_var.get() == "正版":
            self.mode_var.set("离线")
            self._switch_mode("离线")
        self._refresh_account()
        self._refresh_board_identity_label()
        self._log("已退出微软账号")
        self._board_refresh()

    def _login_any(self):
        """按当前模式选择登录方式"""
        if self.mode_var.get() == "第三方":
            self._open_3rd_login()
        else:
            self._ms_login()

    def _dl_set_progress(self, frac, text="下载中"):
        """更新下载页进度条 + 状态文字（同时同步底部总进度/悬浮球）"""
        try:
            self._set_global_progress(frac=frac, text=text)
        except Exception:
            pass
        def apply():
            try:
                if hasattr(self, "dl_progress"):
                    self.dl_progress.set(max(0.0, min(1.0, frac)))
                if hasattr(self, "dl_status"):
                    self.dl_status.configure(text=f"{text}  ({frac*100:.1f}%)",
                                             text_color=TEXT_SUB)
            except Exception:
                pass
        self._ui(apply)

    def _install_sunrise(self):
        """下载并静默安装 Sunrise 启动器"""
        import sunrise as _sun
        if _sun.find_install():
            if not messagebox.askyesno("已安装",
                                       "检测到已经装了 Sunrise。\n要重新下载安装吗？"):
                return
        # 已有安装包就不重复下载
        _setup_cached = (apppaths.app_dir() / "downloads" / "sunrise-launcher-setup.exe")
        _cached = _setup_cached.exists() and _setup_cached.stat().st_size > 50 * 1024 * 1024

        win = ctk.CTkToplevel(self)
        win.title("安装 Rust 版")
        win.geometry("460x300")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="安装 Sunrise（Rust 版）", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=20, pady=(16, 4))
        ctk.CTkLabel(win, anchor="w", justify="left", wraplength=410,
                     text=(f"安装包已存在（{_setup_cached.stat().st_size//1024//1024} MB），跳过下载。"
                           if _cached else
                           "将从国内加速节点下载安装包（约 72MB，1~3 分钟）。"),
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(fill="x", padx=20, pady=(0, 8))

        silent_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(win, text="静默安装（快，但可能被 Defender 拦）",
                        variable=silent_var, checkbox_width=18, checkbox_height=18,
                        font=("Microsoft YaHei", 10), fg_color=ACCENT).pack(fill="x", padx=20)
        ctk.CTkLabel(win, anchor="w", justify="left", wraplength=410,
                     text="不勾选 = 弹出官方安装界面，你能看到装到哪、是否被拦（推荐）",
                     font=("Microsoft YaHei", 9),
                     text_color=TEXT_DIM).pack(fill="x", padx=20, pady=(2, 10))

        choice = {"go": False}

        def start():
            choice["go"] = True
            win.destroy()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(4, 0))
        ctk.CTkButton(row, text="开始", width=110, height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=start).pack(side="left")
        ctk.CTkButton(row, text="取消", width=80, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=win.destroy).pack(side="left", padx=8)

        win.wait_window()
        if not choice["go"]:
            return
        _silent = bool(silent_var.get())

        self._log("开始下载 Sunrise 安装包…")
        self._dl_write("==== Rust 版（Sunrise）安装开始 ====")
        self._dl_set_progress(0.0, "Rust 版准备下载")

        def work():
            try:
                dl_dir = apppaths.app_dir() / "downloads"
                last = {"pct": -1}

                def prog(done, total):
                    if total:
                        pct = int(done * 100 / total)
                        frac = done / total
                        # 进度条每 1% 更新，日志每 5% 记一行
                        self._dl_set_progress(
                            frac, f"Rust 版下载 {done//1024//1024}/{total//1024//1024} MB")
                        if pct - last["pct"] >= 5:
                            last["pct"] = pct
                            msg = f"下载 {pct}%  ({done//1024//1024}/{total//1024//1024} MB)"
                            self.q.put(f"[Rust] {msg}")
                            self._ui(lambda m=msg: self._dl_write(f"[Rust] {m}"))

                def rust_log(m):
                    self.q.put(f"[Rust] {m}")
                    self._ui(lambda mm=m: self._dl_write(f"[Rust] {mm}"))

                setup = _sun.download_setup(dl_dir, log=rust_log, progress=prog)
                self._dl_set_progress(1.0, "下载完成，正在安装")
                if _silent:
                    rust_log("静默安装中（约 10~30 秒）…")
                else:
                    rust_log("安装界面已打开，请在窗口里完成安装…（装完这里会自动继续）")
                code = _sun.run_installer(setup, log=rust_log, silent=_silent)
                info = _sun.find_install()
                if info:
                    self.cfg["sunrise_dir"] = str(info["dir"])
                    save_cfg(self.cfg)
                    self.q.put(f"[Rust] ✅ 安装成功：{info['dir']}")
                    self._ui(lambda: messagebox.showinfo(
                        "安装完成",
                        f"Sunrise 已安装到：\n{info['dir']}\n\n"
                        "现在可以点「用启动器启动」直接进游戏。"))
                else:
                    self.q.put(f"[Rust] ⚠️ 安装程序退出码 {code}，但没找到安装目录，正在深扫…")
                    self._dl_set_progress(0.0, "")
                    info2 = _sun.scan_install()
                    if info2:
                        self.cfg["sunrise_dir"] = str(info2["dir"])
                        save_cfg(self.cfg)
                        self.q.put(f"[Rust] ✅ 深扫找到：{info2['dir']}")
                        self._ui(lambda d=info2["dir"]: messagebox.showinfo(
                            "找到安装位置",
                            f"Sunrise 装在：\n{d}\n\n现在可以点「用启动器启动」了。"))
                    else:
                        self.q.put("[Rust] 深扫也没找到（可能被杀软拦了，或安装取消）")
                        self._ui(self._sunrise_install_failed_dialog)
            except Exception as e:
                self.q.put(f"[Rust] ❌ 安装失败：{e}")
                self._dl_set_progress(0.0, "Rust 版下载失败")
        threading.Thread(target=work, daemon=True).start()

    def _sunrise_install_failed_dialog(self):
        """安装后没找到主程序：给出可操作选项"""
        win = ctk.CTkToplevel(self)
        win.title("没找到 Sunrise 主程序")
        win.geometry("480x300")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="没找到 Sunrise 主程序", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color="#E0A800").pack(fill="x", padx=20, pady=(16, 4))
        ctk.CTkLabel(win, anchor="w", justify="left", wraplength=430,
                     text="常见原因：\n"
                          "· 安装被 Windows Defender 拦截（Rust 程序未签名）\n"
                          "· 安装时点了取消\n"
                          "· 装到了我们没扫到的位置",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(fill="x", padx=20)

        def open_setup():
            d = apppaths.app_dir() / "downloads" / "sunrise-launcher-setup.exe"
            if d.exists():
                import subprocess
                subprocess.Popen([str(d)], cwd=str(d.parent))
                self._log("已打开安装包（不再静默，会显示安装界面）")
            else:
                messagebox.showinfo("找不到安装包", "安装包不在 downloads 里，重新点「一键安装」")
            win.destroy()

        def open_site():
            self._open_url("https://playsunrise.net/download")
            win.destroy()

        def pick_dir():
            from tkinter import filedialog
            d = filedialog.askdirectory(title="选择 Sunrise 安装目录")
            if not d:
                return
            win.destroy()
            info = {"dir": Path(d), "client": Path(d) / "sunrise-client.exe"}
            # 目录里任意 exe 也算
            exes = list(Path(d).glob("*.exe"))
            if not exes:
                messagebox.showwarning("目录不对", "这个目录里没有任何 exe。")
                return
            self.cfg["sunrise_dir"] = d
            save_cfg(self.cfg)
            self._log(f"已记录 Sunrise 目录：{d}")
            messagebox.showinfo("已记录", f"已保存：\n{d}\n\n现在可以点「用启动器启动」。")

        def rescan():
            try:
                import sunrise as _s
                info = _s.scan_install(6)
                if info:
                    self.cfg["sunrise_dir"] = str(info["dir"])
                    save_cfg(self.cfg)
                    win.destroy()
                    messagebox.showinfo("找到了", f"Sunrise 在：\n{info['dir']}")
                else:
                    messagebox.showinfo("还是没找到", "换个办法：手动选目录，或打开安装包重装。")
            except Exception as e:
                messagebox.showerror("扫描失败", str(e))

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=20, pady=(14, 0))
        ctk.CTkButton(row, text="重新安装", width=100, height=32, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=open_setup).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="手动选目录", width=100, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=pick_dir).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="重新扫描", width=100, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=rescan).pack(side="left")

        ctk.CTkButton(win, text="去官网下载", width=120, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=open_site).pack(padx=20, pady=(10, 0), anchor="w")
        ctk.CTkButton(win, text="关闭", width=80, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=win.destroy).pack(padx=20, pady=(6, 12), anchor="e")

    def _launch_sunrise(self):
        """打开 Sunrise（Rust 版）。就绪时直接进游戏，否则打开它的界面"""
        def say(msg):
            self._ui(lambda m=msg: self._log(m))
            self._ui(lambda m=msg: self._dl_write(m))

        try:
            import sunrise_cli as _cli
        except Exception as e:
            messagebox.showerror("缺少模块", str(e))
            return

        exe = _cli.find_launcher()
        if not exe:
            from tkinter import filedialog
            say("[Rust] 没找到 sunrise-launcher.exe")
            messagebox.showinfo("找不到 Sunrise", "请选择 Sunrise 安装目录（里面有 sunrise-launcher.exe）")
            d = filedialog.askdirectory(title="选择 Sunrise 安装目录")
            if not d:
                return
            cand = Path(d) / "sunrise-launcher.exe"
            if not cand.exists():
                hits = list(Path(d).glob("*sunrise*.exe"))
                if not hits:
                    messagebox.showwarning("目录不对", "这里没有 sunrise-launcher.exe")
                    return
                cand = hits[0]
            exe = cand
            self.cfg["sunrise_dir"] = str(Path(d))
            save_cfg(self.cfg)

        say(f"==== Rust 版 ====")
        say(f"[Rust] 启动器：{exe}")

        # 先看是否就绪（这两个查询很快）
        try:
            signed = _cli.account_signed_in(exe)
            installed = _cli.version_installed(exe)
        except Exception as e:
            signed = installed = False
            say(f"[Rust] 状态检查失败：{e}")

        say(f"[Rust] 已登录微软账号：{'是' if signed else '否'} | 已安装构建：{'是' if installed else '否'}")

        if signed and installed:
            say("[Rust] 就绪，直接启动游戏…")
            self.launch_btn.configure(state="disabled", text="Rust 启动中…")

            def work():
                try:
                    code, _ = _cli.run_stream(exe, ["play", "--json"],
                                              on_line=say, timeout=60 * 60 * 6)
                    say(f"[Rust] 游戏结束（退出码 {code}）")
                except Exception as e:
                    say(f"[Rust] ❌ {e}")
                    self._ui(lambda: _cli.open_gui(exe))
                finally:
                    self._ui(lambda: self.launch_btn.configure(state="normal", text="启 动 游 戏"))
            threading.Thread(target=work, daemon=True).start()
        else:
            say("[Rust] 未就绪，打开 Sunrise 界面（在里面装版本/登录）")
            try:
                _cli.open_gui(exe)
                say("[Rust] 已打开 Sunrise")
                messagebox.showinfo(
                    "已打开 Sunrise",
                    "还需要在 Sunrise 里完成一次设置：\n\n"
                    + ("· 登录微软账号（要拥有 Java 版）\n" if not signed else "")
                    + ("· 下载安装一个游戏版本\n" if not installed else "")
                    + "\n完成后回到启动器再点「用启动器启动」，就会直接进游戏。")
            except Exception as e:
                say(f"[Rust] 打开失败：{e}")
                messagebox.showerror("打开失败", str(e))

    def _open_ext_programs(self):
        """外部程序启动项（Horizon / 其他非 Java 程序）"""
        progs = self.cfg.get("ext_programs") or []
        win = ctk.CTkToplevel(self)
        win.title("外部程序")
        win.geometry("560x420")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="外部程序启动项", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=18, pady=(16, 2))
        ctk.CTkLabel(win, text="用来启动不是 Java 版的程序（比如 Rust 版 Horizon）",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=18, pady=(0, 8))

        lst = ctk.CTkScrollableFrame(win, fg_color=BG_CARD, corner_radius=10)
        lst.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        def render():
            for w in lst.winfo_children():
                w.destroy()
            items = self.cfg.get("ext_programs") or []
            if not items:
                ctk.CTkLabel(lst, text="还没有添加。点下面「添加程序」，选它的 exe 即可",
                             font=("Microsoft YaHei", 11),
                             text_color=TEXT_FAINT).pack(pady=24)
                return
            for i, it in enumerate(items):
                row = ctk.CTkFrame(lst, fg_color=BG_INPUT, corner_radius=8)
                row.pack(fill="x", padx=4, pady=3)
                ctk.CTkLabel(row, text=it.get("name", "?"), anchor="w",
                             font=("Microsoft YaHei", 11, "bold"),
                             text_color=TEXT_STRONG).pack(side="left", padx=10)
                ctk.CTkLabel(row, text=it.get("path", "")[:46], anchor="w",
                             font=("Consolas", 9),
                             text_color=TEXT_DIM).pack(side="left", padx=6)

                def launch(p=it.get("path")):
                    try:
                        import subprocess
                        subprocess.Popen([p], cwd=str(Path(p).parent),
                                         creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
                        self._log(f"已启动外部程序：{p}")
                    except Exception as e:
                        self._log(f"启动失败：{e}")

                def remove(idx=i):
                    items2 = self.cfg.get("ext_programs") or []
                    if 0 <= idx < len(items2):
                        items2.pop(idx)
                        self.cfg["ext_programs"] = items2
                        save_cfg(self.cfg)
                        render()

                ctk.CTkButton(row, text="启动", width=56, height=24, corner_radius=6,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 9),
                              command=launch).pack(side="right", padx=6)
                ctk.CTkButton(row, text="删除", width=52, height=24, corner_radius=6,
                              fg_color=BG_BTN, hover_color="#3A1D1F", text_color="#E5484D",
                              font=("Microsoft YaHei", 9),
                              command=remove).pack(side="right")

        def add():
            from tkinter import filedialog
            p = filedialog.askopenfilename(
                parent=win, title="选择程序",
                filetypes=[("程序", "*.exe"), ("所有文件", "*.*")])
            if not p:
                return
            items = self.cfg.get("ext_programs") or []
            items.append({"name": Path(p).stem, "path": p})
            self.cfg["ext_programs"] = items
            save_cfg(self.cfg)
            render()
            self._log(f"已添加外部程序：{Path(p).name}")

        render()
        brow = ctk.CTkFrame(win, fg_color="transparent")
        brow.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(brow, text="添加程序", width=110, height=32, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=add).pack(side="left")
        ctk.CTkButton(brow, text="关闭", width=80, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=win.destroy).pack(side="right")

    def _open_3rd_login(self, preset=None):
        """第三方（Yggdrasil / LittleSkin）登录窗口"""
        import auth3rd

        win = ctk.CTkToplevel(self)
        win.title("第三方登录")
        win.geometry("460x350")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="第三方账号登录", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=20, pady=(16, 2))
        ctk.CTkLabel(win, text="支持 LittleSkin 及任意 Yggdrasil 服务器",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=20, pady=(0, 10))

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="x", padx=20)
        ctk.CTkLabel(body, text="服务器", anchor="w", width=60,
                     font=("Microsoft YaHei", 11)).pack(side="left")
        _default_api = ((preset or {}).get("api")
                        or self.cfg.get("yggdrasil_api")
                        or auth3rd.DEFAULT_API)
        api_var = ctk.StringVar(value=_default_api)
        ctk.CTkEntry(body, textvariable=api_var, height=30).pack(side="left", fill="x", expand=True)

        preset_row = ctk.CTkFrame(win, fg_color="transparent")
        preset_row.pack(fill="x", padx=20, pady=(6, 0))
        for name, url in auth3rd.PRESETS.items():
            if "example" in url:
                continue
            ctk.CTkButton(preset_row, text=name, width=110, height=24, corner_radius=6,
                          fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                          font=("Microsoft YaHei", 9),
                          command=lambda u=url: api_var.set(u)).pack(side="left", padx=(0, 6))

        r1 = ctk.CTkFrame(win, fg_color="transparent")
        r1.pack(fill="x", padx=20, pady=(10, 0))
        ctk.CTkLabel(r1, text="邮箱/用户名", anchor="w", width=78,
                     font=("Microsoft YaHei", 11)).pack(side="left")
        user_entry = ctk.CTkEntry(r1, height=30)
        user_entry.pack(side="left", fill="x", expand=True)

        r2 = ctk.CTkFrame(win, fg_color="transparent")
        r2.pack(fill="x", padx=20, pady=(8, 0))
        ctk.CTkLabel(r2, text="密码", anchor="w", width=78,
                     font=("Microsoft YaHei", 11)).pack(side="left")
        pwd_entry = ctk.CTkEntry(r2, height=30, show="*")
        pwd_entry.pack(side="left", fill="x", expand=True)

        rem_row = ctk.CTkFrame(win, fg_color="transparent")
        rem_row.pack(fill="x", padx=20, pady=(6, 0))
        rem_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(rem_row, text="记住账号（仅本机，下次拖入自动登录）",
                        variable=rem_var, checkbox_width=16, checkbox_height=16,
                        font=("Microsoft YaHei", 10), fg_color=ACCENT).pack(side="left")

        status = ctk.CTkLabel(win, text="", anchor="w", font=("Microsoft YaHei", 10),
                              text_color=TEXT_DIM)
        status.pack(fill="x", padx=20, pady=(10, 0))

        def do_login():
            api = api_var.get().strip()
            user = user_entry.get().strip()
            pwd = pwd_entry.get()
            if not api.startswith("http"):
                status.configure(text="服务器地址要以 http(s):// 开头", text_color="#E5484D")
                return
            if not user or not pwd:
                status.configure(text="请填写邮箱/用户名和密码", text_color="#E5484D")
                return
            status.configure(text="登录中…", text_color="#E0A800")
            btn.configure(state="disabled")

            def work():
                try:
                    acc = auth3rd.authenticate(api, user, pwd)
                    import json as _json
                    core.save_account(acc)
                    core.MODE = "3rd"
                    self.cfg["mode"] = "第三方"
                    save_cfg(self.cfg)
                    self._ui(lambda: self.mode_var.set("第三方"))
                    self._ui(self._refresh_account)
                    self.q.put(f"✅ 第三方登录成功：{acc['name']}（{acc.get('server_name','')}）")
                    self._ui(win.destroy)
                    if rem_var.get():
                        self._remember_3rd(api, user, pwd)
                except Exception as e:
                    msg = str(e)
                    if "401" in msg or "403" in msg:
                        msg = "账号或密码错误"
                    elif "timed out" in msg or "Timeout" in msg:
                        msg = "连接超时，检查网络或服务器地址"
                    self.q.put(f"❌ 第三方登录失败：{msg}")
                    self._ui(lambda: status.configure(text=f"❌ {msg}", text_color="#E5484D"))
                    self._ui(lambda: btn.configure(state="normal"))
            threading.Thread(target=work, daemon=True).start()

        btn = ctk.CTkButton(win, text="登录", height=34, corner_radius=8,
                            fg_color=ACCENT, hover_color=ACCENT_HOVER,
                            font=("Microsoft YaHei", 12, "bold"), command=do_login)
        btn.pack(fill="x", padx=20, pady=(14, 6))
        pwd_entry.bind("<Return>", lambda ev: do_login())

        ctk.CTkButton(win, text="从文件导入账号（拖拽失败用这个）", height=28,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: (win.destroy(), self._import_account_file())
                      ).pack(fill="x", padx=20, pady=(0, 6))

        ctk.CTkLabel(win, text="提示：也可以把账号文件直接拖进主窗口，会自动识别",
                     anchor="w", font=("Microsoft YaHei", 9),
                     text_color=TEXT_DIM).pack(fill="x", padx=20)

    def _ms_login(self):
        """微软登录：默认用链接登录（设备码），也可切浏览器登录"""
        method = (self.cfg.get("ms_login") or "link")
        if method == "browser":
            return self._ms_login_browser()

        win = ctk.CTkToplevel(self)
        win.title("微软登录")
        win.geometry("400x220")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()
        ctk.CTkLabel(win, text="选择登录方式", font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_STRONG).pack(pady=(18, 6))
        ctk.CTkLabel(win, text="链接登录：显示一个代码，去网页输入即可（手机也行）\n"
                              "浏览器登录：弹出内嵌网页，在里面输账号",
                     font=("Microsoft YaHei", 10), text_color=TEXT_DIM,
                     justify="center").pack()
        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(pady=18)

        def go_link():
            win.destroy()
            self._ms_login_link()

        def go_browser():
            win.destroy()
            self._ms_login_browser()

        ctk.CTkButton(row, text="链接登录（推荐）", width=150, height=36,
                      corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=go_link).pack(side="left", padx=6)
        ctk.CTkButton(row, text="浏览器登录", width=120, height=36,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=go_browser).pack(side="left", padx=6)

    def _ms_login_link(self):
        """设备码登录：显示代码 + 打开微软链接，后台轮询"""
        self.acc_lbl.configure(text="正在获取登录代码…", text_color="#E0A800")
        win = ctk.CTkToplevel(self)
        win.title("链接登录")
        win.geometry("440x230")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        code_lbl = ctk.CTkLabel(win, text="…", font=("Consolas", 26, "bold"),
                                text_color=ACCENT)
        code_lbl.pack(pady=(22, 6))
        tip = ctk.CTkLabel(win, text="正在连接微软…", font=("Microsoft YaHei", 10),
                           text_color=TEXT_DIM, justify="center")
        tip.pack()
        btn_row = ctk.CTkFrame(win, fg_color="transparent")
        btn_row.pack(pady=14)
        state = {"code": "", "uri": ""}

        def copy_code():
            self.clipboard_clear()
            self.clipboard_append(state["code"])
            tip.configure(text="代码已复制，去网页粘贴即可")

        def open_page():
            import webbrowser
            webbrowser.open(state["uri"] or "https://microsoft.com/link")

        ctk.CTkButton(btn_row, text="复制代码", width=110, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10), command=copy_code).pack(side="left", padx=5)
        ctk.CTkButton(btn_row, text="打开链接", width=110, height=32, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 10, "bold"), command=open_page).pack(side="left", padx=5)

        def on_code(code, uri):
            state["code"] = code
            state["uri"] = uri
            self._ui(lambda: code_lbl.configure(text=code))
            self._ui(lambda: tip.configure(text=f"在浏览器打开 {uri} 输入上面的代码"))
            try:
                import webbrowser
                webbrowser.open(uri)
            except Exception:
                pass

        def work():
            try:
                import auth_ms
                info = auth_ms.login(log=lambda m: self._log(m),
                                     on_code=on_code,
                                     open_url=None)
                import json
                from pathlib import Path as _P
                (_P(str(apppaths.app_dir())) / "account_msa.json").write_text(
                    json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
                self._log(f"链接登录成功：{info.get('name')}")
                self._ui(win.destroy)
                self._ui(self._refresh_account)
                self._ui(lambda: messagebox.showinfo("登录成功",
                                                    f"已登录：{info.get('name')}"))
            except Exception as e:
                self._ui(lambda: tip.configure(text=f"登录失败：{e}", text_color=DANGER))
                self._log(f"链接登录失败：{e}")

        threading.Thread(target=work, daemon=True).start()

    def _ms_login_browser(self):
        import subprocess
        pyw = _child_python()
        self.acc_lbl.configure(text="登录窗口已打开，请在里面完成…", text_color=TEXT_DIM)
        self.login_proc = subprocess.Popen(
            _child_cmd("--login"),
            cwd=str(apppaths.app_dir()),
            creationflags=(0x08000000 if sys.platform == "win32" else 0))
        self.after(1500, self._watch_login)

    def _watch_login(self):
        p = getattr(self, "login_proc", None)
        if p and p.poll() is None:
            self.after(1200, self._watch_login)
            return
        self._refresh_account()

    def _export_launch_logs(self):
        """打包：运行日志 + 崩溃记录"""
        import zipfile
        from datetime import datetime as _dt

        core.ensure_dirs()
        stamp = _dt.now().strftime("%Y%m%d-%H%M%S")
        out_dir = apppaths.app_dir() / "exports"
        out_dir.mkdir(exist_ok=True)
        zip_path = out_dir / f"运行日志-{stamp}.zip"
        try:
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                try:
                    z.writestr("运行日志-当前会话.txt", self.log.get("1.0", "end"))
                except Exception:
                    pass
                n = 0
                for folder, prefix in ((core.LOG_DIR, "logs"), (core.CRASH_DIR, "crashes")):
                    if folder.exists():
                        for f in sorted(folder.glob("*.log")):
                            z.write(f, f"{prefix}/{f.name}")
                            n += 1
                import sys, platform
                env = [
                    f"时间: {_dt.now():%Y-%m-%d %H:%M:%S}",
                    f"系统: {platform.platform()}",
                    f"Python: {sys.version.split()[0]}",
                    f"当前实例: {core.MC_DIR}",
                    f"选中版本: {getattr(self, 'selected', None)}",
                    f"隔离模式: {getattr(core, 'ISOLATION', '?')}",
                    f"账号模式: {self.mode_var.get() if hasattr(self, 'mode_var') else '?'}",
                ]
                z.writestr("环境信息.txt", "\n".join(env))
            self._log(f"📦 运行日志已导出：{zip_path}")
            messagebox.showinfo("导出完成",
                                f"已打包运行日志 + 崩溃记录（{n} 个历史文件）\n\n{zip_path}")
            import os
            os.startfile(str(out_dir))
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _export_download_log(self):
        """只打包下载日志"""
        import zipfile
        from datetime import datetime as _dt

        stamp = _dt.now().strftime("%Y%m%d-%H%M%S")
        out_dir = apppaths.app_dir() / "exports"
        out_dir.mkdir(exist_ok=True)
        zip_path = out_dir / f"下载日志-{stamp}.zip"
        try:
            text = self.dl_log.get("1.0", "end")
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("下载日志.txt", text)
            self.dl_status.configure(text=f"📦 已导出：{zip_path.name}", text_color=OK)
            messagebox.showinfo("导出完成", f"下载日志已打包：\n{zip_path}")
            import os
            os.startfile(str(out_dir))
        except Exception as e:
            messagebox.showerror("导出失败", str(e))

    def _apply_proxy_env(self):
        """把设置里的代理应用到本进程环境变量（urllib 会读取）"""
        import os
        try:
            url = (self.cfg.get("proxy_url") or "").strip()
            on = bool(self.cfg.get("proxy_enabled", False)) and url
        except Exception:
            on, url = False, ""
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
            try:
                if on:
                    os.environ[k] = url if "://" in url else "http://" + url
                else:
                    os.environ.pop(k, None)
            except Exception:
                pass
        return on

    def _open_settings(self):
        """设置窗口：版本隔离"""
        win = ctk.CTkToplevel(self)
        win.title("设置")
        win.geometry("560x760")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        body = ctk.CTkScrollableFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # 关闭按钮固定在窗口底部（不随内容滚动）
        foot = ctk.CTkFrame(win, fg_color=BG_MAIN, height=54)
        foot.pack(side="bottom", fill="x")
        foot.pack_propagate(False)
        ctk.CTkButton(foot, text="关闭", width=120, height=34, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 12),
                      command=win.destroy).pack(pady=10)
        ctk.CTkLabel(body, text="设置", font=("Microsoft YaHei", 18, "bold"),
                     text_color=TEXT_MAIN).pack(pady=(18, 4), padx=24, anchor="w")
        card = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        card.pack(fill="x", padx=20, pady=8)
        ctk.CTkLabel(card, text="版本隔离", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(card, text="隔离 = 每个版本用独立存档/模组/配置",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 8))
        cur = self.cfg.get("isolation", "all")
        self.iso_var = ctk.StringVar(value=cur)
        for key in ["all", "moddable", "snapshot", "both", "off"]:
            ctk.CTkRadioButton(card, text=core.ISOLATION_MODES[key],
                               variable=self.iso_var, value=key,
                               font=("Microsoft YaHei", 12),
                               radiobutton_width=16, radiobutton_height=16,
                               fg_color=ACCENT, hover_color=ACCENT_HOVER,
                               command=lambda k=key: self._set_isolation(k)
                               ).pack(fill="x", padx=20, pady=3)
        # ---- 内存优化 / 高级 JVM 参数 ----
        jvm_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        jvm_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(jvm_box, text="内存优化（JVM 参数）", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))

        jvm_row = ctk.CTkFrame(jvm_box, fg_color="transparent")
        jvm_row.pack(fill="x", padx=16, pady=(0, 4))
        preset_var = ctk.StringVar(value={
            "pcl": "PCL 同款优化（推荐）",
            "lite": "轻量优化",
            "off": "不用额外参数",
        }.get(self.cfg.get("jvm_preset", "pcl"), "PCL 同款优化（推荐）"))

        def on_preset(choice):
            key = {"PCL 同款优化（推荐）": "pcl",
                   "轻量优化": "lite",
                   "不用额外参数": "off"}.get(choice, "pcl")
            self.cfg["jvm_preset"] = key
            save_cfg(self.cfg)
            self._log(f"JVM 参数方案：{choice}")

        pm = ctk.CTkOptionMenu(jvm_row,
                               values=["PCL 同款优化（推荐）", "轻量优化", "不用额外参数"],
                               variable=preset_var, width=200, height=30,
                               corner_radius=8, fg_color=BG_BTN,
                               button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11),
                               command=on_preset)
        pm.pack(side="left")
        tip(pm, "PCL 同款：G1GC + AlwaysPreTouch + 字符串去重等\n"
                "能减少卡顿和 GC 停顿，适合大多数电脑\n"
                "参数不对可能导致启动失败，出问题选「不用额外参数」")

        ctk.CTkLabel(jvm_box,
                     text="自动分配内存（取物理内存一半，最多 4G）",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(fill="x", padx=16, pady=(6, 2))

        auto_row = ctk.CTkFrame(jvm_box, fg_color="transparent")
        auto_row.pack(fill="x", padx=16, pady=(0, 12))
        auto_lbl = ctk.CTkLabel(auto_row,
                                text=f"当前分配：{self.cfg.get('memory', 2048)} MB",
                                font=("Microsoft YaHei", 10), text_color="#3FB950")
        auto_lbl.pack(side="left")

        def auto_mem():
            try:
                import psutil
                total = psutil.virtual_memory().total // (1024 * 1024)
                mb = min(4096, max(1024, total // 2))
            except Exception:
                mb = 2048
            self.cfg["memory"] = mb
            save_cfg(self.cfg)
            auto_lbl.configure(text=f"当前分配：{mb} MB（物理内存一半）")
            self._log(f"内存已自动设为 {mb} MB")
            try:
                self.mem_entry.delete(0, "end")
                self.mem_entry.insert(0, str(mb))
            except Exception:
                pass

        ctk.CTkButton(auto_row, text="自动分配", width=90, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=auto_mem).pack(side="left", padx=8)

        # ---- 下载线程 ----
        dl_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        dl_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(dl_box, text="高速多线程下载", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(dl_box, text="线程越多越快，但会占用更多带宽；8 线程实测约 2.3 倍提速",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        th_row = ctk.CTkFrame(dl_box, fg_color="transparent")
        th_row.pack(fill="x", padx=16, pady=(0, 12))
        th_val = ctk.CTkLabel(th_row, text=f"{self.cfg.get('download_threads', 8)} 线程",
                              width=70, font=("Microsoft YaHei", 11),
                              text_color=TEXT_SUB)
        th_val.pack(side="right")

        def on_threads(v):
            n = int(v)
            th_val.configure(text=f"{n} 线程")
            self.cfg["download_threads"] = n
            save_cfg(self.cfg)
            try:
                fastdl.set_connections(n)
            except Exception:
                pass

        sl = ctk.CTkSlider(th_row, from_=1, to=32, number_of_steps=31,
                           width=300, height=18, button_color=ACCENT,
                           progress_color=ACCENT,
                           command=on_threads)
        sl.set(self.cfg.get("download_threads", 8))
        sl.pack(side="left")

        # ---- 个性化：主题色 ----
        theme_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        theme_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(theme_box, text="个性化 · 主题颜色", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(theme_box, text="点色块立即切换（会重启启动器生效）",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        PRESETS = [
            ("经典蓝", ACCENT),
            ("夜紫", "#8A5CF6"),
            ("森林绿", "#3FB950"),
            ("暖橙", "#F0883E"),
            ("玫瑰红", "#E5484D"),
            ("少女粉", "#F472B6"),
            ("青碧", "#22D3EE"),
            ("石墨灰", "#8B93A7"),
        ]
        cur = (self.cfg.get("accent") or ACCENT).upper()

        sw_row = ctk.CTkFrame(theme_box, fg_color="transparent")
        sw_row.pack(fill="x", padx=16, pady=(0, 8))

        def apply_accent(color):
            color = color.strip()
            if not (color.startswith("#") and len(color) in (4, 7)):
                self._log("颜色格式要像 #4C8DFF")
                return
            self.cfg["accent"] = color.upper()
            save_cfg(self.cfg)
            if messagebox.askyesno("已保存",
                                   f"主题色已设为 {color.upper()}\n\n"
                                   "重启启动器后完全生效，现在重启吗？"):
                self._restart_app()

        for name, hexv in PRESETS:
            cell = ctk.CTkFrame(sw_row, fg_color="transparent")
            cell.pack(side="left", padx=4)
            b = ctk.CTkButton(cell, text="", width=34, height=34, corner_radius=17,
                              fg_color=hexv, hover_color=hexv,
                              border_width=3 if hexv.upper() == cur else 0,
                              border_color="#FFFFFF",
                              command=lambda c=hexv: apply_accent(c))
            b.pack()
            tip(b, f"{name}  {hexv}")

        cus_row = ctk.CTkFrame(theme_box, fg_color="transparent")
        cus_row.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkLabel(cus_row, text="自定义", font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(side="left")
        hex_e = ctk.CTkEntry(cus_row, width=110, height=28, corner_radius=8,
                             font=("Consolas", 11), placeholder_text="#RRGGBB")
        hex_e.pack(side="left", padx=6)
        hex_e.insert(0, cur)
        ctk.CTkButton(cus_row, text="应用", width=64, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: apply_accent(hex_e.get())).pack(side="left")
        tip(hex_e, "支持 #RGB 或 #RRGGBB\n例如 #FF6B6B")

        # ---- 作者自动回复 ----
        ar_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        ar_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(ar_box, text="作者自动回复", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ar_cb = ctk.CTkCheckBox(ar_box, text="启用（仅作者账号生效）",
                                font=("Microsoft YaHei", 11),
                                checkbox_width=18, checkbox_height=18,
                                fg_color=ACCENT)
        ar_cb.pack(fill="x", padx=16, pady=(0, 4))
        if self.cfg.get("auto_reply", False):
            ar_cb.select()

        def save_ar():
            self.cfg["auto_reply"] = bool(ar_cb.get())
            save_cfg(self.cfg)
            self._log(f"作者自动回复：{'开启' if ar_cb.get() else '关闭'}")
        ar_cb.configure(command=save_ar)

        def edit_rules():
            try:
                import os as _os
                autoreply.ensure_template()
                _os.startfile(str(autoreply.RULE_FILE))
                self._log(f"已打开规则文件：{autoreply.RULE_FILE.name}")
            except Exception as e:
                messagebox.showerror("打开失败", str(e))

        ctk.CTkButton(ar_box, text="编辑回复规则", width=120, height=26,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=edit_rules).pack(padx=16, pady=(0, 4))
        ctk.CTkLabel(ar_box, text="规则存在 auto_reply.json，改完保存即可生效",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 10))

        # ---- 界面 ----
        ui_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        ui_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(ui_box, text="界面", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(ui_box, text="游戏版本下载样式", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=16, pady=(0, 2))
        ctk.CTkLabel(ui_box, text="控制「下载 → 游戏版本」的列表外观（模组/资源包/光影包等其它下载列表也会跟随）",
                     anchor="w", wraplength=760, justify="left",
                     font=("Microsoft YaHei", 9),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 4))
        _dlv = ctk.StringVar(value=("卡片" if (self.cfg.get("dl_view") == "cards") else "列表"))
        dlv_seg = ctk.CTkSegmentedButton(
            ui_box, values=["列表", "卡片"], variable=_dlv,
            height=30, width=200,
            font=("Microsoft YaHei", 11),
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER)

        def _save_dlv(v):
            self.cfg["dl_view"] = ("cards" if v == "卡片" else "list")
            save_cfg(self.cfg)
            self._log(f"下载列表样式：{v}")
            if hasattr(self, "ms_status"):
                try:
                    self.ms_status.configure(text="样式已切换，重新搜索后生效", text_color="#E0A800")
                except Exception:
                    pass
        dlv_seg.configure(command=_save_dlv)
        dlv_seg.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(ui_box, text="微软登录方式", anchor="w",
                     font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=16, pady=(10, 2))
        _msv = ctk.StringVar(value=("浏览器登录" if self.cfg.get("ms_login") == "browser" else "链接登录"))
        msv_seg = ctk.CTkSegmentedButton(
            ui_box, values=["链接登录", "浏览器登录"], variable=_msv,
            height=30, font=("Microsoft YaHei", 10),
            selected_color=ACCENT, selected_hover_color=ACCENT_HOVER)

        def _save_msv(v):
            self.cfg["ms_login"] = ("browser" if v == "浏览器登录" else "link")
            save_cfg(self.cfg)
            self._log(f"微软登录方式：{v}")
        msv_seg.configure(command=_save_msv)
        msv_seg.pack(fill="x", padx=16, pady=(0, 10))

        ctk.CTkLabel(ui_box, text="背景配色", anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(fill="x", padx=16, pady=(8, 2))
        _bgh = ctk.StringVar(value=("浅色" if self.cfg.get("light") else "深灰"))
        bg_seg = ctk.CTkSegmentedButton(ui_box, values=["深灰", "浅色"], variable=_bgh,
                                        height=30, font=("Microsoft YaHei", 10),
                                        selected_color=ACCENT, selected_hover_color=ACCENT_HOVER)

        def _save_bg(v):
            self.cfg["light"] = (v == "浅色")
            save_cfg(self.cfg)
            # 立刻把常量改回对应色（即使不重启，重开的窗口也是对的）
            global BG_MAIN, BG_CARD, BG_INPUT, BG_BTN, BG_BTN_HOVER, TEXT_MAIN, TEXT_STRONG, TEXT_SUB, TEXT_DIM, TEXT_FAINT
            if self.cfg["light"]:
                BG_MAIN, BG_CARD, BG_INPUT = "#F2F4F7", "#FFFFFF", "#E9EDF2"
                BG_BTN, BG_BTN_HOVER = "#DDE3EA", "#CBD3DD"
                TEXT_MAIN, TEXT_STRONG = "#1F2328", "#111418"
                TEXT_SUB, TEXT_DIM, TEXT_FAINT = "#4B5563", "#6B7280", "#9AA3AF"
            else:
                BG_MAIN, BG_CARD, BG_INPUT = "#0D0F14", "#181B23", "#12141A"
                BG_BTN, BG_BTN_HOVER = "#232838", "#2E3448"
                TEXT_MAIN, TEXT_STRONG = "#E6E8EC", "#F3F4F6"
                TEXT_SUB, TEXT_DIM, TEXT_FAINT = "#A3AAB8", "#6B7280", "#4B5563"
            if messagebox.askyesno("应用配色", f"切换到「{v}」并重启启动器？"):
                self._apply_theme_now()
        bg_seg.configure(command=_save_bg)
        bg_seg.pack(fill="x", padx=16, pady=(0, 8))

        ctk.CTkLabel(ui_box, text="按键主题色", anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(fill="x", padx=16, pady=(2, 2))
        acc_row = ctk.CTkFrame(ui_box, fg_color="transparent")
        acc_row.pack(fill="x", padx=16, pady=(0, 10))
        for cname, cval in ACCENT_PRESETS.items():
            ctk.CTkButton(acc_row, text=cname, width=52, height=28, corner_radius=14,
                          fg_color=cval, hover_color=cval,
                          font=("Microsoft YaHei", 9),
                          command=lambda n=cname: (self.cfg.__setitem__("accent", n),
                                                   save_cfg(self.cfg),
                                                   messagebox.askyesno("应用主题色", f"切换到「{n}」并重启？")
                                                   and self._apply_theme_now())
                          ).pack(side="left", padx=3)


        # ---- 关于 / 支持作者 ----
        about_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        about_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(about_box, text="关于", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(about_box, anchor="w",
                     text=f"CL 创造启动器 · {APP_VERSION}　免费开源（GPL-3.0）",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))
        ab_row = ctk.CTkFrame(about_box, fg_color="transparent")
        ab_row.pack(fill="x", padx=16, pady=(0, 6))
        ctk.CTkButton(ab_row, text="❤️ 支持作者（爱发电）", width=170, height=30,
                      corner_radius=8, fg_color="#FF6B9D", hover_color="#FF4D8D",
                      font=("Microsoft YaHei", 11, "bold"),
                      command=lambda: self._open_url("https://ifdian.net/a/Rs-Saler")
                      ).pack(side="left")
        ctk.CTkButton(ab_row, text="开源仓库", width=110, height=30,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=lambda: self._open_url(
                          "https://github.com/Kdiandenpao/Creation-Launcher")
                      ).pack(side="left", padx=8)
        ctk.CTkLabel(about_box, anchor="w",
                     text="觉得好用可以赞助一杯饮料；赞助不解锁功能，软件永远免费",
                     font=("Microsoft YaHei", 9),
                     text_color=TEXT_FAINT).pack(fill="x", padx=16, pady=(0, 10))

        # ---- 网络代理 ----
        px_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        px_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(px_box, text="网络代理", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(px_box, text="装了 Clash/v2ray 这类工具时填它的地址，例如 127.0.0.1:7890",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        px_var = ctk.BooleanVar(value=bool(self.cfg.get("proxy_enabled", False)))
        ctk.CTkCheckBox(px_box, text="启用代理", variable=px_var,
                        checkbox_width=18, checkbox_height=18,
                        font=("Microsoft YaHei", 11), fg_color=ACCENT).pack(
            fill="x", padx=16, pady=(0, 4))

        px_row = ctk.CTkFrame(px_box, fg_color="transparent")
        px_row.pack(fill="x", padx=16, pady=(0, 6))
        px_entry = ctk.CTkEntry(px_row, height=30, placeholder_text="127.0.0.1:7890")
        px_entry.pack(side="left", fill="x", expand=True)
        if self.cfg.get("proxy_url"):
            px_entry.insert(0, self.cfg.get("proxy_url"))

        px_status = ctk.CTkLabel(px_box, text="", anchor="w",
                                 font=("Microsoft YaHei", 10), text_color=TEXT_DIM)
        px_status.pack(fill="x", padx=16, pady=(0, 10))

        def save_proxy():
            self.cfg["proxy_enabled"] = bool(px_var.get())
            self.cfg["proxy_url"] = px_entry.get().strip()
            save_cfg(self.cfg)
            on = self._apply_proxy_env()
            px_status.configure(text=("✅ 已启用：" + (self.cfg.get("proxy_url") or ""))
                                if on else "已关闭代理",
                                text_color="#3FB950" if on else TEXT_DIM)
            self._log(f"代理设置：{'启用 ' + str(self.cfg.get('proxy_url')) if on else '关闭'}")

        def test_proxy():
            import os, threading, urllib.request, time as _t
            val = px_entry.get().strip()
            if not val:
                px_status.configure(text="先填地址，例如 127.0.0.1:7890", text_color="#E5484D")
                return
            url = val if "://" in val else "http://" + val
            px_status.configure(text="测试中…", text_color="#E0A800")

            def work():
                old = {k: os.environ.get(k) for k in ("HTTP_PROXY", "HTTPS_PROXY",
                                                     "http_proxy", "https_proxy")}
                for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
                    os.environ[k] = url
                results = []
                for name, target in (("GitHub", "https://api.github.com"),
                                     ("百度", "https://www.baidu.com")):
                    t0 = _t.time()
                    try:
                        req = urllib.request.Request(target, headers={"User-Agent": "CL"})
                        with urllib.request.urlopen(req, timeout=10) as r:
                            results.append(f"{name} ✅ {(_t.time()-t0):.1f}s")
                    except Exception as e:
                        results.append(f"{name} ❌ {str(e)[:30]}")
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
                msg = "  |  ".join(results)
                ok = "GitHub ✅" in msg
                self._ui(lambda: px_status.configure(
                    text=msg, text_color="#3FB950" if ok else "#E5484D"))
            threading.Thread(target=work, daemon=True).start()

        ctk.CTkButton(px_row, text="保存", width=64, height=30, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      command=save_proxy).pack(side="left", padx=(6, 0))
        ctk.CTkButton(px_row, text="测试", width=64, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      command=test_proxy).pack(side="left", padx=(6, 0))

        # ---- 账号与隐私 ----
        acc_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        acc_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(acc_box, text="账号与隐私", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(acc_box, text="发布/分享前建议点一次，清空本机所有账号凭据",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))
        exp_row = ctk.CTkFrame(acc_box, fg_color="transparent")
        exp_row.pack(fill="x", padx=16, pady=(0, 6))
        ctk.CTkButton(exp_row, text="导出账号文件", width=140, height=30,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=self._export_account_file).pack(side="left")
        ctk.CTkLabel(exp_row, text="可选路径、可建快捷方式（拖入即登录）",
                     anchor="w", font=("Microsoft YaHei", 9),
                     text_color=TEXT_DIM).pack(side="left", padx=8)
        ctk.CTkButton(acc_box, text="退出全部账号并清除凭据", width=200, height=30,
                      corner_radius=8, fg_color=BG_BTN, hover_color="#3A1D1F",
                      text_color="#E5484D", font=("Microsoft YaHei", 11),
                      command=self._logout_all).pack(padx=16, pady=(0, 12), anchor="w")

        # ---- 讨论区隐私 ----
        priv_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        priv_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(priv_box, text="讨论区隐私", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ip_cb = ctk.CTkCheckBox(priv_box, text="发言时显示我的地区和打码 IP",
                                font=("Microsoft YaHei", 11),
                                checkbox_width=18, checkbox_height=18,
                                fg_color=ACCENT)
        ip_cb.pack(fill="x", padx=16, pady=(0, 4))
        if self.cfg.get("board_show_ip", True):
            ip_cb.select()

        def save_ip():
            self.cfg["board_show_ip"] = bool(ip_cb.get())
            save_cfg(self.cfg)
            self._log(f"讨论区显示地区：{'开启' if ip_cb.get() else '关闭'}")
        ip_cb.configure(command=save_ip)
        pc_cb = ctk.CTkCheckBox(priv_box, text="发帖时附带电脑配置（系统/CPU/内存/显卡/硬盘）",
                                font=("Microsoft YaHei", 11),
                                checkbox_width=18, checkbox_height=18, fg_color=ACCENT)
        pc_cb.pack(fill="x", padx=16, pady=(0, 4))
        if self.cfg.get("board_show_pc", True):
            pc_cb.select()

        def save_pc():
            self.cfg["board_show_pc"] = bool(pc_cb.get())
            save_cfg(self.cfg)
            self._log(f"帖子显示电脑配置：{'开启' if pc_cb.get() else '关闭'}")
        pc_cb.configure(command=save_pc)

        ctk.CTkLabel(priv_box, text="配置只用于帮别人排查问题，不含序列号等隐私",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 10))

        # ---- 游戏语言 ----
        lang_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        lang_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(lang_box, text="游戏语言", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        cn_cb = ctk.CTkCheckBox(lang_box, text="启动时自动设为简体中文",
                                font=("Microsoft YaHei", 11),
                                checkbox_width=18, checkbox_height=18,
                                fg_color=ACCENT)
        cn_cb.pack(fill="x", padx=16, pady=(0, 6))
        if self.cfg.get("auto_chinese", True):
            cn_cb.select()

        def save_cn():
            self.cfg["auto_chinese"] = bool(cn_cb.get())
            save_cfg(self.cfg)
            self._log(f"自动简体中文：{'开启' if cn_cb.get() else '关闭'}")
        cn_cb.configure(command=save_cn)
        ctk.CTkLabel(lang_box, text="每次启动会把 options.txt 的 lang 写成 zh_cn",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 10))

        # ---- 背景底色 ----
        bg_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        bg_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(bg_box, text="个性化 · 背景底色", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(bg_box, text="点色块切换底色（会重启启动器生效）",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        bg_cur = self.cfg.get("bg") or {}
        cur_main = (bg_cur.get("main") or BG_MAIN).upper()

        bg_sw_row = ctk.CTkFrame(bg_box, fg_color="transparent")
        bg_sw_row.pack(fill="x", padx=16, pady=(0, 8))

        def apply_bg(name, colors):
            main, card, inp, btn, hover = colors
            self.cfg["bg"] = {"main": main, "card": card, "input": inp,
                              "btn": btn, "btn_hover": hover, "preset": name}
            save_cfg(self.cfg)
            if messagebox.askyesno("已保存",
                                   f"背景已设为「{name}」\n\n现在重启生效吗？"):
                self._restart_app()

        for name, colors in BG_PRESETS.items():
            cell = ctk.CTkFrame(bg_sw_row, fg_color="transparent")
            cell.pack(side="left", padx=4)
            b = ctk.CTkButton(cell, text="", width=34, height=34, corner_radius=8,
                              fg_color=colors[0], hover_color=colors[0],
                              border_width=3 if colors[0].upper() == cur_main else 0,
                              border_color="#FFFFFF",
                              command=lambda n=name, c=colors: apply_bg(n, c))
            b.pack()
            tip(b, f"{name}  底色 {colors[0]}")

        # 自定义底色
        bg_cus = ctk.CTkFrame(bg_box, fg_color="transparent")
        bg_cus.pack(fill="x", padx=16, pady=(0, 12))
        ctk.CTkLabel(bg_cus, text="自定义底色", font=("Microsoft YaHei", 10),
                     text_color=TEXT_SUB).pack(side="left")
        bg_hex = ctk.CTkEntry(bg_cus, width=110, height=28, corner_radius=8,
                              font=("Consolas", 11), placeholder_text="#RRGGBB")
        bg_hex.pack(side="left", padx=6)
        bg_hex.insert(0, cur_main)

        def apply_custom_bg():
            v = bg_hex.get().strip()
            if not (v.startswith("#") and len(v) in (4, 7)):
                self._log("底色格式要像 #12141A")
                return
            v = v.upper()
            # 自动派生其余三层
            apply_bg(f"自定义 {v}", (v, _mix(v, 0.10), _mix(v, -0.30),
                                     _mix(v, 0.22), _mix(v, 0.32)))

        ctk.CTkButton(bg_cus, text="应用", width=64, height=28, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=apply_custom_bg).pack(side="left")
        tip(bg_hex, "建议用深色（#101010 ~ #2A2A2A）\n"
                    "太亮会和白色文字撞色")

        # ---- 直链高速下载 ----
        dl_link_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        dl_link_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(dl_link_box, text="直链高速下载", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(dl_link_box,
                     text="粘贴任意文件链接，用多线程引擎下载（和 PCL 一样）",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        link_row = ctk.CTkFrame(dl_link_box, fg_color="transparent")
        link_row.pack(fill="x", padx=16, pady=(0, 6))
        link_e = ctk.CTkEntry(link_row, height=32, corner_radius=8,
                              placeholder_text="https://... 文件直链",
                              font=("Consolas", 10))
        link_e.pack(side="left", fill="x", expand=True)

        from pathlib import Path as _P
        default_dir = _P(__file__).parent / "downloads"
        save_dir = {"p": _P(self.cfg.get("dl_save_dir") or default_dir)}

        dir_row = ctk.CTkFrame(dl_link_box, fg_color="transparent")
        dir_row.pack(fill="x", padx=16, pady=(0, 4))
        dir_lbl = ctk.CTkLabel(dir_row, text=f"保存到：{save_dir['p']}", anchor="w",
                               font=("Microsoft YaHei", 10), text_color=TEXT_SUB)
        dir_lbl.pack(side="left")

        def pick_dir():
            from tkinter import filedialog
            d = filedialog.askdirectory(title="选择保存目录",
                                        initialdir=str(save_dir["p"]))
            if d:
                save_dir["p"] = _P(d)
                self.cfg["dl_save_dir"] = str(d)
                save_cfg(self.cfg)
                dir_lbl.configure(text=f"保存到：{d}")

        ctk.CTkButton(dir_row, text="选择目录", width=84, height=26, corner_radius=6,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=pick_dir).pack(side="right", padx=4)

        prog_row = ctk.CTkFrame(dl_link_box, fg_color="transparent")
        prog_row.pack(fill="x", padx=16, pady=(0, 12))
        lprog = ctk.CTkProgressBar(prog_row, height=10, corner_radius=5,
                                   progress_color=ACCENT)
        lprog.set(0)
        lprog.pack(side="left", fill="x", expand=True)
        lstat = ctk.CTkLabel(prog_row, text="", width=160, anchor="e",
                             font=("Microsoft YaHei", 9), text_color=TEXT_DIM)
        lstat.pack(side="right", padx=8)

        def start_link_dl():
            url = link_e.get().strip()
            if not url.startswith(("http://", "https://")):
                lstat.configure(text="链接要以 http/https 开头", text_color=DANGER)
                return
            name = url.split("?")[0].rstrip("/").split("/")[-1] or "download.bin"
            if "." not in name:
                name += ".bin"
            dest = save_dir["p"] / name
            lstat.configure(text="连接中…", text_color="#E0A800")
            btn_go.configure(state="disabled", text="下载中")

            import time as _t
            t0 = _t.time()

            def work():
                try:
                    def prog(done, total):
                        pct = (done / total) if total else 0
                        spd = done / max(0.5, _t.time() - t0) / 1048576
                        self._ui(lambda: (
                            lprog.set(pct),
                            lstat.configure(
                                text=f"{pct*100:.1f}%　{spd:.1f} MB/s　"
                                     f"{done/1048576:.1f}/{total/1048576:.1f} MB",
                                text_color=TEXT_SUB)))
                    ok = fastdl.download(url, dest, progress=prog)
                    self._ui(lambda: (
                        lstat.configure(
                            text=f"✅ 完成：{name}（{dest.stat().st_size/1048576:.1f} MB）"
                            if ok else "❌ 下载失败",
                            text_color="#3FB950" if ok else DANGER),
                        btn_go.configure(state="normal", text="开始下载")))
                    if ok:
                        self._log(f"直链下载完成：{dest}")
                except Exception as e:
                    self._ui(lambda: (
                        lstat.configure(text=f"❌ {e}", text_color=DANGER),
                        btn_go.configure(state="normal", text="开始下载")))

            threading.Thread(target=work, daemon=True).start()

        btn_go = ctk.CTkButton(dl_link_box, text="开始下载", height=32, corner_radius=8,
                               fg_color=ACCENT, hover_color=ACCENT_HOVER,
                               font=("Microsoft YaHei", 11, "bold"),
                               command=start_link_dl)
        btn_go.pack(padx=16, pady=(0, 12))
        tip(btn_go, "用当前设置的多线程数下载\n"
                    "不限文件类型（jar/zip/exe/mp4 都行）")

        # ---- 发布更新通知（仅作者）----
        pub_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        pub_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(pub_box, text="发布更新通知（仅作者可用）", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(pub_box,
                     text="发一条通知，所有在线用户下次启动就会收到更新提示",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 6))

        pub_stat = ctk.CTkLabel(pub_box, text="", anchor="w",
                                font=("Microsoft YaHei", 10), text_color=TEXT_DIM)
        pub_stat.pack(fill="x", padx=16, pady=(0, 8))

        def open_publish():
            if not self._is_author():
                messagebox.showwarning(
                    "没有权限",
                    "发布更新通知只有作者账号可以使用。\n\n"
                    "识别方式：正版登录的 uuid 或讨论区账号名在作者名单里。")
                return
            self._verify_admin_then_publish()

        ctk.CTkButton(pub_box, text="发布更新通知", height=32, corner_radius=8,
                      fg_color="#8A5CF6", hover_color="#7C4DFF",
                      font=("Microsoft YaHei", 11, "bold"),
                      command=open_publish).pack(padx=16, pady=(0, 12))

        # ---- 动画 ----
        anim_box = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        anim_box.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(anim_box, text="动画效果", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        anim_cb = ctk.CTkCheckBox(anim_box, text="启动动画 + 页面切换淡入",
                                  font=("Microsoft YaHei", 11),
                                  checkbox_width=18, checkbox_height=18,
                                  fg_color=ACCENT)
        anim_cb.pack(fill="x", padx=16, pady=(0, 6))
        if self.cfg.get("animations", True):
            anim_cb.select()

        def save_anim():
            self.cfg["animations"] = bool(anim_cb.get())
            save_cfg(self.cfg)
            self._log(f"动画效果：{'开启' if anim_cb.get() else '关闭'}")
        anim_cb.configure(command=save_anim)

        # 关闭按钮已固定到窗口底部（见上方 foot 区域）

        # ---- 网络 / 代理 ----
        net = ctk.CTkFrame(body, corner_radius=12, fg_color=BG_CARD)
        net.pack(fill="x", padx=20, pady=(0, 8))
        ctk.CTkLabel(net, text="下载代理（可选）", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color=TEXT_STRONG).pack(fill="x", padx=16, pady=(12, 2))
        ctk.CTkLabel(net, text="模组的 CDN 在国内经常被限速，填本地代理地址可以提速\n"
                              "例：http://127.0.0.1:7890（Clash / v2ray 的 HTTP 端口）\n"
                              "留空 = 直连",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM, justify="left").pack(fill="x", padx=16, pady=(0, 6))
        prow = ctk.CTkFrame(net, fg_color="transparent")
        prow.pack(fill="x", padx=16, pady=(0, 14))
        proxy_entry = ctk.CTkEntry(prow, height=30, corner_radius=8,
                                   placeholder_text="http://127.0.0.1:7890",
                                   font=("Consolas", 11))
        proxy_entry.pack(side="left", fill="x", expand=True)
        proxy_entry.insert(0, self.cfg.get("download_proxy", ""))

        def save_proxy():
            v = proxy_entry.get().strip()
            self.cfg["download_proxy"] = v
            save_cfg(self.cfg)
            try:
                fastdl.set_proxy(v)
                self._log(f"下载代理已{'设置：' + v if v else '关闭（直连）'}")
            except Exception as e:
                self._log(f"代理设置失败：{e}")

        bp = ctk.CTkButton(prow, text="保存", width=70, height=30, corner_radius=8,
                           fg_color=ACCENT, hover_color=ACCENT_HOVER,
                           font=("Microsoft YaHei", 11), command=save_proxy)
        bp.pack(side="left", padx=(6, 0))

    def _set_isolation(self, key):
        self.cfg["isolation"] = key
        save_cfg(self.cfg)
        core.ISOLATION = key
        try:
            self._log("版本隔离已切换：" + core.ISOLATION_MODES.get(key, key))
        except Exception:
            pass
    def _open_browser(self):
        """打开内置 CL 浏览器"""
        import subprocess
        subprocess.Popen(_child_cmd("--browser"),
                         cwd=str(apppaths.app_dir()),
                         creationflags=(0x08000000 if sys.platform == "win32" else 0))

    def _open_mcdir(self):
        import os
        os.startfile(str(core.MC_DIR))

    # ================= 版本 =================
    def _refresh_versions(self):
        for w in self.list_frame.winfo_children():
            w.destroy()
        self.versions = scan_versions(core.MC_DIR)
        self.ver_buttons = []
        if not self.versions:
            ctk.CTkLabel(self.list_frame, text="这个实例没有版本\n换个实例或点顶部添加",
                         font=("Segoe UI", 11), text_color=TEXT_DIM).pack(pady=20)
            self.title_lbl.configure(text="没有可用版本")
            self.sub_lbl.configure(text=str(core.MC_DIR))
            self.launch_btn.configure(state="disabled")
            self._refresh_mods()
            return

        self.launch_btn.configure(state="normal")
        for v in self.versions:
            b = ctk.CTkButton(self.list_frame, text=v, anchor="w", height=32, corner_radius=8,
                              fg_color="transparent", hover_color=BG_BTN,
                              font=("Segoe UI", 12), command=lambda n=v: self._pick(n))
            b.pack(fill="x", pady=2)
            self.ver_buttons.append(b)

        pick = self.cfg.get("version") or self.versions[0]
        if pick not in self.versions:
            pick = self.versions[0]
        self._pick(pick)

    def _pick(self, name):
        self.selected = name
        # 同步「下载到」目标（切换版本后新下载自动装到新版本）
        try:
            if hasattr(self, "ms_target"):
                want = f"游戏版本 {name}"
                vals = list(self.ms_target.cget("values") or [])
                if want not in vals:
                    vals.insert(0, want)
                    self.ms_target.configure(values=vals)
                self.ms_target.set(want)
        except Exception:
            pass
        for b in self.ver_buttons:
            b.configure(fg_color=ACCENT if b.cget("text") == name else "transparent")
        self.title_lbl.configure(text=name)
        self.sub_lbl.configure(text=f"离线登录 · {core.MC_DIR}")
        self.cfg["version"] = name
        save_cfg(self.cfg)
        self._refresh_mods()
        if hasattr(self, "loader_info_lbl"):
            self._refresh_loader_info()

    # ================= 模组 =================
    def _mods_folder(self):
        if not self.selected:
            return None
        vd = core.version_mods_dir(core.MC_DIR, self.selected)
        gd = core.global_mods_dir(core.MC_DIR)
        if vd.exists() and any(vd.iterdir()):
            return vd
        if gd.exists() and any(gd.iterdir()):
            return gd
        return vd if vd.exists() else gd

    def _refresh_mods(self):
        if not hasattr(self, "mod_list"):
            return
        for w in self.mod_list.winfo_children():
            w.destroy()
        folder = self._mods_folder()
        if not folder:
            self.mod_info.configure(text="请先选择版本")
            return
        mods = core.list_mods(folder)
        on = sum(1 for m in mods if m["enabled"])
        _short = f"{folder.name}：{len(mods)} 个模组（启用 {on}）"
        if len(_short) > 46:
            _short = _short[:46] + "…"
        self.mod_info.configure(text=_short)
        try:
            setattr(self.mod_info, "_tip", f"文件夹：{folder}")
        except Exception:
            pass
        if not mods:
            ctk.CTkLabel(self.mod_list, text=f"这个目录没有模组\n{folder}",
                         font=("Segoe UI", 11), text_color=TEXT_DIM).pack(pady=(18, 6))
            # 只提示，不做可点击列表（避免报错）
            try:
                found = []
                vroot = Path(core.MC_DIR) / "versions"
                if vroot.exists():
                    for vd in vroot.iterdir():
                        md = vd / "mods"
                        if md.is_dir():
                            n = len([x for x in md.iterdir() if ".jar" in x.name.lower()])
                            if n:
                                found.append(f"{vd.name}（{n}）")
                if found:
                    ctk.CTkLabel(self.mod_list,
                                 text="这些版本有模组，去左侧版本列表切换：\n" +
                                      "、".join(sorted(found)[:8]),
                                 font=("Microsoft YaHei", 10),
                                 text_color=TEXT_DIM,
                                 wraplength=760, justify="left").pack(pady=(6, 10))
            except Exception:
                pass
            return

        self._mod_desc_labels = {}
        pending = []          # (path, desc_label, 原文)

        for m in mods:
            box = ctk.CTkFrame(self.mod_list, fg_color="transparent")
            box.pack(fill="x", padx=8, pady=2)

            row = ctk.CTkFrame(box, fg_color="transparent")
            row.pack(fill="x")

            var = ctk.BooleanVar(value=m["enabled"])
            ctk.CTkCheckBox(row, text="", width=24, variable=var,
                            checkbox_width=18, checkbox_height=18,
                            command=lambda mm=m: self._toggle(mm)).pack(side="left", padx=(6, 6))

            # 读取模组内部信息（有缓存，很快）
            try:
                _nm = m["name"].lower()
                _is_jar = ".jar" in _nm
                info = modinfo.read_mod(m["path"]) if _is_jar else {}
            except Exception:
                info = {}
            title = info.get("name") or m["name"]
            ver = info.get("version") or ""
            title_txt = title + (f"  v{ver}" if ver and ver not in title else "")

            if not hasattr(self, "_mod_name_labels"):
                self._mod_name_labels = {}
            lbl = ctk.CTkLabel(row, text=title_txt, anchor="w",
                               font=("Segoe UI", 12),
                               text_color=TEXT_STRONG if m["enabled"] else TEXT_FAINT)
            lbl.pack(side="left", fill="x", expand=True)
            if info.get("name") and info.get("name") != m["name"]:
                lbl.configure(text_color=TEXT_STRONG if m["enabled"] else TEXT_FAINT)
                lbl._tip = f"文件：{m['name']}"

            ctk.CTkLabel(row, text=f"{m['size'] / 1048576:.1f} MB", width=70,
                         font=("Segoe UI", 10), text_color=TEXT_FAINT).pack(side="left")

            try:
                self._mod_name_labels[m["path"]] = (lbl, title)
            except Exception:
                pass

            desc = modinfo.short_desc(info, 140)
            if desc:
                dlbl = ctk.CTkLabel(box, text=desc, anchor="w", justify="left",
                                    wraplength=780, font=("Microsoft YaHei", 10),
                                    text_color=TEXT_DIM)
                dlbl.pack(fill="x", padx=(54, 8), pady=(0, 2))
                self._mod_desc_labels[m["path"]] = dlbl
                # 没有中文才翻译
                if not translate.has_chinese(desc):
                    pending.append((m["path"], desc))
                if title and not translate.has_chinese(title) and len(title) > 3:
                    pending.append((m["path"], title, "name"))

            ctk.CTkButton(row, text="删除", width=52, height=24, corner_radius=6,
                          fg_color="transparent", hover_color="#3A1D1F",
                          text_color="#E5484D", font=("Segoe UI", 11),
                          command=lambda mm=m: self._delete_mod(mm)).pack(side="left", padx=4)

        # 后台翻译（不阻塞界面）
        if pending:
            def work():
                for item in pending[:60]:
                    path, src_text = item[0], item[1]
                    kind = item[2] if len(item) > 2 else "desc"
                    try:
                        zh = translate.translate(src_text)
                        if not (zh and zh != src_text and translate.has_chinese(zh)):
                            continue
                        def apply(p=path, z=zh, k=kind):
                            if k == "name":
                                rec = getattr(self, "_mod_name_labels", {}).get(p)
                                if rec:
                                    lb, orig = rec
                                    try:
                                        lb.configure(text=f"{orig}（{z[:20]}）")
                                    except Exception:
                                        pass
                            else:
                                lb = getattr(self, "_mod_desc_labels", {}).get(p)
                                if lb is not None:
                                    try:
                                        lb.configure(text=z[:160])
                                    except Exception:
                                        pass
                        self._ui(apply)
                    except Exception:
                        pass
            threading.Thread(target=work, daemon=True).start()

    def _retranslate_mods(self):
        """强制重新翻译所有模组的名称和简介"""
        if not hasattr(self, "mod_list"):
            return
        folder = self._mods_folder()
        if not folder:
            self.mod_info.configure(text="请先选择版本")
            return
        try:
            self._refresh_mods()
            labels = getattr(self, "_mod_desc_labels", {}) or {}
            names = getattr(self, "_mod_name_labels", {}) or {}
            pairs = []
            for path in set(list(labels.keys()) + list(names.keys())):
                try:
                    info = modinfo.read_mod(path)
                    desc = modinfo.short_desc(info, 140)
                    if desc:
                        pairs.append((path, desc, "desc"))
                    nm = info.get("name") or ""
                    if nm and len(nm) > 3:
                        pairs.append((path, nm, "name"))
                except Exception:
                    pass
            if not pairs:
                self.mod_info.configure(text="没有可翻译的模组")
                return
            self.mod_info.configure(text=f"正在重新翻译 {len(pairs)} 项…")

            def work():
                ok = 0
                for path, src, kind in pairs:
                    try:
                        zh = translate.translate(src, force=True)
                        if zh and zh != src and translate.has_chinese(zh):
                            ok += 1

                            def apply(p=path, z=zh, k=kind):
                                if k == "name":
                                    rec = getattr(self, "_mod_name_labels", {}).get(p)
                                    if rec:
                                        lb, orig = rec
                                        try:
                                            lb.configure(text=f"{orig}（{z[:20]}）")
                                        except Exception:
                                            pass
                                else:
                                    lb = getattr(self, "_mod_desc_labels", {}).get(p)
                                    if lb is not None:
                                        try:
                                            lb.configure(text=z[:160])
                                        except Exception:
                                            pass
                            self._ui(apply)
                    except Exception:
                        pass
                self._ui(lambda: self.mod_info.configure(
                    text=f"翻译完成：{ok}/{len(pairs)} 项"))
            threading.Thread(target=work, daemon=True).start()
        except Exception as e:
            self.mod_info.configure(text=f"翻译失败：{e}")

    def _toggle(self, mod):
        core.toggle_mod(mod["path"])
        self._refresh_mods()

    def _delete_mod(self, mod):
        if not messagebox.askyesno("删除确认",
                                   f"确定删除模组？\n\n{mod['name']}\n\n删了就找不回来了（除非你有备份）"):
            return
        core.delete_mod(mod["path"])
        self._refresh_mods()

    def _open_mods(self):
        import os
        f = self._mods_folder()
        if f:
            os.startfile(str(f))

    # ================= 下载 =================
    def _build_download_tab(self):
        outer = ctk.CTkTabview(self.tab_download, fg_color=BG_MAIN,
                               segmented_button_selected_color=ACCENT,
                               segmented_button_fg_color=BG_CARD,
                               segmented_button_unselected_color=BG_CARD,
                               command=self._on_dl_subtab)
        outer.pack(fill="both", expand=True)
        self.dl_sub = outer

        tab_game = outer.add("游戏版本")
        tab_mod = outer.add("模组")
        tab_rp = outer.add("资源包")
        tab_sp = outer.add("光影包")
        tab_dp = outer.add("数据包")
        tab_mp = outer.add("整合包")
        tab_plugin = outer.add("服务器插件")

        p = tab_game

        # 顶栏
        row = ctk.CTkFrame(p, fg_color="transparent")
        row.pack(fill="x", pady=(0, 6))
        ctk.CTkLabel(row, text="下载源", font=("Microsoft YaHei", 12),
                     text_color=TEXT_SUB).pack(side="left", padx=(0, 6))

        # ---- Rust 版（社区重写）入口 ----
        rust_box = ctk.CTkFrame(p, corner_radius=12, fg_color=BG_CARD)
        rust_box.pack(fill="x", pady=(0, 8))
        rh = ctk.CTkFrame(rust_box, fg_color="transparent")
        rh.pack(fill="x", padx=14, pady=(10, 2))
        ctk.CTkLabel(rh, text="🦀 Rust 版（Horizon）", anchor="w",
                     font=("Microsoft YaHei", 13, "bold"),
                     text_color="#E8B44C").pack(side="left")
        ctk.CTkLabel(rh, text="社区用 Rust 重写的 Java 版 26.3", anchor="w",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(side="left", padx=8)

        ctk.CTkLabel(rust_box, anchor="w", justify="left",
                     text="✅ 本启动器已内置 Horizon 官方启动器（rust/sunrise-launcher.exe），"
                          "不用再去 GitHub 下载。\n"
                          "⚠️ 不含游戏文件：首次用它打开后，在它里面下载 26.3 即可。\n"
                          "💡 它的下载走 GitHub：请先开好 VPN（系统代理模式），"
                          "或在「设置 → 网络代理」填代理地址，再点安装。\n\n"
                          "官方要求（原文提炼）：\n"
                          "· Windows 10 或 11，显卡需支持 Vulkan 或 DirectX 12\n"
                          "· 需要一个拥有 Minecraft: Java Edition 的微软账号（启动器里登录）\n"
                          "· 需要你自己的 Java 版 26.3 游戏文件（sunrise-prepare 从你本地转换）\n"
                          "· Java 模组（Fabric/Forge 的 jar）不通用，Sunrise 有自己的一套\n"
                          "· 首次启动要读取你的 .minecraft 生成资源，比较慢\n"
                          "· ⚠️ 安装需要访问 GitHub：国内直连会超时\n"
                          "   → 可在「设置 → 网络代理」里填你自己的代理地址",
                     font=("Microsoft YaHei", 10),
                     text_color="#C9A227").pack(fill="x", padx=14, pady=(2, 6))

        rr = ctk.CTkFrame(rust_box, fg_color="transparent")
        rr.pack(fill="x", padx=14, pady=(0, 10))
        ctk.CTkButton(rr, text="下载 26.3 游戏文件", width=150, height=28,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._jump_download("26.3")).pack(side="left")
        ctk.CTkButton(rr, text="打开 Horizon 官网", width=150, height=28,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._open_url("https://playhorizon.dev/")
                      ).pack(side="left", padx=8)
        ctk.CTkButton(rr, text="查看源码仓库", width=130, height=28,
                      corner_radius=8, fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=lambda: self._open_url("https://github.com/sunrise-org/sunrise")
                      ).pack(side="left")
        ctk.CTkButton(rr, text="一键安装", width=96, height=28,
                      corner_radius=8, fg_color="#8A5CF6", hover_color="#7C4DFF",
                      font=("Microsoft YaHei", 10, "bold"),
                      command=self._install_sunrise).pack(side="left", padx=(8, 0))
        ctk.CTkButton(rr, text="用启动器启动", width=120, height=28,
                      corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 10, "bold"),
                      command=self._launch_sunrise).pack(side="left", padx=(8, 0))
        self.src_var = ctk.StringVar(value=self.cfg.get("source", "官方源"))
        src_menu = ctk.CTkOptionMenu(row, values=downloader.source_names(),
                                     variable=self.src_var, width=160, height=30,
                                     corner_radius=8, fg_color=BG_BTN,
                                     button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11),
                                     command=self._on_source_change)
        src_menu.pack(side="left", padx=(0, 10))
        tip(src_menu, "官方源：Mojang 服务器\n镜像源：BMCLAPI（国内更快）")
        ctk.CTkButton(row, text="刷新版本列表", width=110, height=30, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11),
                      command=self._load_version_list).pack(side="left")

        ctk.CTkLabel(row, text="分类", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(side="left", padx=(12, 4))
        self.cat_var = ctk.StringVar(value=self.cfg.get("version_category", "原版（正式版）"))
        cat_menu = ctk.CTkOptionMenu(row, values=downloader.CATEGORIES,
                                     variable=self.cat_var, width=140, height=30,
                                     corner_radius=8, fg_color=BG_BTN,
                                     button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 10),
                                     command=self._on_category_change)
        cat_menu.pack(side="left")
        tip(cat_menu, "原版：正式发布的版本（1.20.1 等）\n"
                      "快照：开发中的测试版（可能不稳定）\n"
                      "远古版：Alpha / Beta 时代的古董\n"
                      "愚人节版：Mojang 每年 4 月 1 日整活的版本")
        self.dl_status = ctk.CTkLabel(row, text="点「刷新版本列表」开始", anchor="w",
                                      font=("Microsoft YaHei", 11), text_color=TEXT_DIM)
        self.dl_status.pack(side="left", padx=12)

        # 左右分栏
        body = ctk.CTkFrame(p, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # ---- 左：版本列表 ----
        left = ctk.CTkFrame(body, fg_color=BG_INPUT, corner_radius=12, width=380)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))
        left.pack_propagate(False)
        ctk.CTkLabel(left, text="版本列表（点「选择」）", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(fill="x", padx=12, pady=(8, 4))
        self.vlist = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.vlist.pack(fill="both", expand=True, padx=4, pady=(0, 6))
        self.vrows = {}

        # ---- 右：加载器 + 日志 ----
        # 右侧「下载设置」改为可滚动，避免被上方 Rust 卡片顶掉
        right_outer = ctk.CTkFrame(body, fg_color=BG_CARD, corner_radius=12, width=380)
        right_outer.pack(side="left", fill="both", expand=True, padx=(6, 0))
        right_outer.pack_propagate(False)
        right = ctk.CTkScrollableFrame(right_outer, fg_color="transparent")
        right.pack(fill="both", expand=True, padx=2, pady=2)

        ctk.CTkLabel(right, text="加载器设置", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(fill="x", padx=14, pady=(10, 4))

        r1 = ctk.CTkFrame(right, fg_color="transparent")
        r1.pack(fill="x", padx=14, pady=3)
        ctk.CTkLabel(r1, text="已选版本", width=70, anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_DIM).pack(side="left")
        self.sel_ver_lbl = ctk.CTkLabel(r1, text="未选择", anchor="w",
                                        font=("Microsoft YaHei", 12, "bold"),
                                        text_color=TEXT_MAIN)
        self.sel_ver_lbl.pack(side="left")

        r2 = ctk.CTkFrame(right, fg_color="transparent")
        r2.pack(fill="x", padx=14, pady=3)
        ctk.CTkLabel(r2, text="加载器", width=70, anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_DIM).pack(side="left")
        self.loader_var = ctk.StringVar(value="原版")
        self.loader_menu = ctk.CTkOptionMenu(r2, values=loaders.LOADERS,
                                             variable=self.loader_var, width=170, height=28,
                                             corner_radius=8, fg_color=BG_BTN,
                                             button_color=BG_BTN_HOVER,
                                             font=("Microsoft YaHei", 11),
                                             command=self._on_loader_change)
        self.loader_menu.pack(side="left")
        tip(self.loader_menu, "原版：纯净游戏\nFabric/Quilt：轻量模组加载器\nForge/NeoForge：大型整合包常用\nOptiFine：光影和优化")

        r3 = ctk.CTkFrame(right, fg_color="transparent")
        r3.pack(fill="x", padx=14, pady=3)
        ctk.CTkLabel(r3, text="加载器版本", width=70, anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_DIM).pack(side="left")
        self.lver_var = ctk.StringVar(value="—")
        self.lver_menu = ctk.CTkComboBox(r3, values=["—"], variable=self.lver_var,
                                         width=170, height=28, corner_radius=8,
                                         fg_color=BG_BTN, border_width=0,
                                         button_color=BG_BTN_HOVER,
                                         font=("Microsoft YaHei", 11),
                                         dropdown_font=("Microsoft YaHei", 11),
                                         state="readonly")
        self.lver_menu.pack(side="left")

        # ---- 光影/优化（独立于模组加载器） ----
        rof = ctk.CTkFrame(right, fg_color="transparent")
        rof.pack(fill="x", padx=14, pady=(6, 2))
        ctk.CTkLabel(rof, text="光影/优化", width=70, anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_DIM).pack(side="left")

        self.of_var = ctk.StringVar(value="不安装")
        self.of_menu = ctk.CTkOptionMenu(rof, values=loaders.SHADER_TOOLS,
                                         variable=self.of_var, width=170, height=28,
                                         corner_radius=8, fg_color=BG_BTN,
                                         button_color=BG_BTN_HOVER,
                                         font=("Microsoft YaHei", 11),
                                         command=self._on_of_change)
        self.of_menu.pack(side="left")
        tip(self.of_menu, "OptiFine 不是模组加载器，是光影/性能优化补丁\n"
                          "它只能和「原版」搭配；装到 Fabric/Forge 上会冲突")

        self.of_warn = ctk.CTkLabel(right, text="", anchor="w", justify="left",
                                    font=("Microsoft YaHei", 11, "bold"),
                                    text_color="#E5484D", wraplength=330)
        self.of_warn.pack(fill="x", padx=14)

        self.dl_target_lbl = ctk.CTkLabel(
            right, text=self._target_text(), anchor="w", justify="left",
            wraplength=330, font=("Microsoft YaHei", 9), text_color="#7C8AA5")
        self.dl_target_lbl.pack(fill="x", padx=14, pady=(0, 2))

        self.dl_progress = ctk.CTkProgressBar(right, height=10, corner_radius=5,
                                              progress_color=ACCENT)
        self.dl_progress.pack(fill="x", padx=14, pady=(8, 6))
        self.dl_progress.set(0)

        self.go_btn = ctk.CTkButton(right, text="开始下载", height=36, corner_radius=10,
                                    font=("Microsoft YaHei", 13, "bold"),
                                    fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                    command=self._start_install)
        self.go_btn.pack(fill="x", padx=14, pady=(0, 8))

        hdr2 = ctk.CTkFrame(right, fg_color="transparent")
        hdr2.pack(fill="x", padx=14)
        ctk.CTkLabel(hdr2, text="下载日志", anchor="w",
                     font=("Microsoft YaHei", 11, "bold"),
                     text_color=TEXT_SUB).pack(side="left")
        ctk.CTkButton(hdr2, text="导出下载日志", width=110, height=24, corner_radius=6,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 10),
                      command=self._export_download_log).pack(side="right")
        self.dl_log = ctk.CTkTextbox(right, corner_radius=10, fg_color=BG_INPUT,
                                     font=("Consolas", 10), text_color=TEXT_SUB, height=150)
        self.dl_log.pack(fill="both", expand=True, padx=14, pady=(2, 12))
        self.dl_log.configure(state="disabled")
        self.chosen_mc = None

        # ---- 其它分类：点开才建（加快首次切换）----
        self._dl_lazy = {
            "模组": lambda: self._build_mod_online(tab_mod),
            "资源包": lambda: self._build_pack_page(tab_rp, "资源包"),
            "光影包": lambda: self._build_pack_page(tab_sp, "光影包"),
            "数据包": lambda: self._build_pack_page(tab_dp, "数据包"),
        }
        self._dl_built = set()
        self._dl_lazy["整合包"] = lambda: self._build_modpack_page(tab_mp)
        self._dl_lazy["服务器插件"] = lambda: self._build_plugin_page(tab_plugin)

    def _dl_write(self, msg):
        if not hasattr(self, "dl_log"):
            return
        self.dl_log.configure(state="normal")
        self.dl_log.insert("end", msg + "\n")
        self.dl_log.see("end")
        self.dl_log.configure(state="disabled")

    def _on_source_change(self, val):
        self.cfg["source"] = val
        save_cfg(self.cfg)
        self.dl_status.configure(text=f"下载源：{val}", text_color=TEXT_DIM)

    def _check_compat(self):
        """OptiFine 与模组加载器不兼容时：红色警告 + 禁止下载"""
        loader = self.loader_var.get()
        of = self.of_var.get()
        if of == "OptiFine" and loader != "原版":
            self.of_warn.configure(
                text=f"⚠️ 版本不兼容：OptiFine 不能与 {loader} 一起安装！\n"
                     f"OptiFine 只支持原版。装了会导致游戏无法启动。\n"
                     f"请把「加载器」改回「原版」，或把「光影/优化」改成「不安装」。")
            self.go_btn.configure(state="disabled", text="版本不兼容，无法下载")
            return False
        self.of_warn.configure(text="")
        self.go_btn.configure(state="normal", text="开始下载")
        return True

    def _on_of_change(self, val):
        self._check_compat()

    def _on_loader_change(self, val):
        if not self.chosen_mc:
            self.dl_status.configure(text="先在左侧选一个游戏版本", text_color=DANGER)
            return
        if val == "原版":
            self._check_compat()
            self.lver_menu.configure(values=["—"])
            self.lver_var.set("—")
            self.dl_status.configure(text="原版：不需要加载器版本", text_color=TEXT_DIM)
            return
        if val == "OptiFine":
            self.lver_menu.configure(values=["手动下载"])
            self.lver_var.set("手动下载")
            self.dl_status.configure(text="OptiFine 需要手动下载，点开始下载后看日志", text_color=TEXT_DIM)
            return
        self._check_compat()
        self.dl_status.configure(text=f"获取 {val} 版本列表…（最多等 30-60 秒）", text_color=TEXT_DIM)

        def work():
            try:
                vs = loaders.get_loader_versions(val, self.chosen_mc)
                self.dl_queue.put(("lvers", val, vs))
            except Exception as e:
                self.dl_queue.put(("status", f"❌ {val} 版本获取失败：{e}", DANGER))

        threading.Thread(target=work, daemon=True).start()

    def _on_dl_subtab(self, name=None):
        """下载页子标签：第一次点开才创建"""
        name = name or (self.dl_sub.get() if hasattr(self, "dl_sub") else "")
        lazy = getattr(self, "_dl_lazy", {})
        if name in lazy and name not in self._dl_built:
            try:
                lazy[name]()
                self._dl_built.add(name)
                self._attach_tips()
                self._register_dnd_all()
            except Exception as e:
                self._log(f"子页面初始化失败：{e}")

    def _load_version_list(self):
        try:
            self._list_loading(self.vlist)
        except Exception:
            pass
        src = self.src_var.get()
        self.dl_status.configure(text=f"正在从「{src}」获取版本列表…", text_color=TEXT_DIM)
        for w in self.vlist.winfo_children():
            w.destroy()
        self.vrows.clear()

        def work():
            try:
                vers, latest = downloader.get_all_versions(src)
                self.dl_queue.put(("allvers", vers, latest))
            except Exception as e:
                self.dl_queue.put(("status", f"❌ 获取失败：{e}", DANGER))

        threading.Thread(target=work, daemon=True).start()

    def _on_category_change(self, val):
        self.cfg["version_category"] = val
        save_cfg(self.cfg)
        self._apply_category()

    def _apply_category(self):
        """按当前分类过滤列表"""
        allv = getattr(self, "_all_vers", None)
        if not allv:
            return
        cat = self.cat_var.get()
        latest = getattr(self, "_latest_ver", {}) or {}
        ids = [v["id"] for v in allv if v["category"] == cat]
        if cat == "原版（正式版）":
            ids = ids[:200]
        else:
            ids = ids[:400]
        self._set_version_list(ids, latest)

    def _launch_bedrock(self):
        """启动基岩版：检测安装 → 启动 / 引导安装更新"""
        try:
            import bedrock as br
        except Exception as e:
            messagebox.showerror("模块缺失", f"bedrock.py 加载失败：{e}")
            return

        info = br.check(log=lambda m: self._log(m))
        ver = info.get("version") or ""

        if not info.get("installed"):
            if messagebox.askyesno(
                    "没有安装基岩版",
                    "这台电脑上没检测到 Minecraft 基岩版。\n\n"
                    "基岩版只能通过微软商店安装（微软没有提供直链下载）。\n"
                    "要求：一个微软账号即可，不需要正版游戏。\n\n"
                    "现在打开商店的安装页面吗？"):
                br.open_store()
                self._log("已打开微软商店：Minecraft for Windows")
            return

        if messagebox.askyesno(
                "启动基岩版",
                f"已检测到基岩版 {ver}\n"
                f"商店最近更新：{info.get('store_updated') or '未知'}\n\n"
                "要求：只需微软账号，不需要正版游戏。\n\n"
                "现在启动吗？"):
            ok, msg = br.launch()
            if ok:
                self._log(f"已启动基岩版 {ver}")
                self._set_global_progress(frac=1.0, text=f"基岩版 {ver} 已启动")
            else:
                messagebox.showerror(
                    "启动失败",
                    f"{msg}\n\n可以试试：\n"
                    "1. 打开商店 → 库 → 更新一次基岩版\n"
                    "2. 或在商店里手动打开一次游戏")

    def _bedrock_update(self):
        """一键跳转微软商店的更新页"""
        try:
            import bedrock as br
        except Exception as e:
            messagebox.showerror("模块缺失", str(e))
            return
        info = br.check(log=lambda m: self._log(m))
        if not info.get("installed"):
            if messagebox.askyesno(
                    "还没有安装基岩版",
                    "这台电脑上没检测到基岩版。\n\n"
                    "要打开商店的安装页面吗？（只需微软账号）"):
                br.open_store()
            return
        ok = br.open_store(updates=True)
        if ok:
            self._log("已打开微软商店 → 库 → 获取更新")
            self._set_global_progress(frac=1.0, text="已打开商店更新页")
            messagebox.showinfo(
                "已打开商店更新页",
                f"当前基岩版：{info.get('version')}\n"
                f"商店最近更新：{info.get('store_updated') or '未知'}\n\n"
                "在商店里点「获取更新」即可。\n"
                "基岩版由微软商店负责更新，启动器不能代替它。")
        else:
            messagebox.showerror("打开失败", "无法打开微软商店，请手动搜索「Minecraft」")

    def _gbar_reset(self):
        """底部进度条恢复「就绪」"""
        try:
            self.gbar_lbl.configure(text="就绪", text_color=TEXT_DIM)
            self.gbar_prog.set(0)
            self.gbar_pct.configure(text="")
            self.title("CL 创造启动器")
        except Exception:
            pass

    def _bedrock_boot_check(self):
        """启动器启动时后台检查基岩版（底部进度条显示状态，最多 8 秒）"""
        if getattr(self, "_bedrock_checked", False):
            return
        self._bedrock_checked = True
        self._set_global_progress(text="正在检查基岩版更新…")
        # 8 秒后不管结果如何都恢复"就绪"，避免卡在"检查"
        self._ui(lambda: self.after(8000, self._gbar_reset))
        try:
            import bedrock as br
            info = br.check(log=lambda m: self._log(m))
            ver = info.get("version") or ""
            if info.get("installed"):
                txt = f"基岩版已安装 {ver}"
                if info.get("store_updated"):
                    txt += f"（商店更新于 {info['store_updated']}）"
                self._set_global_progress(frac=1.0, text=txt)
                self._ui(lambda: self._bed_tip.configure(
                    text=f"已安装 {ver} · 只差微软账号", text_color=TEXT_DIM))
            else:
                self._set_global_progress(frac=1.0, text="未安装基岩版（点按钮可跳商店）")
                self._ui(lambda: self._bed_tip.configure(
                    text="未安装 · 点按钮去商店安装（只需微软账号）",
                    text_color="#E0A800"))
        except Exception as e:
            self._log(f"基岩版检查失败：{e}")
            self._set_global_progress(frac=1.0, text="基岩版检查失败")
        # 2 秒后恢复"就绪"
        def reset():
            try:
                self.gbar_lbl.configure(text="就绪")
                self.gbar_prog.set(0)
                self.gbar_pct.configure(text="")
            except Exception:
                pass
        self._ui(lambda: self.after(2500, reset))

    def _init_taskbar(self, tries=0):
        """初始化任务栏进度条（窗口真正显示后再初始化，失败重试）"""
        try:
            if not self.winfo_viewable() and tries < 20:
                self.after(500, lambda: self._init_taskbar(tries + 1))
                return
            import taskbar_progress as tb
            hwnd = tb.taskbar_hwnd(self)
            self._tb = tb.TaskbarProgress(hwnd)
            if self._tb.available:
                self._log("任务栏进度条已启用")
                # 上次遗留的进度清掉
                self._tb.clear()
                self._tb.clear_overlay()
            else:
                self._log(f"任务栏进度不可用：{self._tb.error_text}")
                if tries < 20:
                    self.after(500, lambda: self._init_taskbar(tries + 1))
        except Exception as e:
            self._tb = None
            self._log(f"任务栏进度初始化失败：{e}")

    def _tb_set(self, frac):
        """更新任务栏进度（0~1；1 表示完成并清除）"""
        try:
            if not getattr(self, "_tb", None) or not self._tb.available:
                return
            if frac is None:
                self._tb.indeterminate()
                self._tb.set_overlay(0)
            elif frac >= 0.999:
                self._tb.clear()
                self._tb.clear_overlay()
            else:
                self._tb.set(frac)
                self._tb.set_overlay(frac * 100)
        except Exception:
            pass

    def _set_global_progress(self, frac=None, text=None, done=None, total=None):
        """底部总进度条 + 悬浮小球（线程安全）"""
        # 窗口标题也显示进度（任务栏悬停可见）
        try:
            if frac is None:
                pass
            elif frac >= 0.999:
                self.title("CL 创造启动器")
            else:
                self.title(f"CL 创造启动器 · {text or '下载中'} {frac*100:.0f}%")
        except Exception:
            pass
        def apply():
            try:
                if frac is not None:
                    self.gbar_prog.set(max(0.0, min(1.0, frac)))
                    self.gbar_pct.configure(text=f"{frac*100:.1f}%")
                if text is not None:
                    self.gbar_lbl.configure(text=text, text_color=TEXT_SUB)
                if done is not None and total:
                    mb1 = done / 1048576
                    mb2 = total / 1048576
                    self.gbar_lbl.configure(text=f"{text or '下载中'}  {mb1:.1f}/{mb2:.1f} MB")
            except Exception:
                pass
        self._ui(apply)
        # 任务栏进度（小横杠变进度条）
        if frac is not None:
            self._ui(lambda: self._tb_set(frac))
        # 悬浮球
        try:
            if frac is not None:
                if frac >= 0.999:
                    self._ui(self._ball_hide)
                else:
                    self._ui(lambda: self._ball_update(frac, text or ""))
        except Exception:
            pass

    def _ball_update(self, frac, text=""):
        """底部悬浮小球：显示总下载百分比（可拖动）"""
        try:
            if not hasattr(self, "_ball") or self._ball is None or not self._ball.winfo_exists():
                w = self._ball = ctk.CTkToplevel(self)
                w.overrideredirect(True)
                w.attributes("-topmost", True)
                w.configure(fg_color=ACCENT)
                w.geometry("96x96+%d+%d" % (self.winfo_screenwidth() - 130,
                                            self.winfo_screenheight() - 180))
                self._ball_lbl = ctk.CTkLabel(w, text="0%", font=("Microsoft YaHei", 16, "bold"),
                                              text_color="#FFFFFF", fg_color="transparent")
                self._ball_lbl.pack(expand=True, fill="both")
                self._ball_tip = ctk.CTkLabel(w, text="", font=("Microsoft YaHei", 8),
                                              text_color="#EAF3FF", fg_color="transparent")
                self._ball_tip.pack(side="bottom", pady=(0, 6))
                for widget in (w, self._ball_lbl, self._ball_tip):
                    widget.bind("<Button-1>", self._ball_drag_start)
                    widget.bind("<B1-Motion>", self._ball_drag)
            self._ball_lbl.configure(text=f"{frac*100:.0f}%")
            self._ball_tip.configure(text=(text or "")[:10])
            self._ball.deiconify()
        except Exception:
            pass

    def _ball_drag_start(self, e):
        self._ball_dx, self._ball_dy = e.x_root - self._ball.winfo_x(), e.y_root - self._ball.winfo_y()

    def _ball_drag(self, e):
        try:
            self._ball.geometry(f"+{e.x_root - self._ball_dx}+{e.y_root - self._ball_dy}")
        except Exception:
            pass

    def _ball_hide(self):
        try:
            if getattr(self, "_ball", None) and self._ball.winfo_exists():
                self._ball.destroy()
        except Exception:
            pass
        self._ball = None

    def _open_url(self, url):
        try:
            import webbrowser
            webbrowser.open(url)
            self._log(f"已打开：{url}")
        except Exception as e:
            self._log(f"打开失败：{e}")

    def _jump_download(self, ver):
        """定位到某个版本：拉到列表后自动选中"""
        try:
            if not getattr(self, "_version_ids", None):
                self._log("正在拉取版本列表…")
                self._load_version_list()
                self.after(3000, lambda: self._jump_download(ver))
                return
            if ver in self._version_ids:
                self._choose_version(ver)
                self._log(f"已选中 {ver}，点右侧「开始下载」")
            else:
                self._log(f"版本列表里没有 {ver}（可能归在其它分类里）")
        except Exception as e:
            self._log(f"定位失败：{e}")

    def _set_version_list(self, ids, latest):
        self._version_ids = list(ids)
        for w in self.vlist.winfo_children():
            w.destroy()
        self.vrows.clear()

        # 卡片模式
        if self._dl_is_cards():
            vdir0 = core.MC_DIR / "versions"
            items = []
            for vid in ids:
                is_latest = vid == (latest.get("release") if latest else "")
                installed = (vdir0 / vid / f"{vid}.json").exists()
                items.append({
                    "id": vid, "slug": vid,
                    "title": vid + ("  ★" if is_latest else ""),
                    "desc": ("✅ 已安装" if installed else "未安装") +
                            " · 点「选择」后在右侧选加载器下载",
                    "downloads": 0, "source": "官方源",
                })
            self._dl_render(self.vlist, items,
                            install_cb=lambda it: self._choose_version(it["id"]),
                            install_text="选择", emoji="🎮")
            self.dl_status.configure(text=f"共 {len(ids)} 个正式版（卡片模式）", text_color=OK)
            return

        vdir = core.MC_DIR / "versions"
        for vid in ids:
            row = ctk.CTkFrame(self.vlist, fg_color=BG_CARD, corner_radius=8, height=34)
            row.pack(fill="x", padx=2, pady=1)
            row.pack_propagate(False)
            is_latest = vid == (latest.get("release") if latest else "")
            name = vid + ("  ★" if is_latest else "")
            ctk.CTkLabel(row, text=name, anchor="w", width=150,
                         font=("Microsoft YaHei", 11),
                         text_color=TEXT_MAIN if is_latest else TEXT_STRONG).pack(side="left", padx=(10, 0))
            installed = (vdir / vid / f"{vid}.json").exists()
            if installed:
                ctk.CTkLabel(row, text="已装", width=36, font=("Microsoft YaHei", 9),
                             text_color="#3FB950").pack(side="left")
            btn = ctk.CTkButton(row, text="选择", width=56, height=24, corner_radius=6,
                                fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                                font=("Microsoft YaHei", 10),
                                command=lambda v=vid: self._choose_version(v))
            btn.pack(side="right", padx=8)
            self.vrows[vid] = btn
        self.dl_status.configure(text=f"共 {len(ids)} 个正式版，点左侧「选择」", text_color=OK)

    def _choose_version(self, vid):
        self.chosen_mc = vid
        # 同步「下载到」目标到当前选中的版本
        try:
            if hasattr(self, "ms_target"):
                want = f"游戏版本 {vid}"
                vals = list(self.ms_target.cget("values") or [])
                if want not in vals:
                    vals.insert(0, want)
                    self.ms_target.configure(values=vals)
                self.ms_target.set(want)
        except Exception:
            pass
        self.sel_ver_lbl.configure(text=vid)
        self.dl_status.configure(text=f"已选 {vid}，右侧选加载器后点开始下载", text_color=OK)
        self._on_loader_change(self.loader_var.get())

    def _start_install(self):
        if not self.chosen_mc:
            self.dl_status.configure(text="请先在左侧选择游戏版本", text_color=DANGER)
            return
        if getattr(self, "_busy", False):
            return
        self._busy = True
        mc = self.chosen_mc
        loader = self.loader_var.get()
        lver = self.lver_var.get()
        src = self.src_var.get()
        if loader not in ("原版", "OptiFine") and lver in ("—", ""):
            self.dl_status.configure(text="请选择加载器版本", text_color=DANGER)
            self._busy = False
            return

        if not self._check_compat():
            self._busy = False
            return
        self.dl_progress.set(0)
        self.go_btn.configure(state="disabled", text="下载中…")
        self.dl_status.configure(text=f"正在开始下载 {mc}…", text_color="#E0A800")
        self._set_global_progress(text=f"准备下载 {mc}")
        self._dl_write(f"=== 开始：{mc} / {loader} {lver if loader != '原版' else ''} ===")

        def prog(done, total, text):
            pct = (done / total) if total else 0
            self.dl_queue.put(("progress", min(pct, 1), text))

        def work():
            ok = False
            try:
                self.dl_queue.put(("log", "① 下载游戏本体与资源…"))
                downloader.download_version(mc, src, core.MC_DIR,
                                            progress=prog,
                                            log=lambda m: self.dl_queue.put(("log", m)))
                if loader == "原版":
                    ok = True
                elif loader in ("Fabric", "Quilt"):
                    self.dl_queue.put(("log", f"② 安装 {loader} {lver}…"))
                    vid = loaders.install_fabric_like(loader, mc, lver, core.MC_DIR,
                                                      log=lambda m: self.dl_queue.put(("log", m)),
                                                      progress=prog)
                    self.dl_queue.put(("log", f"✅ 已生成版本：{vid}"))
                    ok = True
                elif loader in ("Forge", "NeoForge"):
                    java = loaders.find_java(core.MC_DIR)
                    if not java:
                        raise RuntimeError("找不到 Java，无法运行安装器")
                    self.dl_queue.put(("log", f"② 安装 {loader} {lver}（需要几分钟）…"))
                    vid = loaders.install_forge_like(loader, mc, lver, core.MC_DIR, java,
                                                     log=lambda m: self.dl_queue.put(("log", m)))
                    self.dl_queue.put(("log", f"✅ 已生成版本：{vid}"))
                    ok = True
                else:
                    self.dl_queue.put(("log", "OptiFine：请到 optifine.net 下载对应版本的 jar，"
                                              "放到 D:\\CL-Launcher\\optifine\\ 后重新点开始"))
                    ok = False
            except Exception as e:
                self.dl_queue.put(("log", f"❌ {e}"))
            self._busy = False
            self.dl_queue.put(("done", ok, mc))

        threading.Thread(target=work, daemon=True).start()

    def _target_text(self):
        try:
            p = str(core.MC_DIR)
            idx = p.rstrip("\\").split("\\")[-1] or p
            return f"下载到当前实例：{idx}  （{p}）"
        except Exception:
            return "下载到当前实例"

    def _refresh_target_lbl(self):
        try:
            if hasattr(self, "dl_target_lbl"):
                self.dl_target_lbl.configure(text=self._target_text())
        except Exception:
            pass

    def _install_done(self, ok, mc):
        self.go_btn.configure(state="normal", text="开始下载")
        if ok:
            self.dl_progress.set(1)
            self.dl_status.configure(text=f"✅ {mc} 准备完成（已装到当前实例）", text_color=OK)
            self._refresh_versions()
            # 自动选中刚装好的版本
            try:
                self._pick(mc)
            except Exception:
                pass
            self._refresh_target_lbl()
        else:
            self.dl_status.configure(text="❌ 未完成，看右侧日志", text_color=DANGER)

    def _drain_download(self):
        """主线程处理下载队列（线程安全）"""
        try:
            while True:
                item = self.dl_queue.get_nowait()
                kind = item[0]
                if kind == "status":
                    self.dl_status.configure(text=item[1], text_color=item[2])
                elif kind == "list":
                    self._set_version_list(item[1], item[2])
                elif kind == "allvers":
                    self._all_vers = item[1]
                    self._latest_ver = item[2]
                    self._apply_category()
                elif kind == "progress":
                    self.dl_progress.set(item[1])
                    self.dl_status.configure(text=f"{item[2]}  ({item[1]*100:.1f}%)",
                                             text_color=TEXT_SUB)
                elif kind == "log":
                    self._dl_write(item[1])
                elif kind == "done":
                    self._install_done(item[1], item[2])
                elif kind == "lvers":
                    self.lver_menu.configure(values=item[2] or ["无可用版本"])
                    self.lver_var.set(item[2][0] if item[2] else "无可用版本")
                    self.dl_status.configure(text=f"{item[1]} 共 {len(item[2])} 个版本", text_color=OK)
        except queue.Empty:
            pass
    # ================= 开服 =================
    def _build_server_tab(self):
        p = self.tab_server

        body = ctk.CTkFrame(p, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # ---------- 左：设置 ----------
        left = ctk.CTkFrame(body, fg_color=BG_CARD, corner_radius=12, width=350)
        left.pack(side="left", fill="both", padx=(0, 6))
        left.pack_propagate(False)

        sc = ctk.CTkScrollableFrame(left, fg_color="transparent")
        sc.pack(fill="both", expand=True, padx=4, pady=4)

        self.srv_sel_lbl = ctk.CTkLabel(sc, text="服务器设置（新建）", anchor="w",
                                        font=("Microsoft YaHei", 13, "bold"),
                                        text_color=TEXT_STRONG)
        self.srv_sel_lbl.pack(fill="x", padx=8, pady=(6, 8))

        def row(label, widget_fn, tip_text=None):
            r = ctk.CTkFrame(sc, fg_color="transparent")
            r.pack(fill="x", padx=8, pady=4)
            ctk.CTkLabel(r, text=label, width=84, anchor="w",
                         font=("Microsoft YaHei", 11),
                         text_color=TEXT_SUB).pack(side="left")
            w = widget_fn(r)
            w.pack(side="left")
            if tip_text:
                tip(w, tip_text)
            return w

        self.srv_type = row("服务端类型", lambda r: ctk.CTkOptionMenu(
            r, values=srv.SERVER_TYPES, width=210, height=30, corner_radius=8,
            fg_color=BG_BTN, button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11)),
            "原版：纯净服务端\nPaper：优化版 + 支持插件，最推荐\nFabric：模组服")

        ir = ctk.CTkFrame(sc, fg_color="transparent")
        ir.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(ir, text="服务器图标", width=84, anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(side="top", anchor="w")
        self.srv_icon_path = None
        self.srv_icon_lbl = ctk.CTkLabel(ir, text="未选择（默认图标）", anchor="w",
                                         font=("Microsoft YaHei", 10),
                                         text_color=TEXT_DIM, wraplength=230)
        self.srv_icon_lbl.pack(side="top", anchor="w", pady=(2, 4))
        irow = ctk.CTkFrame(ir, fg_color="transparent")
        irow.pack(side="top", fill="x")
        bi = ctk.CTkButton(irow, text="选择图标", width=88, height=28, corner_radius=6,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 10), command=self._pick_icon)
        bi.pack(side="left", padx=(0, 6))
        tip(bi, "选一张图作为服务器图标\n会弹出裁剪框，自己框选保留区域")
        bc = ctk.CTkButton(irow, text="清除", width=70, height=28, corner_radius=6,
                           fg_color=BG_BTN, hover_color="#3A1D1F",
                           text_color="#E5484D", font=("Microsoft YaHei", 10),
                           command=self._clear_icon)
        bc.pack(side="left")
        tip(bc, "取消已选的图标（如果服务器已创建，会问你要不要一起删除）")

        self.srv_icon_preview = ctk.CTkLabel(irow, text="", width=56, height=56,
                                             fg_color=BG_INPUT, corner_radius=6)
        self.srv_icon_preview.pack(side="left", padx=(12, 0))

        vr = ctk.CTkFrame(sc, fg_color="transparent")
        vr.pack(fill="x", padx=8, pady=4)
        ctk.CTkLabel(vr, text="游戏版本", width=84, anchor="w",
                     font=("Microsoft YaHei", 11), text_color=TEXT_SUB).pack(side="left")
        self.srv_ver = ctk.CTkComboBox(vr, values=["点右侧刷新"], width=140, height=30,
                                       corner_radius=8, fg_color=BG_BTN, border_width=0,
                                       button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11),
                                       dropdown_font=("Microsoft YaHei", 11), state="readonly")
        self.srv_ver.pack(side="left")
        tip(self.srv_ver, "服务器版本\n玩家的游戏版本必须和这里一致")
        b = ctk.CTkButton(vr, text="刷新", width=56, height=30, corner_radius=8,
                          fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                          font=("Microsoft YaHei", 10), command=self._load_srv_versions)
        b.pack(side="left", padx=4)
        tip(b, "获取可用版本列表")

        self.srv_name = row("服务器名", lambda r: ctk.CTkEntry(
            r, width=210, height=30, corner_radius=8, font=("Microsoft YaHei", 11)),
            "文件夹名，会建在 servers\\ 下\n建议英文，别用中文和空格")
        self.srv_name.insert(0, "my-server")

        self.srv_port = row("端口", lambda r: ctk.CTkEntry(
            r, width=100, height=30, corner_radius=8, font=("Microsoft YaHei", 11)),
            "默认 25565；开多个服才需要改")
        self.srv_port.insert(0, "25565")

        self.srv_players = row("最大玩家", lambda r: ctk.CTkEntry(
            r, width=100, height=30, corner_radius=8, font=("Microsoft YaHei", 11)),
            "同时在线人数上限")
        self.srv_players.insert(0, "20")

        self.srv_mem = row("服务器内存", lambda r: ctk.CTkEntry(
            r, width=100, height=30, corner_radius=8, font=("Microsoft YaHei", 11)),
            "单位 MB。2-3 人玩用 1024-2048\n人多或装插件用 3072 以上")
        self.srv_mem.insert(0, "2048")

        self.srv_low = row("低配模式", lambda r: ctk.CTkCheckBox(
            r, text="省内存 / 省 CPU", font=("Microsoft YaHei", 11),
            checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
            hover_color=ACCENT_HOVER, command=self._on_low_spec),
            "适合内存小（8G 或更少）或很卡的电脑\n"
            "开启后：服务器内存固定 1024MB、视距降到 4\n"
            "代价：玩家看不到远处的方块，画面加载变近")

        self.srv_online = row("正版验证", lambda r: ctk.CTkCheckBox(
            r, text="只有正版能进", font=("Microsoft YaHei", 11),
            checkbox_width=18, checkbox_height=18, fg_color=ACCENT,
            hover_color=ACCENT_HOVER),
            "勾选：只有正版账号能进（推荐）\n取消：离线账号也能进")
        self.srv_online.select()

        self.srv_motd = row("MOTD", lambda r: ctk.CTkEntry(
            r, width=210, height=30, corner_radius=8, font=("Microsoft YaHei", 11)),
            "多人游戏列表里显示的一句话介绍\n支持颜色代码，如 §a绿色 §c红色")
        self.srv_motd.insert(0, "CL 服务器")

        # 图标

        # 按钮
        br = ctk.CTkFrame(sc, fg_color="transparent")
        br.pack(fill="x", padx=8, pady=(10, 4))
        self.srv_go = ctk.CTkButton(br, text="创建并开服", height=36, corner_radius=10,
                                    fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                    font=("Microsoft YaHei", 12, "bold"),
                                    command=self._start_server)
        self.srv_go.pack(fill="x")
        tip(self.srv_go, "第一次会下载服务端（几十 MB）\n完成后自动弹窗启动服务器")

        bo = ctk.CTkButton(sc, text="打开服务器文件夹", height=30, corner_radius=8,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 11), command=self._open_server_dir)
        bo.pack(fill="x", padx=8, pady=4)
        tip(bo, "打开 servers 目录，每个服务器一个子文件夹")

        bnew = ctk.CTkButton(sc, text="＋ 新建一个服务器", height=30, corner_radius=8,
                             fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                             font=("Microsoft YaHei", 11),
                             command=self._new_server_form)
        bnew.pack(fill="x", padx=8, pady=(0, 4))
        tip(bnew, "清空设置，回到「新建」状态\n"
                  "这样再点「创建并开服」就是新建，不会覆盖已选中的服务器")

        bsave = ctk.CTkButton(sc, text="保存设置到选中服务器", height=30, corner_radius=8,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 11),
                              command=self._save_server_settings)
        bsave.pack(fill="x", padx=8, pady=(0, 6))
        tip(bsave, "把上面的端口 / 人数 / 内存 / MOTD / 正版验证 / 视距\n"
                   "写回选中的那个服务器\n"
                   "要求：先在下面「已有服务器」里点「选择」，并且服务器已停止")

        bm = ctk.CTkButton(sc, text="装模组 / 装插件", height=32, corner_radius=9,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 12), command=self._open_server_files)
        bm.pack(fill="x", padx=8, pady=(2, 8))
        tip(bm, "管理当前服务器的模组和插件\n"
                "可以启用/禁用/删除，也能从本地添加 jar")

        # 加入地址
        ah = ctk.CTkFrame(sc, fg_color="transparent")
        ah.pack(fill="x", padx=8, pady=(8, 2))
        ctk.CTkLabel(ah, text="好友加入地址", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(side="left")
        ba = ctk.CTkButton(ah, text="刷新", width=56, height=24, corner_radius=6,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 10), command=self._refresh_addresses)
        ba.pack(side="right")
        tip(ba, "重新检测局域网 / IPv6 / 公网地址\n换网络或换端口后点一下")

        self.addr_box = ctk.CTkFrame(sc, fg_color=BG_INPUT, corner_radius=10)
        self.addr_box.pack(fill="x", padx=8, pady=(0, 8))
        self.addr_labels = {}
        rows = [("lan", "同一 WiFi"), ("v6", "IPv6 直连"), ("v4", "公网 IPv4")]
        for key, name in rows:
            r = ctk.CTkFrame(self.addr_box, fg_color="transparent")
            r.pack(fill="x", padx=8, pady=2)
            # 先放复制按钮（右侧固定），再放文字，避免被长地址挤掉
            b = ctk.CTkButton(r, text="复制", width=46, height=22, corner_radius=6,
                              fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                              font=("Microsoft YaHei", 9),
                              command=lambda k=key: self._copy_addr(k))
            b.pack(side="right")
            ctk.CTkLabel(r, text=name, width=74, anchor="w",
                         font=("Microsoft YaHei", 10),
                         text_color=TEXT_DIM).pack(side="left")
            lbl = ctk.CTkLabel(r, text="检测中…", anchor="w",
                               font=("Consolas", 9), text_color=TEXT_STRONG)
            lbl.pack(side="left", fill="x", expand=True)
            self.addr_labels[key] = lbl
        tip(self.addr_box, "同一 WiFi 的朋友用第一个\n"
                           "异地朋友优先试 IPv6（你们都有 IPv6 就能直连）\n"
                           "IPv4 一般需要路由器端口映射才有用")

        # 已有服务器
        hdr = ctk.CTkFrame(sc, fg_color="transparent")
        hdr.pack(fill="x", padx=8, pady=(10, 2))
        ctk.CTkLabel(hdr, text="已有服务器", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(side="left")
        b3 = ctk.CTkButton(hdr, text="刷新", width=56, height=24, corner_radius=6,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 10), command=self._refresh_servers)
        b3.pack(side="right")
        tip(b3, "重新扫描 servers 文件夹")

        self.srv_list = ctk.CTkFrame(sc, fg_color=BG_INPUT, corner_radius=10)
        self.srv_list.pack(fill="x", padx=8, pady=(0, 10))

        # ---------- 右：日志 ----------
        right = ctk.CTkFrame(body, fg_color=BG_CARD, corner_radius=12)
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))

        rh = ctk.CTkFrame(right, fg_color="transparent")
        rh.pack(fill="x", padx=14, pady=(12, 4))
        # 监控卡片（自适应布局）
        self._stats_host = ctk.CTkFrame(right, fg_color="transparent")
        self._stats_host.pack(fill="x", padx=11, pady=(2, 6))
        self.stat_cards = {}
        self.stat_frames = []

        def card(title, key):
            c = ctk.CTkFrame(self._stats_host, fg_color=BG_INPUT, corner_radius=8,
                             height=52)
            ctk.CTkLabel(c, text=title, font=("Microsoft YaHei", 9),
                         text_color=TEXT_FAINT).pack(anchor="w", padx=7, pady=(4, 0))
            v = ctk.CTkLabel(c, text="—", font=("Consolas", 11, "bold"),
                             text_color=TEXT_STRONG)
            v.pack(anchor="w", padx=7)
            self.stat_cards[key] = v
            self.stat_frames.append(c)
            return c

        card("运行时间", "uptime")
        card("CPU", "cpu")
        card("内存", "mem")
        card("存储", "disk")
        card("网络", "net")

        self._stats_host.bind("<Configure>", self._on_stats_resize)
        self._stats_cols = 0
        self.after(60, lambda: self._layout_stats(self._stats_host.winfo_width()))

        ctk.CTkLabel(rh, text="服务器日志", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(side="left")
        bc2 = ctk.CTkButton(rh, text="聊天记录", width=80, height=24, corner_radius=6,
                            fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                            font=("Microsoft YaHei", 10), command=self._open_chat_window)
        bc2.pack(side="right", padx=(0, 6))
        tip(bc2, "查看服务器里的所有聊天记录\n只记录你打开面板之后收到的聊天")

        be = ctk.CTkButton(rh, text="导出日志", width=88, height=24, corner_radius=6,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 10), command=self._export_server_log)
        be.pack(side="right")

        self.srv_target = ctk.CTkLabel(right, text="当前目标：未选择（先「＋ 新建」或点下面的「选择」）",
                                       anchor="w", font=("Microsoft YaHei", 10),
                                       text_color=TEXT_DIM)
        self.srv_target.pack(fill="x", padx=14, pady=(0, 2))

        self.srv_progress = ctk.CTkProgressBar(right, height=10, corner_radius=5,
                                               progress_color=ACCENT)
        self.srv_progress.pack(fill="x", padx=14, pady=(2, 6))
        self.srv_progress.set(0)

        self.srv_log = ctk.CTkTextbox(right, corner_radius=10, fg_color=BG_INPUT, height=140,
                                      font=("Consolas", 10), text_color=TEXT_SUB)
        # 日志在控制条之后 pack，保证小窗时先给控制条留空间

        # 控制条（面板服式）
        ctrl = ctk.CTkFrame(right, fg_color="transparent")
        # ctrl 稍后 pack

        self.srv_cmd = ctk.CTkEntry(ctrl, height=30, corner_radius=8,
                                    placeholder_text="输入命令，如 say 你好 / list",
                                    font=("Consolas", 11))
        self.srv_cmd.pack(side="left", fill="x", expand=True)
        self.srv_cmd.bind("<Return>", lambda e: self._srv_send())
        tip(self.srv_cmd, "输入服务器指令，回车发送\n"
                          "注意：不用带斜杠，直接打指令名，例如\n"
                          "  list        查看在线玩家\n"
                          "  stop        关闭服务器\n"
                          "  op 玩家名    给管理员\n"
                          "  say 内容     全服说话")

        bs = ctk.CTkButton(ctrl, text="发送", width=56, height=30, corner_radius=8,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 11), command=self._srv_send)
        bs.pack(side="left", padx=(6, 0))
        tip(bs, "把左边的命令发给服务器")

        btns = ctk.CTkFrame(right, fg_color="transparent")
        # btns 稍后 pack

        for _c in range(4):
            btns.grid_columnconfigure(_c, weight=1, uniform="srvbtn")
        self.btn_start = ctk.CTkButton(btns, width=10, text="启动", height=30,
                                       corner_radius=8, fg_color=ACCENT,
                                       hover_color=ACCENT_HOVER,
                                       font=("Microsoft YaHei", 11),
                                       command=lambda: self._srv_start_embedded())
        self.btn_start.grid(row=0, column=0, sticky="ew", padx=2)
        tip(self.btn_start, "启动选中的服务器（输出显示在这里）")

        self.btn_stop = ctk.CTkButton(btns, width=10, text="停止并保存", height=30,
                                      corner_radius=8, fg_color="#3A1D1F",
                                      hover_color="#4A2326", text_color="#FF8A8A",
                                      font=("Microsoft YaHei", 11),
                                      command=self._srv_stop)
        self.btn_stop.grid(row=0, column=1, sticky="ew", padx=2)
        tip(self.btn_stop, "发送 stop 命令，服务器会保存世界再关闭\n这是最安全的关服方式")

        self.btn_restart = ctk.CTkButton(btns, width=10, text="重启", height=30,
                                         corner_radius=8, fg_color=BG_BTN,
                                         hover_color=BG_BTN_HOVER,
                                         font=("Microsoft YaHei", 11),
                                         command=self._srv_restart)
        self.btn_restart.grid(row=0, column=2, sticky="ew", padx=2)
        tip(self.btn_restart, "先保存关服，再自动重新启动")

        self.btn_kill = ctk.CTkButton(btns, width=10, text="强制结束", height=30,
                                      corner_radius=8, fg_color=BG_BTN,
                                      hover_color="#3A1D1F", text_color="#E5484D",
                                      font=("Microsoft YaHei", 11),
                                      command=self._srv_kill)
        self.btn_kill.grid(row=0, column=3, sticky="ew", padx=2)
        tip(self.btn_kill, "⚠️ 直接杀掉进程，不会保存\n只有卡死时再用")

        self.srv_state = ctk.CTkLabel(right, text="● 已停止", anchor="w",
                                      font=("Microsoft YaHei", 11),
                                      text_color=TEXT_DIM)
        self.srv_state.pack(fill="x", padx=18, pady=(0, 6))

        # —— 统一布局：底部控制条先占位，日志吃剩余空间 ——
        self.srv_state.pack_forget()
        self.srv_state.pack(side="bottom", fill="x", padx=18, pady=(0, 8))
        btns.pack_forget()
        btns.pack(side="bottom", fill="x", padx=14, pady=(0, 4))
        ctrl.pack_forget()
        ctrl.pack(side="bottom", fill="x", padx=14, pady=(4, 4))
        self.srv_log.pack(fill="both", expand=True, padx=14, pady=(0, 2))

        self.srv_log.configure(state="disabled")
        self._srv_write("服务器日志会显示在这里。\n")
        self._srv_write("关服方法：在服务器黑窗口里输入 stop 回车（会保存世界）")

    def _srv_write(self, msg):
        self.srv_log.configure(state="normal")
        self.srv_log.insert("end", msg + "\n")
        self.srv_log.see("end")
        self.srv_log.configure(state="disabled")

    def _load_srv_versions(self):
        self._srv_write("获取版本列表…")

        def work():
            try:
                vers, latest = downloader.get_versions("官方源")
                ids = [v["id"] for v in vers][:80]
                self.srv_queue.put(("versions", ids, latest))
            except Exception as e:
                self.srv_queue.put(("log", f"❌ 获取失败：{e}"))

        threading.Thread(target=work, daemon=True).start()

    def _keep_img(self, img):
        """保存图片引用，防止被垃圾回收（Tk 图片被收回会报 pyimage 不存在）"""
        if not hasattr(self, "_img_refs"):
            self._img_refs = []
        self._img_refs.append(img)
        if len(self._img_refs) > 40:
            self._img_refs = self._img_refs[-20:]
        return img

    def _sync_main_icon(self):
        """根据当前选中服务器的 server-icon.png 刷新主界面预览"""
        d = getattr(self, "current_srv_dir", None)
        try:
            if not d or not Path(d).exists():
                return
            f = Path(d) / "server-icon.png"
            if f.exists():
                from PIL import Image
                im = Image.open(f).convert("RGBA")
                self._icon_preview_img = self._keep_img(
                    ctk.CTkImage(light_image=im, dark_image=im, size=(56, 56)))
                self.srv_icon_preview.configure(image=self._icon_preview_img, text="",
                                                fg_color=BG_INPUT)
                self.srv_icon_path = str(f)
                self.srv_icon_lbl.configure(text="已加载：服务器当前图标",
                                            text_color="#3FB950")
            else:
                self._clear_icon_preview()
                self.srv_icon_path = None
                self.srv_icon_lbl.configure(text="未选择（默认图标）", text_color=TEXT_DIM)
        except Exception as e:
            self._srv_write(f"同步预览失败：{e}")

    def _pick_icon(self):
        from tkinter import filedialog
        p = filedialog.askopenfilename(
            title="选择服务器图标",
            filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp *.gif"), ("所有文件", "*.*")])
        if not p:
            return
        from crop_dialog import crop_image
        try:
            cropped = crop_image(self, p)
        except Exception as e:
            self._srv_write(f"❌ 裁剪窗口出错：{e}")
            return
        if not cropped:
            self._srv_write("已取消裁剪")
            return
        self.srv_icon_path = str(cropped)
        self.srv_icon_lbl.configure(text=f"已裁剪：{Path(p).name}（64×64）",
                                    text_color="#3FB950")
        self._srv_write(f"✅ 图标已裁剪：{Path(p).name}")
        try:
            from PIL import Image
            im = Image.open(cropped).convert("RGBA")
            self._icon_preview_img = self._keep_img(
                ctk.CTkImage(light_image=im, dark_image=im, size=(56, 56)))
            self.srv_icon_preview.configure(image=self._icon_preview_img, text="")
        except Exception as e:
            self._srv_write(f"预览失败：{e}")

        # 如果已经选中了服务器，立刻写进去（不用等创建）
        d = getattr(self, "current_srv_dir", None)
        if d and Path(d).exists():
            try:
                import shutil
                from pathlib import Path as _P
                shutil.copy2(cropped, _P(d) / "server-icon.png")
                self._srv_write(f"✅ 图标已写入服务器：{_P(d).name}")
                self._srv_write("提示：重启服务器后玩家才能看到新图标")
            except Exception as e:
                self._srv_write(f"写入服务器失败：{e}")
        else:
            self._srv_write("已选好图标，创建服务器时会自动写入")

    def _clear_icon_preview(self):
        """彻底清空预览图"""
        try:
            self.srv_icon_preview.configure(image=None, text="")
        except Exception:
            pass
        # 清掉控件内部引用（否则画面不刷新），
        # 但图片对象本身仍被 _img_refs 持有，不会被 GC
        try:
            self.srv_icon_preview._image = None
        except Exception:
            pass

    def _clear_icon(self):
        self.srv_icon_path = None
        self.srv_icon_lbl.configure(text="未选择（默认图标）", text_color=TEXT_DIM)
        self._clear_icon_preview()
        try:
            self.srv_icon_preview.configure(fg_color="transparent")
        except Exception:
            pass
        # 如果已有服务器，顺手把它上面的图标也删掉
        d = self._server_dir_now()
        if d and (d / "server-icon.png").exists():
            from tkinter import messagebox
            if messagebox.askyesno("恢复默认", "要同时删除这个服务器当前的图标吗？"):
                try:
                    (d / "server-icon.png").unlink()
                    self._srv_write(f"图标已恢复默认：{d.name}")
                except Exception as e:
                    self._srv_write(f"❌ 删除失败：{e}")

    def _on_stats_resize(self, event):
        if abs(event.width - getattr(self, "_stats_last_w", 0)) > 8:
            self._stats_last_w = event.width
            self._layout_stats(event.width)

    def _layout_stats(self, width):
        """按可用宽度决定每行几张卡片"""
        if width <= 1:
            return
        if width >= 620:
            cols = 5
        elif width >= 470:
            cols = 3
        elif width >= 300:
            cols = 2
        else:
            cols = 1
        if cols == getattr(self, "_stats_cols", 0):
            return
        self._stats_cols = cols
        for i, c in enumerate(self.stat_frames):
            c.grid_forget()
        for i, c in enumerate(self.stat_frames):
            r, cc = divmod(i, cols)
            c.grid(row=r, column=cc, padx=2, pady=2, sticky="nsew")
        for cc in range(cols):
            self._stats_host.grid_columnconfigure(cc, weight=1, uniform="stat")

    def _update_stats(self):
        """刷新监控卡片（每 2 秒）"""
        proc = getattr(self, "srv_proc", None)
        if proc and proc.running():
            pid = proc.proc.pid
            d = srv.proc_stats(pid)
            if d:
                self.stat_cards["uptime"].configure(
                    text=srv.fmt_uptime(d.get("uptime", 0)))
                self.stat_cards["cpu"].configure(text=f"{d.get('cpu', 0):.1f}%")
                tot = d.get("sys_total_mb", 0)
                mem = d.get("mem_mb", 0)
                self.stat_cards["mem"].configure(
                    text=f"{mem:.0f} / {tot:.0f} MB" if tot else f"{mem:.0f} MB")
                self.stat_cards["net"].configure(
                    text=f"↑{d.get('net_out',0)/1048576:.1f} / ↓{d.get('net_in',0)/1048576:.1f} MB")
        if getattr(self, "_disk_mb", None) is not None:
            self.stat_cards["disk"].configure(text=f"{self._disk_mb:.0f} MB")
        self.after(2000, self._update_stats)

    def _srv_restart(self):
        if not (getattr(self, "srv_proc", None) and self.srv_proc.running()):
            self._srv_write("服务器没在运行，直接点「启动」")
            return
        self._srv_write("正在重启（先保存再启动）…")

        def work():
            self.srv_proc.stop()
            self.srv_queue.put(("srvstate", "已停止"))
            self.srv_queue.put(("restart", self.current_srv_dir))

        threading.Thread(target=work, daemon=True).start()

    def _server_dir_now(self):
        d = getattr(self, "current_srv_dir", None)
        if d and Path(d).exists():
            return Path(d)
        # 没选就用第一个已有服务器
        if srv.SERVER_DIR.exists():
            for x in sorted(srv.SERVER_DIR.iterdir()):
                if x.is_dir() and (x / "启动服务器.bat").exists():
                    return x
        return None

    def _open_server_files(self):
        d = self._server_dir_now()
        if not d:
            self._srv_write("还没有服务器，先创建一个")
            return
        win = ctk.CTkToplevel(self)
        win.title(f"装模组 / 装插件 — {d.name}")
        win.geometry("620x560")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text=f"服务器：{d.name}", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=18, pady=(14, 6))

        tabs = ctk.CTkTabview(win, fg_color=BG_MAIN)
        tabs.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        tab_mod = tabs.add("模组")
        tab_plug = tabs.add("插件")

        def build(tab, sub, title):
            bar = ctk.CTkFrame(tab, fg_color="transparent")
            bar.pack(fill="x", pady=(0, 6))
            info = ctk.CTkLabel(bar, text="", anchor="w",
                                font=("Microsoft YaHei", 10), text_color=TEXT_DIM)
            info.pack(side="left")
            lst = ctk.CTkScrollableFrame(tab, fg_color=BG_INPUT, corner_radius=10)
            lst.pack(fill="both", expand=True)
            folder = d / sub
            folder.mkdir(parents=True, exist_ok=True)

            def refresh():
                for w in lst.winfo_children():
                    w.destroy()
                files = []
                if folder.exists():
                    for f in sorted(folder.iterdir()):
                        if f.is_file() and (f.name.endswith(".jar") or f.name.endswith(".jar.disabled")):
                            files.append(f)
                info.configure(text=f"{title}：{len(files)} 个  |  {folder}")
                if not files:
                    ctk.CTkLabel(lst, text=f"还没有{title}，点右上角「添加」",
                                 font=("Microsoft YaHei", 10),
                                 text_color=TEXT_FAINT).pack(pady=16)
                    return
                for f in files:
                    enabled = f.name.endswith(".jar")
                    row = ctk.CTkFrame(lst, fg_color=BG_CARD, corner_radius=8, height=34)
                    row.pack(fill="x", padx=4, pady=2)
                    row.pack_propagate(False)
                    nm = f.name[:-9] if not enabled else f.name
                    ctk.CTkLabel(row, text=nm, anchor="w", font=("Consolas", 10),
                                 text_color=TEXT_STRONG if enabled else TEXT_FAINT,
                                 ).pack(side="left", padx=(10, 0))
                    ctk.CTkLabel(row, text="启用" if enabled else "已禁用", width=52,
                                 font=("Microsoft YaHei", 9),
                                 text_color="#3FB950" if enabled else TEXT_DIM,
                                 ).pack(side="right", padx=4)

                    def toggle(path=f):
                        try:
                            if path.name.endswith(".jar"):
                                path.rename(path.with_name(path.name + ".disabled"))
                            else:
                                path.rename(path.with_name(path.name[:-9]))
                        except Exception as e:
                            self._srv_write(f"切换失败：{e}")
                        refresh()

                    def remove(path=f):
                        from tkinter import messagebox
                        if not messagebox.askyesno("删除", f"确定删除？\n{path.name}"):
                            return
                        try:
                            path.unlink()
                        except Exception:
                            pass
                        refresh()

                    ctk.CTkButton(row, text="删", width=36, height=22, corner_radius=6,
                                  fg_color="transparent", hover_color="#3A1D1F",
                                  text_color="#E5484D", font=("Microsoft YaHei", 10),
                                  command=remove).pack(side="right", padx=2)
                    ctk.CTkButton(row, text="启停", width=46, height=22, corner_radius=6,
                                  fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                                  font=("Microsoft YaHei", 10),
                                  command=toggle).pack(side="right", padx=2)

            def add_files():
                from tkinter import filedialog
                ps = filedialog.askopenfilenames(title=f"选择{title} jar",
                                                 filetypes=[("Mod/Plugin", "*.jar")])
                n = 0
                for p in ps:
                    try:
                        import shutil
                        shutil.copy2(p, folder / Path(p).name)
                        n += 1
                    except Exception as e:
                        self._srv_write(f"复制失败 {Path(p).name}: {e}")
                if n:
                    self._srv_write(f"✅ 已添加 {n} 个{title}到 {d.name}")
                refresh()

            ctk.CTkButton(bar, text="＋ 添加 jar", width=100, height=26, corner_radius=6,
                          fg_color=ACCENT, hover_color=ACCENT_HOVER,
                          font=("Microsoft YaHei", 10), command=add_files).pack(side="right")
            rb = ctk.CTkButton(bar, text="刷新", width=58, height=26, corner_radius=6,
                               fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                               font=("Microsoft YaHei", 10), command=refresh)
            rb.pack(side="right", padx=6)
            refresh()

        build(tab_mod, "mods", "模组")
        build(tab_plug, "plugins", "插件")

        # ---- 图标标签 ----
        tab_icon = tabs.add("图标")
        ctk.CTkLabel(tab_icon, text="服务器图标（64×64，显示在玩家的多人游戏列表里）",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", pady=(4, 8))

        icon_box = ctk.CTkFrame(tab_icon, fg_color=BG_INPUT, corner_radius=10, height=120)
        icon_box.pack(fill="x", pady=(0, 8))
        icon_box.pack_propagate(False)
        pv = ctk.CTkLabel(icon_box, text="当前：默认图标", width=110, height=100)
        pv.pack(pady=8)

        def refresh_icon():
            f = d / "server-icon.png"
            if f.exists():
                try:
                    from PIL import Image
                    import customtkinter as _c
                    im = Image.open(f).convert("RGBA")
                    img = _c.CTkImage(light_image=im, dark_image=im, size=(64, 64))
                    pv.configure(image=img, text="")
                    pv._img_ref = img
                    state[0] = True
                    return
                except Exception:
                    pass
            pv.configure(image=None, text="当前：默认图标（无）")
            try:
                pv._image = None      # 清控件内部引用，画面才会刷新
            except Exception:
                pass
            state[0] = False

        state = [False]

        def choose_icon():
            from tkinter import filedialog
            p = filedialog.askopenfilename(
                title="选择服务器图标",
                filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp")])
            if not p:
                return
            from crop_dialog import crop_image
            cropped = crop_image(win, p)
            if not cropped:
                return
            import shutil
            try:
                shutil.copy2(cropped, d / "server-icon.png")
                try:
                    pv._image = None
                except Exception:
                    pass
                refresh_icon()
                self._sync_main_icon()
                self._srv_write(f"✅ 服务器图标已更新：{d.name}")
                self._srv_write("提示：重启服务器后玩家才能看到新图标")
            except Exception as e:
                self._srv_write(f"❌ 设置图标失败：{e}")

        def reset_icon():
            from tkinter import messagebox
            if not state[0]:
                messagebox.showinfo("提示", "当前就是默认图标")
                return
            if not messagebox.askyesno("恢复默认", "删除服务器图标，恢复成默认图标？"):
                return
            try:
                (d / "server-icon.png").unlink()
                self._sync_main_icon()
                self._srv_write(f"图标已恢复默认：{d.name}")
            except Exception as e:
                self._srv_write(f"❌ 删除失败：{e}")
            refresh_icon()

        row = ctk.CTkFrame(tab_icon, fg_color="transparent")
        row.pack(fill="x", before=icon_box, pady=(0, 6))
        ctk.CTkButton(row, text="选择新图标", width=120, height=32, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11), command=choose_icon).pack(side="left", padx=4)
        ctk.CTkButton(row, text="恢复默认图标", width=120, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color="#3A1D1F", text_color="#E5484D",
                      font=("Microsoft YaHei", 11), command=reset_icon).pack(side="left", padx=4)
        ctk.CTkButton(row, text="刷新", width=70, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11), command=refresh_icon).pack(side="left", padx=4)

        refresh_icon()

        ctk.CTkLabel(win, text="提示：装完模组/插件要重启服务器才生效",
                     font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(pady=(0, 10))

    def _on_low_spec(self):
        on = bool(self.srv_low.get())
        if on:
            # 记住原来的内存，关掉时恢复
            try:
                self._mem_before_low = int(self.srv_mem.get())
            except Exception:
                self._mem_before_low = 2048
            if self._mem_before_low == 1024:
                self._mem_before_low = 2048
            self.srv_mem.delete(0, "end")
            self.srv_mem.insert(0, "1024")
            self._srv_write(f"低配模式已开：内存 1024MB（原 {self._mem_before_low}MB）、视距 4")
        else:
            back = getattr(self, "_mem_before_low", 2048)
            self.srv_mem.delete(0, "end")
            self.srv_mem.insert(0, str(back))
            self._srv_write(f"低配模式已关：内存恢复 {back}MB、视距恢复 8")

    def _new_server_form(self):
        """回到新建状态：清空选中，重置默认值"""
        self.current_srv_dir = None
        def setv(w, v):
            try:
                w.delete(0, "end"); w.insert(0, str(v))
            except Exception:
                pass
        setv(self.srv_name, "my-server")
        setv(self.srv_port, "25565")
        setv(self.srv_players, "20")
        setv(self.srv_mem, "2048")
        setv(self.srv_motd, "CL 服务器")
        self.srv_online.select()
        self.srv_low.deselect()
        self.srv_icon_path = None
        try:
            self.srv_icon_lbl.configure(text="未选择（默认图标）", text_color=TEXT_DIM)
        except Exception:
            pass
        self._clear_icon_preview()
        try:
            self.srv_target.configure(text="当前目标：新建服务器",
                                      text_color="#3FB950")
            self.srv_sel_lbl.configure(text="服务器设置（新建）", text_color=TEXT_STRONG)
        except Exception:
            pass
        self._srv_write("已切到「新建服务器」模式：填好名字后点「创建并开服」")

    def _select_server(self, path: Path):
        """选中已有服务器，把它的配置读进设置区"""
        self.current_srv_dir = Path(path)
        props = srv.read_properties(path)
        # 识别服务端类型和版本
        try:
            info = srv.detect_server_info(path)
            if info.get("kind"):
                self.srv_type.set(info["kind"])
            ver = info.get("version") or ""
            if ver:
                vals = list(self.srv_ver.cget("values") or [])
                if ver not in vals:
                    vals.append(ver)
                    self.srv_ver.configure(values=vals)
                self.srv_ver.set(ver)
        except Exception:
            pass
        def setv(widget, val):
            try:
                widget.delete(0, "end")
                widget.insert(0, str(val))
            except Exception:
                pass
        setv(self.srv_port, props.get("server-port", "25565"))
        setv(self.srv_players, props.get("max-players", "20"))
        setv(self.srv_motd, props.get("motd", "CL 服务器"))
        setv(self.srv_mem, srv.server_memory_hint(path))
        online = str(props.get("online-mode", "true")).lower() == "true"
        if online:
            self.srv_online.select()
        else:
            self.srv_online.deselect()
        vd = props.get("view-distance", "8")
        if str(vd).strip() in ("4", "3", "2"):
            self.srv_low.select()
        else:
            self.srv_low.deselect()
        try:
            self.srv_name.delete(0, "end")
            self.srv_name.insert(0, Path(path).name)
        except Exception:
            pass
        # 图标同步
        icon_file = Path(path) / "server-icon.png"
        try:
            if icon_file.exists():
                self.srv_icon_path = str(icon_file)
                self.srv_icon_lbl.configure(text="已加载：服务器当前图标",
                                            text_color="#3FB950")
                from PIL import Image
                im = Image.open(icon_file).convert("RGBA")
                self._icon_preview_img = self._keep_img(
                    ctk.CTkImage(light_image=im, dark_image=im, size=(56, 56)))
                self.srv_icon_preview.configure(image=self._icon_preview_img, text="")
            elif getattr(self, "srv_icon_path", None) and Path(self.srv_icon_path).exists():
                # 服务器还没有图标，但用户已经选好了 → 保留，并提示保存
                self.srv_icon_lbl.configure(text="已选新图标（点保存后写入这个服务器）",
                                            text_color="#E0A800")
                self._srv_write("你之前选好的图标仍然保留，点「保存设置到选中服务器」即可写入")
            else:
                self.srv_icon_path = None
                self.srv_icon_lbl.configure(text="未选择（默认图标）", text_color=TEXT_DIM)
                self.srv_icon_preview.configure(image=None, text="")
                try:
                    self.srv_icon_preview._image = None
                except Exception:
                    pass
        except Exception:
            pass
        self._srv_write(f"已选择服务器：{Path(path).name}（改完点「保存设置」；要新建点「＋ 新建一个服务器」）")
        try:
            self.srv_target.configure(text=f"当前目标：已有服务器「{Path(path).name}」",
                                      text_color=ACCENT)
            self.srv_sel_lbl.configure(text=f"服务器设置 — {Path(path).name}（已加载）",
                                       text_color="#3FB950")
        except Exception:
            pass
        self._refresh_servers()

    def _save_server_settings(self):
        d = getattr(self, "current_srv_dir", None)
        if not d or not Path(d).exists():
            self._srv_write("先点「已有服务器」里的「选择」选中一个服务器")
            return
        if getattr(self, "srv_proc", None) and self.srv_proc.running():
            self._srv_write("服务器正在运行，请先「停止并保存」再改配置")
            return
        try:
            port = int(self.srv_port.get())
            players = int(self.srv_players.get())
            mem = 1024 if self.srv_low.get() else int(self.srv_mem.get())
        except ValueError:
            self._srv_write("端口/人数/内存必须是数字")
            return
        online = bool(self.srv_online.get())
        motd = self.srv_motd.get().strip() or "CL 服务器"
        vd = 4 if self.srv_low.get() else 8
        ok = srv.save_properties(Path(d), {
            "server-port": port,
            "max-players": players,
            "online-mode": "true" if online else "false",
            "motd": motd,
            "view-distance": vd,
            "simulation-distance": vd,
        })
        # 内存写进启动脚本
        try:
            java = srv.find_java()
            if java:
                srv.write_start_bat(Path(d), srv.ServerProc(Path(d), mem).find_jar(), mem, java)
        except Exception as e:
            self._srv_write(f"启动脚本更新失败：{e}")
        if ok:
            self._srv_write(f"✅ 设置已保存到 {Path(d).name}（重启服务器生效）")
        else:
            self._srv_write("❌ 保存失败，检查目录权限")

        # 一并写入图标
        icon_src = getattr(self, "srv_icon_path", None)
        if icon_src and Path(icon_src).exists():
            try:
                import shutil as _sh
                dst = Path(d) / "server-icon.png"
                if Path(icon_src).resolve() != dst.resolve():
                    _sh.copy2(icon_src, dst)
                self._srv_write("🖼️ 服务器图标已写入")
            except Exception as e:
                self._srv_write(f"图标写入失败：{e}")

    def _srv_start_embedded(self, path=None):
        """在面板里启动服务器"""
        d = Path(path) if path else getattr(self, "current_srv_dir", None)
        if not d:
            self._srv_write("先在「已有服务器」里点「启动」，或创建一个新服")
            return
        if getattr(self, "srv_proc", None) and self.srv_proc.running():
            self._srv_write("服务器已经在运行了")
            return
        self.current_srv_dir = d
        try:
            mem = int(self.srv_mem.get())
        except Exception:
            mem = 2048
        self.srv_proc = srv.ServerProc(d, mem)
        try:
            self.srv_proc.start(on_line=lambda line: self.srv_queue.put(("srvline", line)))
            self.srv_state.configure(text="● 运行中", text_color="#3FB950")
            try:
                self._disk_mb = srv.dir_size_mb(d)
            except Exception:
                self._disk_mb = None
            self._srv_write(f"▶ 服务器已启动：{d.name}（内存 {mem}MB）")
            self._srv_write("在下面输入命令，或用「停止并保存」关服")
            self._srv_write("在下面输入命令，或用「停止并保存」关服")
        except Exception as e:
            self._srv_write(f"❌ 启动失败：{e}")
            self.srv_state.configure(text="● 启动失败", text_color=DANGER)

    def _srv_send(self):
        cmd = self.srv_cmd.get().strip()
        if not cmd:
            return
        if not (getattr(self, "srv_proc", None) and self.srv_proc.running()):
            self._srv_write("服务器没在运行")
            return
        self.srv_proc.send(cmd)
        self._srv_write(f"> {cmd}")
        self.srv_cmd.delete(0, "end")

    def _srv_stop(self):
        if not (getattr(self, "srv_proc", None) and self.srv_proc.running()):
            self._srv_write("服务器没在运行")
            return
        self._srv_write("正在停止（保存世界中，请稍等）…")
        self.srv_state.configure(text="● 停止中", text_color="#E0A800")

        def work():
            ok = self.srv_proc.stop()
            self.srv_queue.put(("srvstate", "已停止" if ok else "强制结束"))

        threading.Thread(target=work, daemon=True).start()

    def _srv_kill(self):
        if not (getattr(self, "srv_proc", None) and self.srv_proc.running()):
            return
        from tkinter import messagebox
        if not messagebox.askyesno("强制结束",
                                   "强制结束不会保存世界，可能损坏存档。\n确定要这么做吗？"):
            return
        self.srv_proc.kill()
        self.srv_state.configure(text="● 已停止", text_color=TEXT_DIM)
        self._srv_write("⛔ 已强制结束服务器进程")

    def _open_chat_window(self):
        if getattr(self, "_chat_win", None) and self._chat_win.winfo_exists():
            self._chat_win.lift()
            self._refresh_chat_window()
            return
        win = ctk.CTkToplevel(self)
        win.title("服务器聊天记录")
        win.geometry("560x600")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        self._chat_win = win

        ctk.CTkLabel(win, text="服务器聊天记录", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=16, pady=(14, 2))
        ctk.CTkLabel(win, text="从你打开面板开始记录；重启启动器会清空",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=16, pady=(0, 8))

        box = ctk.CTkTextbox(win, corner_radius=10, fg_color=BG_INPUT,
                             font=("Microsoft YaHei", 11), text_color=TEXT_STRONG)
        box.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self._chat_box = box

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(0, 12))

        def do_send():
            txt = entry.get().strip()
            if not txt:
                return
            if getattr(self, "srv_proc", None) and self.srv_proc.running():
                self.srv_proc.send(f"say {txt}")
                entry.delete(0, "end")
            else:
                self._srv_write("服务器没在运行")

        entry = ctk.CTkEntry(row, height=32, corner_radius=8,
                             placeholder_text="以服务器身份发言（say）",
                             font=("Microsoft YaHei", 11))
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: do_send())
        tip(entry, "在这里打的字会以服务器身份发到游戏里\n相当于控制台执行 say 内容")
        ctk.CTkButton(row, text="发送", width=60, height=32, corner_radius=8,
                      fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=do_send).pack(side="left", padx=(6, 0))

        self._refresh_chat_window()

    def _refresh_chat_window(self):
        box = getattr(self, "_chat_box", None)
        if not box or not box.winfo_exists():
            return
        lines = getattr(self, "chat_lines", [])
        box.configure(state="normal")
        box.delete("1.0", "end")
        if not lines:
            box.insert("end", "（还没有聊天记录）\n\n在游戏里发句话试试。")
        else:
            for name, msg in lines:
                box.insert("end", f"{name}：{msg}\n")
        box.see("end")
        box.configure(state="disabled")

    def _export_server_log(self):
        import zipfile, os
        from datetime import datetime as _dt
        out_dir = apppaths.app_dir() / "exports"
        out_dir.mkdir(exist_ok=True)
        stamp = _dt.now().strftime("%Y%m%d-%H%M%S")
        zp = out_dir / f"服务器日志-{stamp}.zip"
        try:
            with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("服务器日志.txt", self.srv_log.get("1.0", "end"))
            self._srv_write(f"📦 已导出：{zp.name}")
            os.startfile(str(out_dir))
        except Exception as e:
            self._srv_write(f"❌ 导出失败：{e}")

    def _refresh_addresses(self):
        try:
            port = int(self.srv_port.get())
        except Exception:
            port = 25565
        for lbl in getattr(self, "addr_labels", {}).values():
            lbl.configure(text="检测中…", text_color=TEXT_DIM)

        def work():
            try:
                a = srv.join_addresses(port)
                a["diag"] = srv.diagnose()
                self.srv_queue.put(("addr", a))
            except Exception as e:
                self.srv_queue.put(("addr", {"lan": "", "v6": "", "v4": "",
                                             "err": str(e), "diag": {}}))

        threading.Thread(target=work, daemon=True).start()

    def _copy_addr(self, key):
        lbl = self.addr_labels.get(key)
        if not lbl:
            return
        txt = lbl.cget("text")
        if not txt or txt in ("检测中…", "不可用", "无"):
            self._srv_write("这个地址还不可用，先点「刷新」")
            return
        self.clipboard_clear()
        self.clipboard_append(txt)
        self._srv_write(f"📋 已复制：{txt}　发给好友即可")

    def _refresh_servers(self):
        for w in self.srv_list.winfo_children():
            w.destroy()
        if not srv.SERVER_DIR.exists():
            ctk.CTkLabel(self.srv_list, text="还没有创建过服务器",
                         font=("Microsoft YaHei", 10),
                         text_color=TEXT_FAINT).pack(pady=10)
            return
        found = 0
        for d in sorted(srv.SERVER_DIR.iterdir()):
            if not d.is_dir() or not (d / "启动服务器.bat").exists():
                continue
            found += 1
            is_cur = (getattr(self, "current_srv_dir", None)
                      and Path(self.current_srv_dir) == d)
            row = ctk.CTkFrame(self.srv_list,
                               fg_color=ACCENT_SOFT if is_cur else BG_CARD,
                               corner_radius=8)
            row.pack(fill="x", padx=4, pady=3)

            ctk.CTkLabel(row, text=d.name, anchor="w",
                         font=("Microsoft YaHei", 11),
                         text_color=TEXT_STRONG).pack(fill="x", padx=10, pady=(6, 2))

            brow = ctk.CTkFrame(row, fg_color="transparent")
            brow.pack(fill="x", padx=6, pady=(0, 6))
            for i in range(4):
                brow.grid_columnconfigure(i, weight=1, uniform="srvrow")

            bs = ctk.CTkButton(brow, text="选择", width=10, height=26, corner_radius=6,
                               fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                               font=("Microsoft YaHei", 10),
                               command=lambda p=d: self._select_server(p))
            bs.grid(row=0, column=0, sticky="ew", padx=2)
            tip(bs, "选中这个服务器\n上面的设置会切换成它的配置，改完点「保存设置」")

            b2 = ctk.CTkButton(brow, text="文件夹", width=10, height=26, corner_radius=6,
                               fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                               font=("Microsoft YaHei", 10),
                               command=lambda p=d: self._open_folder(p))
            b2.grid(row=0, column=1, sticky="ew", padx=2)
            tip(b2, "打开服务器目录\n可以改 server.properties、放插件、换图标")

            b = ctk.CTkButton(brow, text="启动", width=10, height=26, corner_radius=6,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              font=("Microsoft YaHei", 10),
                              command=lambda p=d: self._launch_existing(p))
            b.grid(row=0, column=2, sticky="ew", padx=2)
            tip(b, "启动这个服务器，日志显示在右边面板")

            bd = ctk.CTkButton(brow, text="删除", width=10, height=26, corner_radius=6,
                               fg_color=BG_BTN, hover_color="#4A2326",
                               text_color="#E5484D",
                               font=("Microsoft YaHei", 10),
                               command=lambda p=d: self._delete_server(p))
            bd.grid(row=0, column=3, sticky="ew", padx=2)
            tip(bd, "删除整个服务器\n包括世界存档、模组、插件、配置\n删了找不回来，会先问一次")
        if found == 0:
            ctk.CTkLabel(self.srv_list, text="还没有创建过服务器",
                         font=("Microsoft YaHei", 10),
                         text_color=TEXT_FAINT).pack(pady=10)

    def _delete_server(self, path: Path):
        """删除整个服务器（不可逆，二次确认）"""
        from tkinter import messagebox
        path = Path(path)
        if getattr(self, "srv_proc", None) and self.srv_proc.running():
            if getattr(self, "current_srv_dir", None) and Path(self.current_srv_dir) == path:
                messagebox.showwarning("服务器正在运行",
                                       "这个服务器正在运行，请先点「停止并保存」再删除。")
                return
        # 统计内容
        try:
            size = srv.dir_size_mb(path)
            has_world = (path / "world").exists()
        except Exception:
            size, has_world = 0, False
        detail = f"服务器：{path.name}\n占用：{size:.0f} MB\n"
        if has_world:
            detail += "\n⚠️ 这个服务器有世界存档，删除后玩家建筑全部消失！\n"
        detail += "\n确定要永久删除吗？（无法恢复）"
        if not messagebox.askyesno("删除服务器", detail, icon="warning"):
            return
        # 再确认一次
        if not messagebox.askyesno("最后确认",
                                   f"真的要删除「{path.name}」吗？\n\n"
                                   "这会删掉整个世界、模组、插件和配置。\n"
                                   "点「是」立刻删除，没有回收站。",
                                   icon="warning"):
            return
        try:
            import shutil
            shutil.rmtree(path)
            self._srv_write(f"🗑️ 已删除服务器：{path.name}")
            if getattr(self, "current_srv_dir", None) and Path(self.current_srv_dir) == path:
                self.current_srv_dir = None
            self._refresh_servers()
        except Exception as e:
            messagebox.showerror("删除失败", f"{e}\n\n可能文件正被占用，先关掉相关窗口再试。")

    def _open_folder(self, path: Path):
        import os
        os.startfile(str(path))

    def _launch_existing(self, path: Path):
        try:
            mem = int(self.srv_mem.get())
        except Exception:
            mem = 2048
        try:
            srv.launch(path, mem)
            self._srv_write(f"已启动服务器：{path.name}")
            self._srv_write("关服方法：在那个黑窗口里输入 stop 然后回车（会保存世界）")
        except Exception as e:
            self._srv_write(f"❌ 启动失败：{e}")

    def _open_server_dir(self):
        import os
        srv.SERVER_DIR.mkdir(parents=True, exist_ok=True)
        os.startfile(str(srv.SERVER_DIR))

    def _start_server(self):
        if getattr(self, "_srv_busy", False):
            return
        self._srv_busy = True
        self.srv_go.configure(state="disabled", text="准备中…")
        self.srv_progress.set(0)

        mc = self.srv_ver.get()
        kind = self.srv_type.get()
        name = self.srv_name.get().strip() or "my-server"
        try:
            port = int(self.srv_port.get())
            players = int(self.srv_players.get())
            mem = int(self.srv_mem.get())
        except ValueError:
            self._srv_write("❌ 端口/人数/内存必须是数字")
            self._srv_busy = False
            self.srv_go.configure(state="normal", text="创建并开服")
            return
        online = bool(self.srv_online.get())
        motd = self.srv_motd.get().strip() or "CL 服务器"

        # 如果目标目录已存在 → 问清楚是覆盖还是新建
        target = srv.SERVER_DIR / name
        if target.exists() and any(target.iterdir()):
            from tkinter import messagebox
            same = (getattr(self, "current_srv_dir", None)
                    and Path(self.current_srv_dir) == target)
            if same:
                msg = (f"「{name}」就是你刚才选中的服务器。\n\n"
                       "要【重新创建】（会重新下载服务端、覆盖配置）吗？\n"
                       "如果只是想改设置，请点「保存设置到选中服务器」。\n"
                       "如果是要建一个新的，请改个服务器名。")
            else:
                msg = (f"目录 servers\\{name} 已经存在（{srv.dir_size_mb(target):.0f} MB）。\n\n"
                       "继续会往里写文件，可能覆盖已有配置。\n"
                       "要换个名字新建吗？")
            if not messagebox.askyesno("目录已存在", msg, icon="warning"):
                self._srv_busy = False
                self.srv_go.configure(state="normal", text="创建并开服")
                self._srv_write("已取消（改个服务器名再点，或先点「＋ 新建一个服务器」）")
                return

        self._srv_write(f"=== 创建 {kind} | {mc} | 端口 {port} ===")

        def prog(done, total, text):
            pct = (done / total) if total else 0
            self.srv_queue.put(("progress", min(pct, 1), text))

        def work():
            try:
                low = bool(self.srv_low.get())
                mem2 = 1024 if low else mem
                sdir = srv.prepare(mc, kind, name, port, players, online, mem2, motd,
                                   log=lambda m: self.srv_queue.put(("log", m)),
                                   progress=prog, low_spec=low)
                self.srv_queue.put(("ready", sdir))
            except Exception as e:
                self.srv_queue.put(("failed", str(e)))
            self._srv_busy = False

        threading.Thread(target=work, daemon=True).start()

    def _drain_server(self):
        try:
            while True:
                item = self.srv_queue.get_nowait()
                k = item[0]
                if k == "log":
                    self._srv_write(item[1])
                elif k == "progress":
                    self.srv_progress.set(item[1])
                    self._srv_write(f"{item[2]}  ({item[1]*100:.0f}%)")
                elif k == "versions":
                    self.srv_ver.configure(values=item[1])
                    pick = item[2].get("release") if item[2] else item[1][0]
                    self.srv_ver.set(pick if pick in item[1] else item[1][0])
                    self._srv_write(f"共 {len(item[1])} 个版本可选")
                elif k == "addr":
                    a = item[1]
                    diag = a.get("diag") or {}
                    mapping = {"lan": a.get("lan"), "v6": a.get("v6"), "v4": a.get("v4")}
                    for key, val in mapping.items():
                        lbl = self.addr_labels.get(key)
                        if not lbl:
                            continue
                        d = diag.get(key) or {}
                        if d and not d.get("ok"):
                            lbl.configure(text=f"不支持 · {d.get('msg','')}",
                                          text_color=DANGER)
                        elif val:
                            lbl.configure(text=val, text_color="#3FB950")
                        else:
                            lbl.configure(text="不可用", text_color=DANGER)
                    if a.get("err"):
                        self._srv_write(f"⚠️ 地址检测出错：{a['err']}")
                    v6d = diag.get("v6") or {}
                    v4d = diag.get("v4") or {}
                    if v6d.get("ok"):
                        self._srv_write("✅ 你有公网 IPv6：异地朋友优先发这个地址")
                    if v4d and not v4d.get("ok"):
                        self._srv_write("⚠️ IPv4 不能用于联机：" + str(v4d.get("msg", "")))
                elif k == "ready":
                    if getattr(self, "srv_icon_path", None):
                        try:
                            if srv.set_icon(Path(item[1]), Path(self.srv_icon_path)):
                                self._srv_write("✅ 服务器图标已设置（64×64）")
                        except Exception as e:
                            self._srv_write(f"⚠️ 图标设置失败：{e}")
                    self.srv_progress.set(1)
                    self.srv_go.configure(state="normal", text="创建并开服")
                    self._refresh_servers()
                    self._srv_write("✅ 准备完成，正在启动服务器…")
                    self._refresh_addresses()
                    self.current_srv_dir = Path(item[1])
                    self._srv_start_embedded(Path(item[1]))
                elif k == "srvline":
                    self._srv_write(item[1])
                    low = item[1].lower()
                    if "done (" in low or "for help, type" in low:
                        self.srv_state.configure(text="● 运行中", text_color="#3FB950")
                    if "stopping server" in low:
                        self.srv_state.configure(text="● 停止中", text_color="#E0A800")
                    # 抓聊天：<玩家名> 内容
                    import re as _re
                    mm = _re.search(r"<([^<>]{1,20})>\s(.+)$", item[1])
                    if mm:
                        if not hasattr(self, "chat_lines"):
                            self.chat_lines = []
                        self.chat_lines.append((mm.group(1), mm.group(2)))
                        if len(self.chat_lines) > 1000:
                            self.chat_lines = self.chat_lines[-1000:]
                        self._refresh_chat_window()
                elif k == "srvstate":
                    self.srv_state.configure(text=f"● {item[1]}", text_color=TEXT_DIM)
                elif k == "restart":
                    self._srv_start_embedded(Path(item[1]))
                elif k == "failed":
                    self.srv_go.configure(state="normal", text="创建并开服")
                    self._srv_write(f"❌ {item[1]}")
        except queue.Empty:
            pass

    def _log(self, text):
        """写入启动日志区 + 日志文件"""
        try:
            self.log.configure(state="normal")
            self.log.insert("end", text + "\n")
            self.log.see("end")
            self.log.configure(state="disabled")
        except Exception:
            pass
        if self.log_fp:
            try:
                self.log_fp.write(text + "\n")
                self.log_fp.flush()
            except Exception:
                pass
    def _ui(self, fn):
        """把界面更新丢到主线程执行（线程安全）"""
        if not hasattr(self, "_ui_q"):
            self._ui_q = queue.Queue()
        self._ui_q.put(fn)

    def _drain(self):
        # 先跑 UI 任务
        try:
            if not hasattr(self, "_ui_q"):
                self._ui_q = queue.Queue()
            while True:
                fn = self._ui_q.get_nowait()
                try:
                    fn()
                except Exception:
                    pass
        except queue.Empty:
            pass
        try:
            while True:
                msg = self.q.get_nowait()
                if isinstance(msg, str) and msg.startswith("__JAVA_MISSING__"):
                    self._offer_download_java(msg[len("__JAVA_MISSING__"):])
                elif msg == "__JAVA_READY__":
                    self._log("Java 已就绪，正在重新启动…")
                    self.launch_btn.configure(state="normal", text="启 动 游 戏")
                    self.after(300, self._launch)
                elif msg == "__JAVA_FAILED__":
                    self.launch_btn.configure(state="normal", text="启 动 游 戏")
                else:
                    self._log(msg)
        except queue.Empty:
            pass
        if self.proc and self.proc.poll() is not None:
            code = self.proc.returncode
            self.proc = None
            self.launch_btn.configure(state="normal", text="启 动 游 戏")
            self._finish(code)
        self._drain_download()
        self._drain_server()
        self.after(120, self._drain)

    # ================= 启动 =================
    def _open_skin_dialog(self):
        import tempfile
        acc = core.load_account()
        if not acc or not core.account_valid(acc):
            messagebox.showinfo("提示", "先登录正版账号（点「登录」），才能管理皮肤/披风。\n\n"
                                        "离线模式的皮肤需要装 CustomSkinLoader 模组。")
            return

        win = ctk.CTkToplevel(self)
        win.title("皮肤 / 披风 / 账号")
        win.geometry("560x600")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text=f"账号：{acc.get('name', '?')}", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=18, pady=(14, 2))
        state_lbl = ctk.CTkLabel(win, text="正在读取皮肤/披风…", anchor="w",
                                 font=("Microsoft YaHei", 10),
                                 text_color=TEXT_DIM)
        state_lbl.pack(fill="x", padx=18, pady=(0, 8))

        body = ctk.CTkFrame(win, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=14, pady=(0, 8))

        # ---- 皮肤 ----
        skin_card = ctk.CTkFrame(body, corner_radius=10, fg_color=BG_CARD)
        skin_card.pack(side="left", fill="both", expand=True, padx=4)
        ctk.CTkLabel(skin_card, text="皮肤", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(fill="x", padx=12, pady=(10, 4))
        skin_img = ctk.CTkLabel(skin_card, text="加载中…", width=160, height=200,
                                fg_color=BG_INPUT, corner_radius=8)
        skin_img.pack(pady=6)
        skin_info = ctk.CTkLabel(skin_card, text="", font=("Microsoft YaHei", 10),
                                 text_color=TEXT_DIM)
        skin_info.pack(pady=(0, 6))

        # ---- 披风 ----
        cape_card = ctk.CTkFrame(body, corner_radius=10, fg_color=BG_CARD)
        cape_card.pack(side="left", fill="both", expand=True, padx=4)
        ctk.CTkLabel(cape_card, text="披风", anchor="w",
                     font=("Microsoft YaHei", 12, "bold"),
                     text_color=TEXT_SUB).pack(fill="x", padx=12, pady=(10, 4))
        cape_img = ctk.CTkLabel(cape_card, text="加载中…", width=160, height=200,
                                fg_color=BG_INPUT, corner_radius=8)
        cape_img.pack(pady=6)
        cape_info = ctk.CTkLabel(cape_card, text="", font=("Microsoft YaHei", 10),
                                 text_color=TEXT_DIM, wraplength=200)
        cape_info.pack(pady=(0, 6))

        q = queue.Queue()

        def apply_assets(msg):
            if msg[0] == "err":
                state_lbl.configure(text=f"❌ 读取失败：{msg[1]}", text_color=DANGER)
                return
            _, skin_path, variant, cape_path, cape_alias = msg
            from PIL import Image
            if skin_path:
                try:
                    im = Image.open(skin_path).convert("RGBA")
                    big = im.resize((160, 160), Image.NEAREST)
                    img = ctk.CTkImage(light_image=big, dark_image=big, size=(160, 160))
                    skin_img.configure(image=img, text="")
                    skin_img._img = img
                    skin_info.configure(text=f"变体：{variant}")
                except Exception:
                    skin_img.configure(text="皮肤图打不开")
            else:
                skin_img.configure(text="无自定义皮肤\n（使用默认）")
                skin_info.configure(text="")
            if cape_path:
                try:
                    im = Image.open(cape_path).convert("RGBA")
                    big = im.resize((160, 160), Image.NEAREST)
                    img = ctk.CTkImage(light_image=big, dark_image=big, size=(160, 160))
                    cape_img.configure(image=img, text="")
                    cape_img._img = img
                    cape_info.configure(text=f"当前：{cape_alias}")
                except Exception:
                    pass
            else:
                cape_img.configure(text="没有披风")
                cape_info.configure(text="Mojang 不开放自定义披风上传\n"
                                          "只能显示账号已有的披风")
            state_lbl.configure(text="✅ 已读取账号资料", text_color="#3FB950")

        def drain():
            try:
                while True:
                    apply_assets(q.get_nowait())
            except queue.Empty:
                pass
            if win.winfo_exists():
                win.after(150, drain)

        def load_assets():
            tok = acc.get("access_token")

            def work():
                try:
                    prof = auth_ms.get_profile_full(tok)
                except Exception as e:
                    q.put(("err", str(e)))
                    return
                import tempfile
                skin_path = ""
                variant = ""
                skins = prof.get("skins", [])
                if skins:
                    s = skins[0]
                    variant = "纤细(Slim)" if s.get("variant") == "SLIM" else "经典(Classic)"
                    p = Path(tempfile.gettempdir()) / "CL-skin-now.png"
                    if s.get("url") and auth_ms.download_image(s["url"], p):
                        skin_path = str(p)
                cape_path = ""
                cape_alias = ""
                capes = prof.get("capes", [])
                active = [c for c in capes if c.get("state") == "ACTIVE"]
                if active:
                    c = active[0]
                    cape_alias = c.get("alias", "有披风")
                    p2 = Path(tempfile.gettempdir()) / "CL-cape-now.png"
                    if c.get("url") and auth_ms.download_image(c["url"], p2):
                        cape_path = str(p2)
                q.put(("ok", skin_path, variant, cape_path, cape_alias))

            threading.Thread(target=work, daemon=True).start()

        win.after(150, drain)
        load_assets()

        def pick_skin():
            from tkinter import filedialog
            p = filedialog.askopenfilename(title="选择皮肤 PNG（64×64 或 64×32）",
                                           filetypes=[("PNG 皮肤", "*.png")])
            if not p:
                return
            from PIL import Image
            try:
                im = Image.open(p)
                w, h = im.size
            except Exception as e:
                messagebox.showerror("打不开", str(e))
                return
            if (w, h) not in ((64, 64), (64, 32)):
                if not messagebox.askyesno(
                        "尺寸可能不对",
                        f"这张图是 {w}×{h}，Minecraft 皮肤应该是 64×64 或 64×32。\n\n仍要上传吗？"):
                    return
            variant = "slim" if messagebox.askyesno(
                "手臂样式", "是「纤细（Slim，3 像素手臂）」皮肤吗？\n\n"
                            "选「是」= Slim（Alex 那种细手臂）\n选「否」= Classic（Steve 那种粗手臂）") else "classic"
            state_lbl.configure(text="正在上传皮肤…", text_color="#E0A800")
            win.update()

            def work():
                try:
                    auth_ms.upload_skin(acc.get("access_token"), Path(p), variant)
                    win.after(0, lambda: state_lbl.configure(
                        text="✅ 皮肤已上传（重启游戏生效）", text_color="#3FB950"))
                    win.after(400, load_assets)
                except Exception as e:
                    win.after(0, lambda: state_lbl.configure(
                        text=f"❌ 上传失败：{e}", text_color=DANGER))
            threading.Thread(target=work, daemon=True).start()

        def reset_skin():
            if not messagebox.askyesno("恢复默认皮肤", "把皮肤恢复成默认（Steve/Alex）？"):
                return
            try:
                auth_ms.reset_skin(acc.get("access_token"))
                state_lbl.configure(text="✅ 已恢复默认皮肤", text_color="#3FB950")
                win.after(400, load_assets)
            except Exception as e:
                state_lbl.configure(text=f"❌ {e}", text_color=DANGER)

        btns = ctk.CTkFrame(win, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(0, 6))
        b1 = ctk.CTkButton(btns, text="上传皮肤", width=100, height=32, corner_radius=8,
                           fg_color=ACCENT, hover_color=ACCENT_HOVER,
                           font=("Microsoft YaHei", 11), command=pick_skin)
        b1.pack(side="left", padx=4)
        tip(b1, "选一张 64×64 PNG 皮肤上传到你的正版账号\n"
                "上传后重启游戏才看得到")
        b2 = ctk.CTkButton(btns, text="恢复默认", width=90, height=32, corner_radius=8,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 11), command=reset_skin)
        b2.pack(side="left", padx=4)
        tip(b2, "删除自定义皮肤，恢复默认")
        b3 = ctk.CTkButton(btns, text="切换账号", width=100, height=32, corner_radius=8,
                           fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                           font=("Microsoft YaHei", 11),
                           command=lambda: (win.destroy(), self._ms_login()))
        b3.pack(side="left", padx=4)
        tip(b3, "重新登录，换另一个微软账号")
        ctk.CTkButton(btns, text="关闭", width=80, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="right", padx=4)

        ctk.CTkLabel(win, text="离线模式的皮肤需要装 CustomSkinLoader 模组，启动器暂不提供离线皮肤",
                     font=("Microsoft YaHei", 9), text_color=TEXT_FAINT).pack(pady=(0, 10))

        threading.Thread(target=load_assets, daemon=True).start()

    def _open_loader_dialog(self):
        if not self.selected:
            messagebox.showinfo("提示", "先在左侧选一个版本")
            return
        vdir = core.MC_DIR / "versions" / self.selected
        info = {"loader": "原版", "version": "", "mc": ""}
        try:
            info = loaders.detect_loader(vdir)
        except Exception:
            pass

        win = ctk.CTkToplevel(self)
        win.title(f"修改加载器 — {self.selected}")
        win.geometry("520x560")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text=f"当前版本：{self.selected}", anchor="w",
                     font=("Microsoft YaHei", 14, "bold"),
                     text_color=TEXT_MAIN).pack(fill="x", padx=18, pady=(14, 2))
        ctk.CTkLabel(win,
                     text=f"当前加载器：{info['loader']} {info['version']}　"
                          f"基础游戏版本：{info['mc'] or '未识别'}",
                     anchor="w", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18, pady=(0, 10))

        card = ctk.CTkFrame(win, corner_radius=10, fg_color=BG_CARD)
        card.pack(fill="x", padx=16, pady=(0, 8))

        r1 = ctk.CTkFrame(card, fg_color="transparent")
        r1.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(r1, text="新加载器", width=76, anchor="w",
                     font=("Microsoft YaHei", 12), text_color=TEXT_SUB).pack(side="left")
        ld_var = ctk.StringVar(value="Fabric")
        ld_menu = ctk.CTkOptionMenu(r1, values=["Fabric", "Quilt", "Forge", "NeoForge"],
                                    variable=ld_var, width=170, height=30, corner_radius=8,
                                    fg_color=BG_BTN, button_color=BG_BTN_HOVER,
                                    font=("Microsoft YaHei", 11))
        ld_menu.pack(side="left")
        tip(ld_menu, "Fabric / Quilt：轻量，加载快\n"
                     "Forge / NeoForge：大型整合包常用，安装慢")

        r2 = ctk.CTkFrame(card, fg_color="transparent")
        r2.pack(fill="x", padx=14, pady=(6, 12))
        ctk.CTkLabel(r2, text="加载器版本", width=76, anchor="w",
                     font=("Microsoft YaHei", 12), text_color=TEXT_SUB).pack(side="left")
        lv_var = ctk.StringVar(value="点「获取版本」")
        lv_menu = ctk.CTkComboBox(r2, values=["点「获取版本」"], variable=lv_var,
                                  width=170, height=30, corner_radius=8,
                                  fg_color=BG_BTN, border_width=0,
                                  button_color=BG_BTN_HOVER, font=("Microsoft YaHei", 11),
                                  dropdown_font=("Microsoft YaHei", 11), state="readonly")
        lv_menu.pack(side="left", padx=(0, 8))

        # 进度条 + 状态
        self._ld_bar = ctk.CTkProgressBar(win, height=10, corner_radius=5,
                                          progress_color=ACCENT)
        self._ld_bar.pack(fill="x", padx=16, pady=(2, 2))
        self._ld_bar.set(0)
        self._ld_status = ctk.CTkLabel(win, text="就绪", anchor="w",
                                       font=("Microsoft YaHei", 10),
                                       text_color=TEXT_DIM)
        self._ld_status.pack(fill="x", padx=16, pady=(0, 6))

        def busy_start(text):
            try:
                self._ld_bar.configure(mode="indeterminate")
                self._ld_bar.start()
            except Exception:
                pass
            self._ld_status.configure(text=text, text_color="#E0A800")

        def busy_stop(text="", color=TEXT_DIM):
            try:
                self._ld_bar.stop()
                self._ld_bar.configure(mode="determinate")
            except Exception:
                pass
            if text:
                self._ld_status.configure(text=text, text_color=color)

        def set_progress(pct, text=""):
            try:
                self._ld_bar.stop()
                self._ld_bar.configure(mode="determinate")
                self._ld_bar.set(max(0.0, min(1.0, pct)))
            except Exception:
                pass
            if text:
                self._ld_status.configure(text=text, text_color=TEXT_SUB)

        logbox = ctk.CTkTextbox(win, corner_radius=10, fg_color=BG_INPUT,
                                font=("Consolas", 10), text_color=TEXT_SUB)
        logbox.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        logbox.configure(state="disabled")

        def wlog(msg):
            logbox.configure(state="normal")
            logbox.insert("end", str(msg) + "\n")
            logbox.see("end")
            logbox.configure(state="disabled")

        q = queue.Queue()

        def drain():
            try:
                while True:
                    kind, val = q.get_nowait()
                    if kind == "log":
                        wlog(val)
                    elif kind == "busy_stop":
                        busy_stop(val, DANGER)
                    elif kind == "prog":
                        set_progress(val[0], val[1])
                    elif kind == "vers":
                        if val:
                            lv_menu.configure(values=val)
                            lv_var.set(val[0])
                            wlog(f"获取到 {len(val)} 个版本，默认选最新 {val[0]}")
                            busy_stop(f"搜索完成，共 {len(val)} 个版本", "#3FB950")
                        else:
                            wlog("没有可用版本（这个加载器可能不支持该 MC 版本）")
                            busy_stop("没有可用版本", DANGER)
                    elif kind == "done":
                        if val:
                            wlog(f"✅ 完成：新版本「{val}」已生成")
                            self._refresh_versions()
                            set_progress(1, f"安装完成：{val}")
                        else:
                            busy_stop("安装失败", DANGER)
                        btn.configure(state="normal", text="开始安装")
            except queue.Empty:
                pass
            if win.winfo_exists():
                win.after(120, drain)

        def fetch_versions():
            mc = info["mc"]
            if not mc:
                wlog("❌ 识别不出基础游戏版本，无法获取加载器版本")
                return
            ld = ld_var.get()
            wlog(f"获取 {ld} 支持的 {mc} 版本…")
            busy_start(f"正在搜索 {ld} 版本（可能要 30-60 秒，服务器在国外）…")

            def work():
                try:
                    vs = loaders.get_loader_versions(ld, mc)
                    q.put(("vers", vs))
                except Exception as e:
                    q.put(("log", f"❌ {e}"))
                    q.put(("busy_stop", "获取失败", DANGER))
            threading.Thread(target=work, daemon=True).start()

        def do_install():
            mc = info["mc"]
            if not mc:
                wlog("❌ 识别不出基础游戏版本")
                return
            ld = ld_var.get()
            lv = lv_var.get()
            if lv in ("点「获取版本」", ""):
                wlog("先点「获取版本」并选一个加载器版本")
                return
            btn.configure(state="disabled", text="安装中…")
            busy_start("正在安装加载器…")
            set_progress(0, "准备中…")
            src_dir = vdir

            def work():
                try:
                    if ld in ("Fabric", "Quilt"):
                        vid = loaders.install_fabric_like(
                            ld, mc, lv, core.MC_DIR,
                            log=lambda m: q.put(("log", m)),
                            progress=lambda d, t, s: q.put(("prog", ((d / t) if t else 0, s))))
                    else:
                        java = loaders.find_java(core.MC_DIR)
                        if not java:
                            raise RuntimeError("找不到 Java，无法运行安装器")
                        q.put(("prog", (0.15, "下载安装器…")))
                        vid = loaders.install_forge_like(
                            ld, mc, lv, core.MC_DIR, java,
                            log=lambda m: q.put(("log", m)))
                        q.put(("prog", (0.9, "安装器已完成")))
                    q.put(("done", vid))
                except Exception as e:
                    q.put(("log", f"❌ 安装失败：{e}"))
                    q.put(("done", ""))
            threading.Thread(target=work, daemon=True).start()

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(0, 14))
        ctk.CTkButton(row, text="获取版本", width=96, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=fetch_versions).pack(side="left", padx=(0, 8))
        btn = ctk.CTkButton(row, text="开始安装", width=110, height=32, corner_radius=8,
                            fg_color=ACCENT, hover_color=ACCENT_HOVER,
                            font=("Microsoft YaHei", 12, "bold"),
                            command=do_install)
        btn.pack(side="left", padx=4)

        def export_ld_log():
            import zipfile, os
            from datetime import datetime as _dt
            out_dir = apppaths.app_dir() / "exports"
            out_dir.mkdir(exist_ok=True)
            stamp = _dt.now().strftime("%Y%m%d-%H%M%S")
            zp = out_dir / f"加载器安装-{stamp}.zip"
            try:
                txt = logbox.get("1.0", "end")
                info_txt = (f"版本：{self.selected}\n"
                            f"当前加载器：{info['loader']} {info['version']}\n"
                            f"基础游戏版本：{info['mc']}\n"
                            f"目标加载器：{ld_var.get()} {lv_var.get()}\n")
                with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
                    z.writestr("安装日志.txt", txt)
                    z.writestr("安装信息.txt", info_txt)
                wlog(f"📦 已导出：{zp}")
                os.startfile(str(out_dir))
            except Exception as e:
                wlog(f"❌ 导出失败：{e}")

        ctk.CTkButton(row, text="导出日志", width=88, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=export_ld_log).pack(side="right", padx=(0, 6))
        tip(row.winfo_children()[-1], "把这个窗口的安装日志打包\n包含当前版本/加载器/安装过程")

        ctk.CTkButton(row, text="关闭", width=80, height=32, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=win.destroy).pack(side="right")

        wlog("会新建一个版本目录，原来的版本不受影响。")
        win.after(120, drain)

    def _refresh_loader_info(self):
        """更新启动页显示的当前加载器"""
        try:
            if not getattr(self, "selected", None):
                self.loader_info_lbl.configure(text="—")
                return
            vdir = core.MC_DIR / "versions" / self.selected
            info = loaders.detect_loader(vdir)
            if info["loader"] == "原版":
                self.loader_info_lbl.configure(text="原版（无加载器）",
                                               text_color=TEXT_DIM)
            else:
                self.loader_info_lbl.configure(
                    text=f"{info['loader']} {info['version']}", text_color="#3FB950")
        except Exception:
            pass

    def _launch(self):
        # 防止连点启动多个游戏进程
        if getattr(self, "_launching", False):
            self._log("游戏正在启动中，请稍候…")
            return
        self._launching = True
        try:
            self._precheck_then_launch()
        finally:
            self.after(1500, lambda: setattr(self, "_launching", False))

    def _precheck_then_launch(self):
        """启动前检查文件完整性"""
        if not getattr(self, "selected", None):
            self._launch_impl()
            return
        ver = self.selected
        try:
            res = verify.verify_version(ver)
        except Exception:
            self._launch_impl()
            return
        if res.get("ok"):
            self._log(f"✅ 完整性检查通过（{res.get('summary','')}）")
            self._launch_impl()
            return

        detail = verify.detail_text(res, 6)
        win = ctk.CTkToplevel(self)
        win.title("文件不完整")
        win.geometry("520x440")
        win.configure(fg_color=BG_MAIN)
        win.transient(self)
        win.grab_set()

        ctk.CTkLabel(win, text="⚠️ 这个版本的文件不完整", anchor="w",
                     font=("Microsoft YaHei", 15, "bold"),
                     text_color="#E0A800").pack(fill="x", padx=18, pady=(16, 2))
        ctk.CTkLabel(win, text=f"版本：{ver}　缺少：{res.get('summary','')}",
                     anchor="w", font=("Microsoft YaHei", 11),
                     text_color=TEXT_SUB).pack(fill="x", padx=18, pady=(0, 8))

        box = ctk.CTkTextbox(win, corner_radius=10, fg_color=BG_INPUT,
                             font=("Consolas", 10), text_color=TEXT_STRONG)
        box.pack(fill="both", expand=True, padx=16, pady=(0, 8))
        box.insert("1.0", detail)
        box.configure(state="disabled")

        ctk.CTkLabel(win, text="推荐「自动修复」，会补下缺失文件后自动启动",
                     anchor="w", font=("Microsoft YaHei", 10),
                     text_color=TEXT_DIM).pack(fill="x", padx=18)

        row = ctk.CTkFrame(win, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 14))

        def do_repair():
            win.destroy()
            self._repair_then_launch(ver)

        def do_force():
            win.destroy()
            self._log("⚠️ 已选择强制进入（不修复缺失文件）")
            self._launch_impl()

        def do_cancel():
            win.destroy()
            self._log("已取消启动（可手动补文件后再试）")

        ctk.CTkButton(row, text="自动修复并启动", width=130, height=34,
                      corner_radius=8, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                      font=("Microsoft YaHei", 11, "bold"),
                      command=do_repair).pack(side="left", padx=4)
        ctk.CTkButton(row, text="强制进入", width=96, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=do_force).pack(side="left", padx=4)
        ctk.CTkButton(row, text="取消", width=80, height=34, corner_radius=8,
                      fg_color=BG_BTN, hover_color=BG_BTN_HOVER,
                      font=("Microsoft YaHei", 11),
                      command=do_cancel).pack(side="right", padx=4)

    def _repair_then_launch(self, ver):
        """补下缺失文件，完成后再启动"""
        self._log(f"开始修复 {ver} 的缺失文件…")
        self.launch_btn.configure(state="disabled", text="修复中…")

        def work():
            try:
                base = ""
                try:
                    info = loaders.detect_loader(core.MC_DIR / "versions" / ver)
                    base = info.get("mc") or ""
                except Exception:
                    pass
                if not base:
                    base = ver
                src = self.cfg.get("source", "官方源")
                downloader.download_version(
                    base, src, core.MC_DIR,
                    progress=lambda d, tt, s: self.q.put(f"[修复] {s} {d}/{tt}"),
                    log=lambda m: self.q.put(f"[修复] {m}"))
                res2 = verify.verify_version(ver)
                if res2.get("ok"):
                    self.q.put(f"✅ 修复完成（{res2.get('summary','')}），正在启动…")
                    self._ui(lambda: self.launch_btn.configure(state="normal", text="启 动 游 戏"))
                    self._ui(lambda: self._launch_impl())
                else:
                    self.q.put(f"⚠️ 仍有缺失：{res2.get('summary','')}（可强制进入或手动补）")
                    self._ui(lambda: self.launch_btn.configure(state="normal", text="启 动 游 戏"))
            except Exception as e:
                self.q.put(f"❌ 修复失败：{e}")
                self._ui(lambda: self.launch_btn.configure(state="normal", text="启 动 游 戏"))
        threading.Thread(target=work, daemon=True).start()

    def _launch_impl(self):
        if not self.selected:
            self._log("请先选择版本")
            return
        name = self.name_entry.get().strip() or "Player"
        try:
            mem = int(self.mem_entry.get().strip())
        except ValueError:
            mem = 2048
        mem = max(512, min(mem, 8192))
        core.PLAYER = name
        core.MEMORY_MB = mem
        core.VERSION = self.selected
        self.cfg.update(player=name, memory=mem)
        save_cfg(self.cfg)

        core.ensure_dirs()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.log_path = core.LOG_DIR / f"run-{stamp}.log"
        try:
            self.log_fp = open(self.log_path, "w", encoding="utf-8")
        except Exception:
            self.log_fp = None

        self.launch_btn.configure(state="disabled", text="启 动 中…")
        self.status.configure(text=f"日志: {self.log_path.name}", text_color=TEXT_DIM)
        self._log(f"=== {datetime.now():%Y-%m-%d %H:%M:%S} 启动 {self.selected} | {name} | {mem}MB ===")
        threading.Thread(target=self._run_game, daemon=True).start()

    def _run_game(self):
        import subprocess
        try:
            cmd = core.build_cmd()
            self.q.put("参数构建完成，正在启动 Java…")
            # 启动前把语言设为简体中文
            if self.cfg.get("auto_chinese", True):
                try:
                    core.ensure_chinese(core.game_dir_for(core.VERSION))
                except Exception:
                    pass
            self.proc = subprocess.Popen(
                cmd, cwd=str(core.MC_DIR / "versions" / core.VERSION),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=(0x08000000 if sys.platform == "win32" else 0))
            for line in self.proc.stdout:
                line = line.rstrip()
                if line:
                    self.q.put(line)
        except Exception as e:
            msg = str(e)
            if "需要 Java" in msg:
                # 缺 Java：让用户决定是否自动下载
                self.q.put(f"⚠️ {msg.splitlines()[0]}")
                self.q.put("__JAVA_MISSING__" + msg)
            else:
                self.q.put(f"❌ 启动失败: {e}")
            self.proc = None

    def _offer_download_java(self, msg):
        """提示并可自动下载所需 Java 运行时"""
        import re
        m = re.search(r"需要 Java (\d+)", msg)
        if not m:
            return
        need = int(m.group(1))
        comp = java_dl.component_for(need)
        if not messagebox.askyesno(
                f"缺少 Java {need}",
                f"这个版本需要 Java {need}，你电脑上没有。\n\n"
                f"要现在自动下载吗？（约 180 MB，几分钟）\n"
                f"来源：Mojang 官方，下完直接能用。"):
            self._log("已取消 Java 下载")
            self.launch_btn.configure(state="normal", text="启 动 游 戏")
            return

        self._log(f"开始下载 Java {need}（{comp}）…")
        target = Path.home() / "AppData" / "Roaming" / ".minecraft" / "runtime" / comp

        def work():
            try:
                import time as _t
                t0 = _t.time()
                exe = java_dl.download_runtime(
                    comp, target,
                    log=lambda s: self.q.put(s),
                    progress=lambda d, tot: self.q.put(
                        f"Java 下载中 {d}/{tot}（{d*100//max(1,tot)}%）"))
                self.q.put(f"✅ Java {need} 安装完成（{_t.time()-t0:.0f} 秒）")
                self.q.put("__JAVA_READY__")
            except Exception as e:
                self.q.put(f"❌ Java 下载失败：{e}")
                self.q.put("__JAVA_FAILED__")
        threading.Thread(target=work, daemon=True).start()

    def _finish(self, code):
        self._log(f"— 游戏退出，代码 {code} —")
        if self.log_fp:
            try:
                self.log_fp.close()
            except Exception:
                pass
            self.log_fp = None

        if code == 0:
            self.status.configure(text="✅ 正常退出 · 日志已保存", text_color=OK)
            return

        core.ensure_dirs()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        crash = core.CRASH_DIR / f"crash-{stamp}.log"
        try:
            if self.log_path and self.log_path.exists():
                shutil.copy2(self.log_path, crash)
                self.status.configure(text=f"💥 崩溃！已归档 crash-{stamp}.log", text_color=DANGER)
                self._log(f"!!! 崩溃归档: {crash}")
        except Exception as e:
            self._log(f"崩溃归档失败: {e}")

    def _open_logs(self):
        import os
        core.ensure_dirs()
        os.startfile(str(core.LOG_DIR))

    def _on_close(self):
        if self.log_fp:
            try:
                self.log_fp.close()
            except Exception:
                pass
        self.destroy()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--login":
        import login_window
        login_window.main() if hasattr(login_window, "main") else None
    elif len(sys.argv) > 1 and sys.argv[1] == "--browser":
        import browser_window
        browser_window.main() if hasattr(browser_window, "main") else None
    else:
        _install_error_hook()
        _app = App()
        _install_error_hook(_app)
        _app.mainloop()
