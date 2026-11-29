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
