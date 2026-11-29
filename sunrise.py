"""
Rust 版（Sunrise）启动支持
依据官方 Launch API 0.1.1：
  准备：sunrise-prepare --complete --minecraft-dir <MC目录> --output <资源目录>
  启动：sunrise-client --resources <资源> --game-dir <实例> --home <实例> --session-stdin
        账号 JSON 从 stdin 传入：{"name","uuid","access_token","user_type":"msa","xuid"}
要求：微软账号且拥有 Java 版
"""
import json
import subprocess
from pathlib import Path

import apppaths


def find_install() -> dict:
    """在常见位置找 Sunrise 安装目录"""
    cands = [
        Path.home() / "AppData" / "Local" / "Programs" / "Sunrise",
        Path.home() / "AppData" / "Local" / "Sunrise",
        Path(r"C:\Program Files\Sunrise"),
        apppaths.app_dir() / "Sunrise",
    ]
    for d in cands:
        for name in ("sunrise-client.exe", "sunrise-client"):
            f = d / name
            if f.exists():
                return {"dir": d, "client": f,
                        "prepare": d / "sunrise-prepare.exe"}
    return {}


def build_session(acc: dict) -> dict:
    """把本启动器保存的微软账号转成 Sunrise 的 session JSON"""
    return {
        "name": acc.get("name", ""),
        "uuid": (acc.get("uuid") or "").replace("-", ""),
        "access_token": acc.get("access_token", ""),
        "user_type": "msa",
    }


def prepare(client_dir: Path, mc_dir: Path, out_dir: Path, log=print, timeout=1800):
    """把玩家自己的 MC 文件转换成本体能读的资源"""
    prep = Path(client_dir) / "sunrise-prepare.exe"
    if not prep.exists():
        raise RuntimeError("找不到 sunrise-prepare.exe（安装目录选对了吗）")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(prep), "--complete",
           "--minecraft-dir", str(mc_dir),
           "--output", str(out_dir),
           "--progress", "json"]
    log("开始准备 Rust 版资源（第一次较慢，要读你的 MC 文件）…")
    p = subprocess.run(cmd, capture_output=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (p.stdout or b"").decode("utf-8", "replace")
    err = (p.stderr or b"").decode("utf-8", "replace")
    for line in out.splitlines()[-10:]:
        if line.strip():
            log("  " + line.strip()[:160])
    if p.returncode != 0:
        raise RuntimeError(f"准备失败（退出码 {p.returncode}）：{err.strip()[:200]}")
    log("资源准备完成")
    return out_dir


def launch(client_dir: Path, resources: Path, instance: Path, session: dict, log=print):
    """启动 Sunrise，账号通过 stdin 传入（不出现在命令行）"""
    client = Path(client_dir) / "sunrise-client.exe"
    if not client.exists():
        raise RuntimeError("找不到 sunrise-client.exe")
    Path(instance).mkdir(parents=True, exist_ok=True)
    cmd = [str(client),
           "--resources", str(resources),
           "--game-dir", str(instance),
           "--home", str(instance),
           "--session-stdin"]
    log("正在启动 Rust 版（Sunrise）…")
    p = subprocess.Popen(cmd,
                         stdin=subprocess.PIPE,
                         stdout=subprocess.DEVNULL,
                         stderr=subprocess.PIPE,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    payload = json.dumps(session, ensure_ascii=False).encode("utf-8")
    try:
        p.stdin.write(payload)
        p.stdin.close()
    except Exception:
        pass
    return p

# ---------------- 下载 & 安装 Sunrise 启动器 ----------------
API = "https://api.github.com/repos/sunrise-org/sunrise-launcher/releases/latest"
PROXY = "https://gh-proxy.com/"


def _get(url, timeout=30):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "CL-Launcher"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def find_setup_url() -> str:
    """取最新安装包地址（失败则用固定版本）"""
    try:
        rel = json.loads(_get(API).decode("utf-8", "replace"))
        for a in rel.get("assets", []):
            if a.get("name") == "sunrise-launcher-setup.exe":
                return a["browser_download_url"]
    except Exception:
        pass
    return ("https://github.com/sunrise-org/sunrise-launcher/releases/"
            "download/v1.3.11/sunrise-launcher-setup.exe")


def download_setup(dest_dir: Path, log=print, progress=None) -> Path:
    """通过国内加速下载安装包"""
    import urllib.request
    url = find_setup_url()
    proxies = [PROXY + url, url]
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "sunrise-launcher-setup.exe"

    for u in proxies:
        try:
            log(f"下载中: {u[:90]}…")
            req = urllib.request.Request(u, headers={"User-Agent": "CL-Launcher"})
            with urllib.request.urlopen(req, timeout=60) as r:
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                with open(dest, "wb") as f:
                    while True:
                        chunk = r.read(262144)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if progress:
                            progress(done, total)
            if dest.exists() and dest.stat().st_size > 10 * 1024 * 1024:
                log(f"下载完成：{dest.name}（{dest.stat().st_size//1024//1024} MB）")
                return dest
        except Exception as e:
            log(f"这个源失败：{str(e)[:80]}")
    raise RuntimeError("所有下载源都失败了（检查网络）")


def run_installer(setup: Path, log=print, silent=True):
    """运行安装包（Tauri/NSIS 支持 /S 静默安装）"""
    import subprocess
    setup = Path(setup)
    args = [str(setup)]
    if silent:
        args.append("/S")
    log("开始安装（静默模式，约 10~30 秒）…" if silent else "开始安装…")
    p = subprocess.run(args, timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    log(f"安装程序退出码: {p.returncode}")
    return p.returncode
