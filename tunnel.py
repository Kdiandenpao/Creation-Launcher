"""
内网穿透：用 bore.pub 免费中继（零注册）
启动：bore local <本地端口> --to bore.pub
输出：listening at bore.pub:18227
"""
import re
import subprocess
import threading
import time
import urllib.request
import zipfile
import io
from pathlib import Path

import apppaths

BORE_URL = ("https://github.com/ekzhang/bore/releases/download/"
            "v0.5.3/bore-v0.5.3-x86_64-pc-windows-msvc.zip")
UA = {"User-Agent": "CL-Launcher/1.0"}


def bore_path() -> Path:
    d = apppaths.app_dir() / "tools"
    d.mkdir(parents=True, exist_ok=True)
    return d / "bore.exe"


def ensure_bore(log=print) -> Path:
    """确保 bore.exe 存在，没有就下载"""
    exe = bore_path()
    if exe.exists():
        return exe
    log("正在下载穿透组件（约 660KB）…")
    req = urllib.request.Request(BORE_URL, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(exe.parent)
    if not exe.exists():
        # 有些包名不同
        cands = list(exe.parent.glob("*.exe"))
        if cands:
            cands[0].rename(exe)
    log(f"穿透组件已就绪：{exe.name}")
    return exe


class Tunnel:
    """bore 隧道进程封装"""

    def __init__(self, local_port: int, on_addr=None, on_log=None):
        self.local_port = local_port
        self.on_addr = on_addr
        self.on_log = on_log or (lambda s: None)
        self.proc = None
        self.public_addr = ""
        self._stop = False

    def start(self):
        exe = ensure_bore(self.on_log)
        self.proc = subprocess.Popen(
            [str(exe), "local", str(self.local_port), "--to", "bore.pub"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            encoding="utf-8", errors="replace", bufsize=1,
            creationflags=0x08000000)
        threading.Thread(target=self._read, daemon=True).start()
        # 等地址（最多 15 秒）
        for _ in range(60):
            if self.public_addr:
                return self.public_addr
            time.sleep(0.25)
        return ""

    def _read(self):
        try:
            for line in self.proc.stdout:
                line = line.strip()
                if not line:
                    continue
                self.on_log(line)
                m = re.search(r"listening at (\S+):(\d+)", line)
                if m:
                    self.public_addr = f"{m.group(1)}:{m.group(2)}"
                    if self.on_addr:
                        self.on_addr(self.public_addr)
        except Exception:
            pass

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        self._stop = True
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except Exception:
                    self.proc.kill()
        except Exception:
            pass
        self.public_addr = ""
