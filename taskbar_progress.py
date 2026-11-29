"""
Windows 任务栏进度（PCL 同款：应用图标下方的小横杠变成下载进度条）
ITaskbarList3 COM 接口，纯 ctypes 实现，无第三方依赖。
"""
import ctypes
from ctypes import wintypes

_CLSID = "{56FDF344-FD6D-11d0-958A-006097C9A090}"   # TaskbarList coclass
_IID3 = "{C43DC798-95D1-4BEA-9030-BB99E2983A1A}"    # ITaskbarList4（兼容 v3 的全部方法）

TBPF_NOPROGRESS = 0x0
TBPF_INDETERMINATE = 0x1
TBPF_NORMAL = 0x2
TBPF_ERROR = 0x4
TBPF_PAUSED = 0x8

ole32 = ctypes.oledll.ole32


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


def _guid(text):
    g = GUID()
    ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
    return g


def _com_init():
    try:
        hr = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        return True
    except OSError as e:
        # 0x80010106 = RPC_E_CHANGED_MODE（已经初始化过，可继续用）
        return getattr(e, "winerror", 0) in (-2147417850, 0x80010106 - 0x100000000)


def taskbar_hwnd(tk_widget):
    """从 Tk 窗口取顶层 HWND"""
    try:
        user32 = ctypes.windll.user32
        h = tk_widget.winfo_id()
        parent = user32.GetParent(h)
        return parent if parent else h
    except Exception:
        return 0


class TaskbarProgress:
    """任务栏进度条：tp.set(0.5) / tp.clear()"""

    def __init__(self, hwnd):
        self.hwnd = int(hwnd or 0)
        self._ptr = None
        self._ok = False
        self._ovl_hicon = None
        self.error_text = ""
        try:
            _com_init()
            ole32.CoCreateInstance.argtypes = [ctypes.POINTER(GUID), ctypes.c_void_p,
                                               wintypes.DWORD, ctypes.POINTER(GUID),
                                               ctypes.POINTER(ctypes.c_void_p)]
            ole32.CoCreateInstance.restype = ctypes.HRESULT
            p = ctypes.c_void_p()
            clsid = _guid(_CLSID)
            iid = _guid(_IID3)
            ole32.CoCreateInstance(ctypes.byref(clsid), None, 1,
                                   ctypes.byref(iid), ctypes.byref(p))
            self._ptr = p
            self._vt(3)        # HrInit
            self._ok = bool(self.hwnd)
        except Exception as e:
            self.error_text = str(e)
            self._ok = False

    # ---------- 底层 ----------
    def _vtbl(self):
        return ctypes.cast(self._ptr,
                           ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

    def _vt(self, index, *args):
        if not self._ptr:
            return -1
        proto = [ctypes.c_void_p, wintypes.HWND]
        if index == 9:      # SetProgressValue(hwnd, done, total)
            proto += [ctypes.c_ulonglong, ctypes.c_ulonglong]
        elif index == 10:   # SetProgressState(hwnd, state)
            proto += [ctypes.c_int]
        fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, *proto)(self._vtbl()[index])
        return fn(self._ptr, wintypes.HWND(self.hwnd), *args)

    # ---------- 对外 ----------
    def set(self, frac, total=1000):
        if not self._ok:
            return False
        frac = max(0.0, min(1.0, float(frac)))
        self._vt(10, TBPF_NORMAL)
        self._vt(9, int(frac * total), total)
        return True

    def indeterminate(self):
        if not self._ok:
            return False
        self._vt(10, TBPF_INDETERMINATE)
        return True

    def error(self):
        if not self._ok:
            return False
        self._vt(10, TBPF_ERROR)
        return True

    def paused(self):
        if not self._ok:
            return False
        self._vt(10, TBPF_PAUSED)
        return True

    def clear(self):
        if not self._ok:
            return False
        self._vt(10, TBPF_NOPROGRESS)
        return True

    @property
    def available(self):
        return self._ok

    # ---------------- 任务栏百分比徽标（比进度条更显眼） ----------------
    def set_overlay(self, pct):
        """在任务栏图标右下角显示百分比徽标"""
        if not self._ok:
            return False
        try:
            import os
            import tempfile
            from PIL import Image, ImageDraw, ImageFont

            pct = max(0, min(100, int(round(float(pct)))))
            cache = getattr(self, "_ovl_cache", None)
            if cache is None:
                cache = self._ovl_cache = {}
            path = cache.get(pct)
            if path is None or not os.path.exists(path):
                im = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
                d = ImageDraw.Draw(im)
                color = (46, 204, 113, 255) if pct < 100 else (52, 152, 219, 255)
                d.ellipse([1, 1, 31, 31], fill=color)
                try:
                    font = ImageFont.truetype("arialbd.ttf", 15 if pct >= 10 else 17)
                except Exception:
                    font = ImageFont.load_default()
                d.text((16, 16), str(pct), font=font, fill="white", anchor="mm")
                path = os.path.join(tempfile.gettempdir(), f"cl_tb_{pct}.ico")
                im.save(path, sizes=[(32, 32)])
                cache[pct] = path

            if self._ovl_hicon:
                try:
                    ctypes.windll.user32.DestroyIcon(self._ovl_hicon)
                except Exception:
                    pass
            hicon = ctypes.windll.user32.LoadImageW(None, path, 1, 0, 0, 0x10)
            self._ovl_hicon = hicon
            vtbl = ctypes.cast(self._ptr,
                               ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_void_p, ctypes.c_wchar_p)(vtbl[18])
            fn(self._ptr, ctypes.c_void_p(self.hwnd), ctypes.c_void_p(hicon), None)
            return True
        except Exception:
            return False

    def clear_overlay(self):
        if not self._ok:
            return False
        try:
            vtbl = ctypes.cast(self._ptr,
                               ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_void_p, ctypes.c_wchar_p)(vtbl[18])
            fn(self._ptr, ctypes.c_void_p(self.hwnd), None, None)
            if getattr(self, "_ovl_hicon", None):
                ctypes.windll.user32.DestroyIcon(self._ovl_hicon)
                self._ovl_hicon = None
            return True
        except Exception:
            return False
