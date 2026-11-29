"""
平台差异集中处理（为 Android 移植预留）
桌面版先用它；Android 版只需改这一个文件。
"""
import os
import sys
from pathlib import Path


def is_windows() -> bool:
    return os.name == "nt"


def is_android() -> bool:
    """Android 上 sys.platform 通常是 'linux'，但环境变量会带 ANDROID_*"""
    return "ANDROID_STORAGE" in os.environ or "ANDROID_ROOT" in os.environ


def home() -> Path:
    return Path.home()


def app_dir() -> Path:
    """启动器自己的目录（配置、日志、图标）"""
    if is_android():
        return Path(os.environ.get("EXTERNAL_STORAGE", "/sdcard")) / "CLLauncher"
    return Path(__file__).parent


def default_mc_dir() -> Path:
    """默认 .minecraft 位置"""
    if is_android():
        return app_dir() / ".minecraft"
    return Path.home() / "AppData" / "Roaming" / ".minecraft"


def find_java(mc_dir: Path = None) -> Path | None:
    """找 Java：桌面版找 PCL/官方 runtime；Android 版返回 None（交给 PojavLauncher）"""
    if is_android():
        return None

    cands = []
    runtimes = ("java-runtime-delta", "java-runtime-gamma",
                "java-runtime-beta", "jre-legacy")
    for rt in runtimes:
        for base in (home() / "AppData" / "Roaming" / ".minecraft" / "runtime",
                     Path(mc_dir) / "runtime" if mc_dir else None):
            if not base:
                continue
            p = Path(base) / rt / "bin" / ("java.exe" if is_windows() else "java")
            if p.exists():
                cands.append(p)
    if cands:
        return cands[0]

    # 系统 PATH
    import shutil
    exe = shutil.which("java")
    return Path(exe) if exe else None


def open_path(path: Path):
    """用系统方式打开文件夹"""
    p = str(path)
    if is_windows():
        os.startfile(p)
    elif is_android():
        import subprocess
        subprocess.Popen(["am", "start", "-a", "android.intent.action.VIEW",
                          "-d", f"file://{p}"])
    else:
        import subprocess
        subprocess.Popen(["xdg-open", p])


def reveal_in_explorer(path: Path):
    open_path(path)
