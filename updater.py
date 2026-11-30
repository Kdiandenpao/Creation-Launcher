"""自更新：下载新包 → 解压 → 退出 → 替换文件 → 重启"""
import os
import shutil
import subprocess
import tempfile
import time
import sys
import zipfile
from pathlib import Path

import apppaths
import fastdl


def is_zip(url: str) -> bool:
    u = (url or "").lower().split("?")[0]
    return u.endswith((".zip", ".7z"))


def apply_update(zip_path: Path, log=print, progress=None) -> Path:
    """
    解压新包到临时目录，写一个替换脚本并返回其路径。
    注意：调用方需要先退出启动器，脚本会等 1.5 秒后替换并重启。
    """
    tmp = Path(tempfile.mkdtemp(prefix="cl_update_"))
    out = tmp / "new"
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(out)
    # 如果压缩包里套了一层文件夹，往下找含 exe 的那层
    base = out
    for _ in range(3):
        subs = [p for p in base.iterdir() if p.is_dir()]
        exes = list(base.glob("*.exe"))
        if exes or not subs:
            break
        base = subs[0]
    app_dir = Path(apppaths.app_dir())
    bat = tmp / "do_update.bat"
    exe_name = "CL-创造启动器.exe"
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "timeout /t 2 /nobreak >nul",
        f'robocopy "{base}" "{app_dir}" /E /MOVE /NFL /NDL /NJH /NJS >nul',
        f'start "" "{app_dir / exe_name}"',
        "timeout /t 2 /nobreak >nul",
        f'rmdir /s /q "{tmp}"',
    ]
    bat.write_text("\r\n".join(lines), encoding="utf-8")
    log(f"更新脚本已生成：{bat}")
    return bat


def launch_updater(bat: Path):
    """启动替换脚本（调用后应立刻退出启动器）"""
    subprocess.Popen(["cmd", "/c", str(bat)], close_fds=True,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def download_update(url: str, log=print, progress=None) -> Path:
    """下载更新包（32 线程）"""
    tmp = Path(tempfile.mkdtemp(prefix="cl_dl_")) / "update.zip"
    log(f"开始下载更新包：{url}")
    ok = fastdl.download(url, tmp, connections=32, progress=progress)
    if not ok or not tmp.exists():
        raise RuntimeError("下载失败")
    return tmp


def backup_current(log=print):
    """更新前备份当前 exe，供回滚使用"""
    try:
        app_dir = Path(apppaths.app_dir())
        exe = app_dir / "CL-创造启动器.exe"
        if getattr(sys, "frozen", False):
            src = Path(sys.executable)
        else:
            src = exe if exe.exists() else None
        if src and src.exists():
            bak = app_dir / "CL-创造启动器.prev.exe"
            shutil.copy2(src, bak)
            log(f"已备份当前版本：{bak.name}")
            return bak
    except Exception as e:
        log(f"备份失败：{e}")
    return None


def rollback(log=print) -> bool:
    """回滚到上一个版本并重启"""
    app_dir = Path(apppaths.app_dir())
    bak = app_dir / "CL-创造启动器.prev.exe"
    if not bak.exists():
        log("没有可回滚的备份")
        return False
    exe = app_dir / "CL-创造启动器.exe"
    # 用批处理：等当前进程退出 → 覆盖 → 启动
    bat = Path(tempfile.mkdtemp(prefix="cl_rb_")) / "rollback.bat"
    bat.write_text("\r\n".join([
        "@echo off", "chcp 65001 >nul", "timeout /t 2 /nobreak >nul",
        f'copy /y "{bak}" "{exe}" >nul',
        f'start "" "{exe}"',
    ]), encoding="utf-8")
    subprocess.Popen(["cmd", "/c", str(bat)], close_fds=True,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    log("正在回滚…")
    return True
