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
    """在常见位置 + 注册表里找 Sunrise（返回含 client 的目录）"""
    import os
    cands = [
        Path.home() / "AppData" / "Local" / "Programs" / "Sunrise",
        Path.home() / "AppData" / "Local" / "Sunrise",
        Path.home() / "AppData" / "Local" / "Sunrise Launcher",
        Path.home() / "AppData" / "Local" / "Programs" / "sunrise-launcher",
        Path(os.environ.get("LOCALAPPDATA", "")) / "sunrise-launcher",
        Path(r"C:\Program Files\Sunrise"),
        Path(r"C:\Program Files (x86)\Sunrise"),
        apppaths.app_dir() / "Sunrise",
    ]
    # 用户在设置里指定过的
    try:
        import json as _j
        cfgp = apppaths.app_dir() / "config.json"
        if cfgp.exists():
            d = _j.loads(cfgp.read_text(encoding="utf-8"))
            if d.get("sunrise_dir"):
                cands.insert(0, Path(d["sunrise_dir"]))
    except Exception:
        pass

    # 注册表卸载项
    try:
        import winreg
        for root, sub in ((winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
                          (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall")):
            try:
                k = winreg.OpenKey(root, sub)
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        name = winreg.EnumKey(k, i)
                        with winreg.OpenKey(k, name) as sk:
                            dn = winreg.QueryValueEx(sk, "DisplayName")[0]
                            if "sunrise" in str(dn).lower():
                                try:
                                    loc = winreg.QueryValueEx(sk, "InstallLocation")[0]
                                    if loc:
                                        cands.insert(0, Path(loc))
                                except Exception:
                                    pass
                    except Exception:
                        continue
            except Exception:
                continue
    except Exception:
        pass

    for d in cands:
        try:
            if not d or not Path(d).exists():
                continue
            for name in ("sunrise-client.exe", "sunrise-launcher.exe",
                         "Sunrise.exe", "sunrise.exe", "Horizon.exe"):
                f = Path(d) / name
                if f.exists():
                    return {"dir": Path(d), "client": f,
                            "prepare": Path(d) / "sunrise-prepare.exe"}
            # 目录里有任何 sunrise*.exe 也算
            hits = list(Path(d).glob("sunrise*.exe")) + list(Path(d).glob("*Sunrise*.exe"))
            if hits:
                return {"dir": Path(d), "client": hits[0],
                        "prepare": Path(d) / "sunrise-prepare.exe"}
        except Exception:
            continue
    return {}


def scan_install(max_depth=4) -> dict:
    """在 LOCALAPPDATA / Program Files 里扫 exe（安装到奇怪位置时用）"""
    import os
    roots = [Path(os.environ.get("LOCALAPPDATA", "")),
             Path(os.environ.get("PROGRAMFILES", "")),
             Path(os.environ.get("PROGRAMFILES(X86)", "") or "C:/Program Files (x86)"),
             Path.home() / "Downloads",
             Path.home() / "Desktop"]
    for root in roots:
        try:
            if not root or not root.exists():
                continue
            for cur, dirs, files in os.walk(root):
                depth = len(Path(cur).relative_to(root).parts)
                if depth > max_depth:
                    dirs[:] = []
                    continue
                for f in files:
                    if f.lower().endswith(".exe") and "sunrise" in f.lower():
                        p = Path(cur) / f
                        return {"dir": Path(cur), "client": p,
                                "prepare": Path(cur) / "sunrise-prepare.exe"}
        except Exception:
            continue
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
    """通过国内加速下载安装包（已有就直接复用）"""
    import urllib.request
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / "sunrise-launcher-setup.exe"

    # 已有安装包（>50MB）就不再重复下载，也不联网
    try:
        if dest.exists() and dest.stat().st_size > 50 * 1024 * 1024:
            log(f"已有安装包，跳过下载：{dest.name}（{dest.stat().st_size//1024//1024} MB）")
            if progress:
                progress(dest.stat().st_size, dest.stat().st_size)
            return dest
    except Exception:
        pass

    url = find_setup_url()
    proxies = [PROXY + url, url]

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


def run_installer(setup: Path, log=print, silent=False):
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


def bundled_launcher():
    """内置的 Horizon 启动器（打包时放在 rust/ 目录）"""
    for base in (apppaths.app_dir(), apppaths.res_dir()):
        p = Path(base) / "rust" / "sunrise-launcher.exe"
        if p.exists():
            return p
    return None
