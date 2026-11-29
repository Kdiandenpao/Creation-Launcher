"""
统一路径：打包后（frozen）用 exe 所在目录，未打包用脚本目录
资源文件（icon 等）打包后在 _MEIPASS 里
"""
import sys
from pathlib import Path


def app_dir() -> Path:
    """可写目录：配置、日志、导出、服务器都在这里"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def res_dir() -> Path:
    """只读资源目录：图标、内置 html"""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def res(name: str) -> Path:
    """取一个资源文件的完整路径（优先 exe 目录，其次打包内）"""
    p = app_dir() / name
    if p.exists():
        return p
    return res_dir() / name
