"""
简要电脑配置（只取排查问题需要的：系统位数 / CPU / 内存 / 显卡 / 硬盘）
不含序列号、用户名、IP 等隐私信息
"""
import platform
import subprocess
import sys

_CACHE = {}


def _run(cmd, timeout=8):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = (p.stdout or b"").decode("gbk", "replace").strip()
        return out
    except Exception:
        return ""


def os_line() -> str:
    """例如 Windows 11 x64"""
    try:
        name = "Windows"
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as k:
                product = winreg.QueryValueEx(k, "ProductName")[0]
                build = winreg.QueryValueEx(k, "CurrentBuildNumber")[0]
                name = product.replace("Windows 10", "Windows 10")
                # Win11 的 ProductName 仍显示 Windows 10，用 build 判断
                try:
                    if int(build) >= 22000:
                        name = "Windows 11"
                except Exception:
                    pass
        except Exception:
            name = platform.system() + " " + platform.release()
        bits = "x64" if sys.maxsize > 2 ** 32 else "x86"
        return f"{name} {bits}"
    except Exception:
        return "Windows"


def cpu_line() -> str:
    if "cpu" in _CACHE:
        return _CACHE["cpu"]
    out = ""
    txt = _run(["wmic", "cpu", "get", "name"])
    for line in txt.splitlines():
        line = line.strip()
        if line and line.lower() != "name":
            out = line
            break
    if not out:
        out = platform.processor() or "未知 CPU"
    out = out.replace("(R)", "").replace("(TM)", "").replace("CPU", "").strip()
    out = " ".join(out.split())[:40]
    _CACHE["cpu"] = out
    return out


def ram_line() -> str:
    try:
        import psutil
        total = psutil.virtual_memory().total / (1024 ** 3)
        return f"{total:.0f}GB"
    except Exception:
        return "?GB"


def gpu_line() -> str:
    if "gpu" in _CACHE:
        return _CACHE["gpu"]
    out = ""
    txt = _run(["wmic", "path", "win32_VideoController", "get", "name"])
    names = [l.strip() for l in txt.splitlines() if l.strip() and l.strip().lower() != "name"]
    # 优先独显（名字里不含 Intel/AMD 集显关键字时优先）
    if names:
        out = names[0]
    out = out.replace("Intel(R)", "Intel").replace("Radeon", "Radeon").strip()
    out = " ".join(out.split())[:32]
    _CACHE["gpu"] = out or "未知显卡"
    return _CACHE["gpu"]


def disk_line() -> str:
    try:
        import psutil
        total = 0
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or not part.fstype:
                continue
            try:
                total += psutil.disk_usage(part.mountpoint).total
            except Exception:
                continue
        if total:
            return f"{total / (1024 ** 3):.0f}GB"
    except Exception:
        pass
    return "?GB"


def summary() -> str:
    """两行短文本，存到帖子字段 pc"""
    try:
        return (f"{os_line()} | {cpu_line()} | {ram_line()} 内存 | "
                f"{gpu_line()} | {disk_line()} 硬盘")
    except Exception:
        return ""


def short() -> str:
    """超短版本（列表里显示）"""
    try:
        return f"{os_line()} · {cpu_line()} · {ram_line()} · {gpu_line()}"
    except Exception:
        return ""
