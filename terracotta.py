"""
陶瓦联机（Terracotta）集成
- 自动从 Gitee 下载发行包（国内可达）
- 用 `--hmcl <文件>` 启动，读端口文件拿到 HTTP API 端口
- 通过 HTTP API 创建/加入房间、读状态
文档：https://burningtnt.github.io/Terracotta/http-api/
"""
import json
import os
import re
import subprocess
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

import apppaths

UA = {"User-Agent": "CL-Launcher/1.0"}
GITEE_API = "https://gitee.com/api/v5/repos/burningtnt/Terracotta/releases/latest"
DIR = apppaths.app_dir() / "terracotta"
EXE = DIR / "terracotta.exe"


# ---------------- 安装 / 查找 ----------------
def find_exe() -> Path | None:
    for p in (EXE, DIR / "terracotta-windows-x86_64.exe"):
        if p.exists():
            return p
    # 任意 terracotta*.exe
    if DIR.exists():
        for p in DIR.glob("terracotta*.exe"):
            return p
    return None


def _http_get_json(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def ensure_bin(log=print, progress=None) -> Path:
    """确保 terracotta.exe 存在，没有就下载（Gitee）"""
    exe = find_exe()
    if exe:
        return exe

    DIR.mkdir(parents=True, exist_ok=True)
    log("正在获取陶瓦联机最新版本信息…")
    rel = _http_get_json(GITEE_API)
    assets = rel.get("assets") or []
    target = None
    for a in assets:
        if "windows-x86_64" in (a.get("name") or ""):
            target = a
            break
    if not target:
        raise RuntimeError("没找到 Windows 版陶瓦联机安装包")

    url = target["browser_download_url"]
    log(f"下载中：{target['name']}（约 {round(int(target.get('size', 0)) / 1048576, 1)} MB）")
    tmp = DIR / target["name"]
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            chunk = r.read(262144)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done, total)
    log("下载完成，正在解压…")

    # 解压 tar.gz
    with tarfile.open(tmp, "r:gz") as tf:
        tf.extractall(DIR)
    tmp.unlink(missing_ok=True)

    exe = find_exe()
    if not exe:
        raise RuntimeError("解压后没找到 terracotta.exe")
    log(f"陶瓦联机已就绪：{exe.name}")
    return exe


# ---------------- 进程管理 ----------------
class Terracotta:
    def __init__(self, log=print):
        self.log = log
        self.proc = None
        self.port = None
        self.port_file = None

    def start(self, wait=20):
        """启动并拿到端口"""
        exe = ensure_bin(log=self.log)
        if self._alive():
            return self.port

        fd, pf = tempfile.mkstemp(suffix=".json", prefix="terracotta_port_")
        os.close(fd)
        self.port_file = Path(pf)
        try:
            self.port_file.unlink()
        except Exception:
            pass

        self.log("启动陶瓦联机…")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.proc = subprocess.Popen(
            [str(exe), "--hmcl", str(self.port_file)],
            cwd=str(DIR), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=flags)

        t0 = time.time()
        while time.time() - t0 < wait:
            if self.port_file.exists():
                try:
                    data = json.loads(self.port_file.read_text(encoding="utf-8"))
                    self.port = int(data["port"])
                    self.log(f"陶瓦联机已就绪（端口 {self.port}）")
                    return self.port
                except Exception:
                    pass
            if self.proc.poll() is not None:
                raise RuntimeError(f"陶瓦联机启动失败（退出码 {self.proc.returncode}）")
            time.sleep(0.2)
        raise RuntimeError("陶瓦联机启动超时（没拿到端口）")

    def _alive(self):
        return self.proc is not None and self.proc.poll() is None and self.port

    def stop(self):
        try:
            if self._alive():
                self.api("/panic", {"peaceful": "true"}, timeout=5)
        except Exception:
            pass
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
        except Exception:
            pass
        finally:
            self.proc = None
            self.port = None
            try:
                if self.port_file:
                    self.port_file.unlink(missing_ok=True)
            except Exception:
                pass

    # ---------------- API ----------------
    def api(self, path, params=None, timeout=8):
        if not self.port:
            raise RuntimeError("陶瓦联机还没启动")
        url = f"http://127.0.0.1:{self.port}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace").strip()
            return json.loads(raw) if raw.startswith("{") or raw.startswith("[") else raw

    def meta(self):
        return self.api("/meta")

    def state(self):
        return self.api("/state")

    def create_room(self, player=""):
        params = {}
        if player:
            params["player"] = player
        return self.api("/state/scanning", params)

    def join_room(self, room, player=""):
        params = {"room": room}
        if player:
            params["player"] = player
        return self.api("/state/guesting", params)

    def reset(self):
        return self.api("/state/ide")


STATE_TEXT = {
    "waiting": "待机中",
    "host-scanning": "正在扫描本机 Minecraft 端口…（请先在游戏里「对局域网开放」）",
    "host-starting": "正在创建房间…",
    "host-ok": "房间已就绪",
    "guest-connecting": "正在连接房主…",
    "guest-starting": "正在建立隧道…",
    "guest-ok": "已加入房间",
    "exception": "出错了",
}

ERROR_TEXT = {
    0: "无法连接房主（房间已关闭或网络不稳定）",
    1: "与房主的连接中断",
    2: "加入方 EasyTier 崩溃",
    3: "房主 EasyTier 崩溃",
    4: "房主退出了存档，房间已关闭",
    5: "脚手架协议错误（请反馈给开发者）",
}


def describe(st: dict) -> str:
    """把状态 JSON 变成人话"""
    s = st.get("state", "")
    txt = STATE_TEXT.get(s, s)
    if s == "exception":
        txt += "：" + ERROR_TEXT.get(st.get("type"), f"未知错误 {st.get('type')}")
    return txt
