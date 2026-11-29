"""
一键开服：原版 / Paper / Fabric 服务端
自动下载服务端、写配置、生成启动脚本
"""
import json
import apppaths
import shutil
import subprocess
import urllib.request
from pathlib import Path

import threading
import time
import fastdl
import platform_paths as pp

UA = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
}

SERVER_TYPES = ["原版（Vanilla）", "Paper（插件服·推荐）", "Fabric（模组服）"]

SERVER_DIR = apppaths.app_dir() / "servers"


def _get(url, timeout=40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url, timeout=40):
    return json.loads(_get(url, timeout).decode())


def find_java():
    j = pp.find_java()
    if j:
        return j
    found = shutil.which("java")
    return Path(found) if found else None


# ---------------- 各服务端下载地址 ----------------
def vanilla_url(mc: str) -> str:
    mf = _get_json("https://piston-meta.mojang.com/mc/game/version_manifest_v2.json")
    ent = next((v for v in mf["versions"] if v["id"] == mc), None)
    if not ent:
        raise RuntimeError(f"版本清单里没有 {mc}")
    vj = _get_json(ent["url"])
    srv = vj.get("downloads", {}).get("server")
    if not srv:
        raise RuntimeError(f"{mc} 没有服务端（可能是快照版）")
    return srv["url"]


def paper_url(mc: str):
    builds = _get_json(f"https://fill.papermc.io/v3/projects/paper/versions/{mc}/builds")
    if not builds:
        raise RuntimeError(f"Paper 没有 {mc} 的构建")
    b = builds[0]
    d = b.get("downloads", {})
    item = d.get("server:default") or next(iter(d.values()), None)
    if not item:
        raise RuntimeError("Paper 返回里没有下载地址")
    return item["url"], item.get("name", f"paper-{mc}.jar")


def fabric_server(mc: str, log=print) -> Path:
    """用 fabric-installer 生成服务端（返回 installer jar 路径）"""
    insts = _get_json("https://meta.fabricmc.net/v2/versions/installer")
    iv = insts[0]["version"]
    log(f"Fabric 安装器 {iv}")
    url = (f"https://maven.fabricmc.net/net/fabricmc/fabric-installer/{iv}/"
           f"fabric-installer-{iv}.jar")
    dest = SERVER_DIR / "_cache" / f"fabric-installer-{iv}.jar"
    if not dest.exists():
        fastdl.download(url, dest)
    return dest


# ---------------- 配置文件 ----------------
def write_configs(sdir: Path, port: int, players: int, online: bool, motd: str,
                  view_distance: int = 8, sim_distance: int = 8):
    (sdir / "eula.txt").write_text(
        "# 同意 Minecraft EULA：https://aka.ms/MinecraftEULA\neula=true\n", encoding="utf-8")
    props = f"""#Minecraft server properties
motd={motd}
server-port={port}
max-players={players}
online-mode={'true' if online else 'false'}
gamemode=survival
difficulty=easy
pvp=true
spawn-protection=0
enable-command-block=true
view-distance={view_distance}
simulation-distance={sim_distance}
white-list=false
"""
    (sdir / "server.properties").write_text(props, encoding="utf-8")


def write_start_bat(sdir: Path, jar_name: str, memory_mb: int, java: Path):
    try:
        memory_mb = int(memory_mb)
    except Exception:
        memory_mb = 2048
    bat = f"""@echo off
chcp 65001 >nul
title CL 服务器
cd /d "{sdir}"
"{java}" -Xms{max(512, memory_mb // 2)}M -Xmx{memory_mb}M -jar "{jar_name}" nogui
echo.
echo 服务器已停止，按任意键关闭窗口。
pause >nul
"""
    (sdir / "启动服务器.bat").write_text(bat, encoding="utf-8")


# ---------------- 创建并开服 ----------------
def prepare(mc: str, kind: str, name: str, port: int, players: int,
            online: bool, memory_mb: int, motd: str,
            log=print, progress=None, low_spec: bool = False) -> Path:
    _p = progress or (lambda d, t, s: None)
    try:
        memory_mb = int(memory_mb)
    except Exception:
        memory_mb = 2048
    SERVER_DIR.mkdir(parents=True, exist_ok=True)
    sdir = SERVER_DIR / name
    sdir.mkdir(parents=True, exist_ok=True)

    java = find_java()
    if not java:
        raise RuntimeError("找不到 Java，请先在启动器里下载一个有 Java 的版本")

    jar_name = "server.jar"

    if kind.startswith("原版"):
        log("获取原版服务端地址…")
        url = vanilla_url(mc)
        log("下载服务端（约 50 MB）…")
        fastdl.download(url, sdir / jar_name,
                         progress=lambda d, total: _p(d, total, f"下载服务端 {d/1048576:.1f}/{total/1048576:.1f} MB"))

    elif kind.startswith("Paper"):
        log("获取 Paper 构建…")
        url, fname = paper_url(mc)
        log(f"下载 {fname}…")
        fastdl.download(url, sdir / jar_name,
                         progress=lambda d, total: _p(d, total, f"下载服务端 {d/1048576:.1f}/{total/1048576:.1f} MB"))

    elif kind.startswith("Fabric"):
        log("准备 Fabric 安装器…")
        inst = fabric_server(mc, log)
        log("运行 Fabric 安装器生成服务端（约 1-2 分钟）…")
        proc = subprocess.run(
            [str(java), "-jar", str(inst), "server", "-mcversion", mc,
             "-downloadMinecraft", "-dir", str(sdir)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            creationflags=(0x08000000 if __import__("os").name == "nt" else 0))
        if proc.returncode != 0:
            raise RuntimeError("Fabric 安装失败：" + (proc.stdout or "")[-300:] + (proc.stderr or "")[-300:])
        jar_name = "fabric-server-launch.jar"
        if not (sdir / jar_name).exists():
            cand = list(sdir.glob("fabric-server*.jar"))
            jar_name = cand[0].name if cand else jar_name
    else:
        raise RuntimeError(f"不支持的服务端类型：{kind}")

    log("写入配置…")
    vd = 4 if low_spec else 8
    write_configs(sdir, port, players, online, motd, vd, vd)
    write_start_bat(sdir, jar_name, memory_mb, java)
    log(f"✅ 服务端已就绪：{sdir}")
    return sdir


# ---------------- 服务器图标 ----------------
def set_icon(sdir: Path, image_path: Path) -> bool:
    """把图片裁成 64x64 存为 server-icon.png（游戏里多人列表显示）"""
    try:
        from PIL import Image
        img = Image.open(image_path).convert("RGBA")
        w, h = img.size
        side = min(w, h)
        img = img.crop(((w - side) // 2, (h - side) // 2,
                        (w - side) // 2 + side, (h - side) // 2 + side))
        img = img.resize((64, 64), Image.LANCZOS)
        img.save(Path(sdir) / "server-icon.png", "PNG")
        return True
    except Exception as e:
        print(f"图标设置失败: {e}")
        return False


def launch(sdir: Path, memory_mb: int, java: Path = None):
    """用独立控制台窗口启动服务器"""
    java = java or find_java()
    bat = Path(sdir) / "启动服务器.bat"
    if not bat.exists():
        raise FileNotFoundError("找不到启动脚本")
    flags = 0x00000010  # CREATE_NEW_CONSOLE
    return subprocess.Popen(["cmd", "/c", str(bat)], cwd=str(sdir),
                            creationflags=flags)

# ---------------- 网络地址检测 ----------------
def lan_ip() -> str:
    """本机局域网 IP（不会真的发包）"""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def public_ipv4(timeout=6) -> str:
    for url in ("https://ipv4.icanhazip.com", "https://api.ipify.org"):
        try:
            s = _get(url, timeout=timeout).decode().strip()
            if ":" not in s and s.count(".") == 3:
                return s
        except Exception:
            continue
    return ""


def public_ipv6(timeout=6) -> str:
    for url in ("https://ipv6.icanhazip.com", "https://api64.ipify.org"):
        try:
            s = _get(url, timeout=timeout).decode().strip()
            if ":" in s:
                return s
        except Exception:
            continue
    return ""


def join_addresses(port: int) -> dict:
    """返回各种加入地址"""
    ip = lan_ip()
    v6 = public_ipv6()
    v4 = public_ipv4()
    return {
        "lan": f"{ip}:{port}",
        "v6": f"[{v6}]:{port}" if v6 else "",
        "v4": f"{v4}:{port}" if v4 else "",
    }

# ---------------- 连通性诊断 ----------------
def check_lan_port(port=25565):
    """局域网：只要有非环回 IP 就算可用"""
    ip = lan_ip()
    if ip.startswith("127."):
        return False, "没有局域网地址"
    return True, f"同一 WiFi 的朋友可直连"


def check_ipv6():
    """检测本机有没有可用的公网 IPv6"""
    import socket
    try:
        s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        s.settimeout(2)
        s.connect(("2400:3200::1", 80))   # 阿里 DNS IPv6
        addr = s.getsockname()[0]
        s.close()
        if addr.startswith("fe80") or addr.startswith("::"):
            return False, "只有链路本地地址"
        return True, "有公网 IPv6，可直连"
    except Exception:
        return False, "没有公网 IPv6"


def check_ipv4_public():
    """检测 IPv4 能否被外网连接（主要看有没有 CGNAT）"""
    import subprocess
    try:
        out = subprocess.run(["tracert", "-d", "-h", "4", "-w", "800", "8.8.8.8"],
                             capture_output=True, text=True, timeout=25,
                             creationflags=(0x08000000 if __import__("os").name == "nt" else 0),
                             encoding="utf-8", errors="replace").stdout
    except Exception:
        return False, "检测失败"
    import re
    for m in re.finditer(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b", out):
        ip = m.group(1)
        parts = ip.split(".")
        if parts[0] == "100" and 64 <= int(parts[1]) <= 127:
            return False, "运营商级 NAT（CGNAT），无法端口映射"
    # 没有 CGNAT 也不代表有公网（可能还有多层）
    return True, "没发现 CGNAT（可能仍需路由器端口映射）"


def diagnose():
    """返回三个地址的可用性"""
    lan_ok, lan_msg = check_lan_port()
    v6_ok, v6_msg = check_ipv6()
    v4_ok, v4_msg = check_ipv4_public()
    return {
        "lan": {"ok": lan_ok, "msg": lan_msg},
        "v6": {"ok": v6_ok, "msg": v6_msg},
        "v4": {"ok": v4_ok, "msg": v4_msg},
    }

# ---------------- 内置控制台（面板服） ----------------
class ServerProc:
    """把服务器跑在管道里，能读输出、发命令"""

    def __init__(self, sdir: Path, memory_mb: int = 2048):
        self.sdir = Path(sdir)
        try:
            self.memory = int(memory_mb)
        except Exception:
            self.memory = 2048
        self.proc = None
        self.reader = None
        self.on_line = None

    def find_jar(self):
        cands = ["server.jar", "fabric-server-launch.jar"]
        for c in cands:
            if (self.sdir / c).exists():
                return c
        jars = list(self.sdir.glob("*server*.jar")) + list(self.sdir.glob("*.jar"))
        return jars[0].name if jars else "server.jar"

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, on_line=None):
        if self.running():
            return False
        java = find_java()
        if not java:
            raise RuntimeError("找不到 Java")
        jar = self.find_jar()
        cmd = [str(java), f"-Xms{max(512, self.memory // 2)}M",
               f"-Xmx{self.memory}M", "-jar", jar, "nogui"]
        flags = 0x08000000 if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        self.proc = subprocess.Popen(
            cmd, cwd=str(self.sdir), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace",
            bufsize=1, creationflags=flags)
        self.on_line = on_line
        self.reader = threading.Thread(target=self._read_loop, daemon=True)
        self.reader.start()
        return True

    def _read_loop(self):
        try:
            for line in self.proc.stdout:
                if self.on_line:
                    self.on_line(line.rstrip())
        except Exception:
            pass
        if self.on_line:
            self.on_line("—— 服务器进程已退出 ——")

    def send(self, cmd: str) -> bool:
        if not self.running():
            return False
        try:
            self.proc.stdin.write(cmd + "\n")
            self.proc.stdin.flush()
            return True
        except Exception:
            return False

    def stop(self, timeout=25) -> bool:
        """正常关服：发 stop 等它保存"""
        if not self.running():
            return False
        self.send("stop")
        try:
            self.proc.wait(timeout=timeout)
            return True
        except Exception:
            return self.kill()

    def kill(self) -> bool:
        if not self.running():
            return False
        try:
            self.proc.kill()
            return True
        except Exception:
            return False

# ---------------- 服务器监控 ----------------
def proc_stats(pid: int, sdir: Path = None) -> dict:
    """返回 CPU/内存/线程/运行时长 等"""
    try:
        import psutil
    except Exception:
        return {}
    out = {}
    try:
        p = psutil.Process(pid)
        with p.oneshot():
            out["cpu"] = p.cpu_percent(interval=None)
            mem = p.memory_info()
            out["mem_mb"] = round(mem.rss / 1048576, 1)
            out["threads"] = p.num_threads()
            out["uptime"] = int(time.time() - p.create_time())
            try:
                out["io_read"] = p.io_counters().read_bytes
                out["io_write"] = p.io_counters().write_bytes
            except Exception:
                pass
    except Exception:
        return {}
    try:
        import psutil as _ps
        net = _ps.net_io_counters()
        out["net_in"] = net.bytes_recv
        out["net_out"] = net.bytes_sent
        vm = _ps.virtual_memory()
        out["sys_total_mb"] = round(vm.total / 1048576, 1)
    except Exception:
        pass
    return out


def dir_size_mb(path: Path) -> float:
    """目录大小（MB）"""
    total = 0
    try:
        for p in Path(path).rglob("*"):
            if p.is_file():
                total += p.stat().st_size
    except Exception:
        pass
    return round(total / 1048576, 1)


def fmt_uptime(sec: int) -> str:
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}h {m:02d}m {s:02d}s" if h else f"{m}m {s:02d}s"

# ---------------- 读写 server.properties ----------------
def read_properties(sdir: Path) -> dict:
    p = Path(sdir) / "server.properties"
    out = {}
    if not p.exists():
        return out
    try:
        for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    except Exception:
        pass
    return out


def save_properties(sdir: Path, updates: dict) -> bool:
    """更新 server.properties 里的键，保留其它内容"""
    p = Path(sdir) / "server.properties"
    try:
        lines = []
        if p.exists():
            lines = p.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        done = set()
        for i, line in enumerate(lines):
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k = s.split("=", 1)[0].strip()
                if k in updates:
                    lines[i] = f"{k}={updates[k]}"
                    done.add(k)
        for k, v in updates.items():
            if k not in done:
                lines.append(f"{k}={v}")
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    except Exception:
        return False


def server_memory_hint(sdir: Path) -> int:
    """从启动脚本里读内存（-Xmx 值）"""
    bat = Path(sdir) / "启动服务器.bat"
    if not bat.exists():
        return 2048
    try:
        import re
        txt = bat.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"-Xmx(\d+)M", txt)
        return int(m.group(1)) if m else 2048
    except Exception:
        return 2048

# ---------------- 识别已有服务器 ----------------
def detect_server_info(sdir: Path) -> dict:
    """从目录里推断服务端类型和 MC 版本"""
    sdir = Path(sdir)
    info = {"kind": "原版（Vanilla）", "version": ""}

    # ---- 版本：优先从日志里读 ----
    log = sdir / "logs" / "latest.log"
    if log.exists():
        try:
            txt = log.read_text(encoding="utf-8", errors="replace")[:4000]
            import re
            m = re.search(r"Starting minecraft server version\s+([0-9][\w.\-]*)", txt, re.I)
            if m:
                info["version"] = m.group(1)
        except Exception:
            pass

    # ---- 版本：version.json（Paper/Paper 系会生成）----
    if not info["version"]:
        vj = sdir / "version.json"
        if vj.exists():
            try:
                import json as _j
                d = _j.loads(vj.read_text(encoding="utf-8", errors="replace"))
                for k in ("id", "name", "minecraftVersion"):
                    if d.get(k):
                        info["version"] = str(d[k])
                        break
            except Exception:
                pass

    # ---- 类型 + jar 名兜底 ----
    jars = [p.name.lower() for p in sdir.glob("*.jar")]
    joined = " ".join(jars)
    if any("fabric-server" in j for j in jars):
        info["kind"] = "Fabric（模组服）"
    elif any("paper" in j for j in jars) or (sdir / "version.json").exists() or (sdir / "bukkit.yml").exists():
        info["kind"] = "Paper（插件服·推荐）"
    elif any("forge" in j for j in jars):
        info["kind"] = "原版（Vanilla）"

    # ---- 版本：从 paper-1.20.1-196.jar 这种文件名里抠 ----
    if not info["version"]:
        import re
        for j in jars:
            m = re.search(r"(1\.\d+(?:\.\d+)?)", j)
            if m:
                info["version"] = m.group(1)
                break

    # ---- 版本：从启动脚本里的 jar 参数 ----
    if not info["version"]:
        bat = sdir / "启动服务器.bat"
        if bat.exists():
            try:
                import re
                m = re.search(r"(?:-jar\s+\"?)([^\s\"]+)", bat.read_text(encoding="utf-8", errors="replace"))
                if m:
                    m2 = re.search(r"(1\.\d+(?:\.\d+)?)", m.group(1))
                    if m2:
                        info["version"] = m2.group(1)
            except Exception:
                pass

    return info
