"""
驱动 Sunrise 官方 CLI（sunrise-launcher.exe）
命令：versions / install <tag> / prepare --minecraft <dir> / account list / play
"""
import json
import subprocess
import time
from pathlib import Path

import apppaths

EXE_NAMES = ("sunrise-launcher.exe", "SunriseLauncher.exe", "sunrise.exe")


def find_launcher() -> Path | None:
    """找 sunrise-launcher.exe"""
    cands = []
    try:
        cfgp = apppaths.app_dir() / "config.json"
        if cfgp.exists():
            d = json.loads(cfgp.read_text(encoding="utf-8"))
            if d.get("sunrise_dir"):
                p = Path(d["sunrise_dir"])
                cands += [p / n for n in EXE_NAMES]
    except Exception:
        pass
    # 内置优先（打包时随启动器一起带的）
    bundled = [
        apppaths.app_dir() / "rust" / "sunrise-launcher.exe",
        apppaths.res_dir() / "rust" / "sunrise-launcher.exe",
        Path(r"D:\CL-Launcher\rust\sunrise-launcher.exe"),
    ]
    cands += [
        Path(r"D:\Sunrise Launcher\sunrise-launcher.exe"),
        Path.home() / "AppData/Local/Programs/Sunrise/sunrise-launcher.exe",
        Path.home() / "AppData/Local/Sunrise/sunrise-launcher.exe",
        Path(r"C:\Program Files\Sunrise\sunrise-launcher.exe"),
        apppaths.app_dir() / "Sunrise" / "sunrise-launcher.exe",
    ]
    for c in bundled + cands:
        if c and Path(c).exists():
            return Path(c)
    return None


def _proxy_env():
    """从启动器设置里读代理，转成子进程环境变量"""
    import os
    env = os.environ.copy()
    try:
        cfgp = apppaths.app_dir() / "config.json"
        if cfgp.exists():
            d = json.loads(cfgp.read_text(encoding="utf-8"))
            url = (d.get("proxy_url") or "").strip()
            if d.get("proxy_enabled") and url:
                if "://" not in url:
                    url = "http://" + url
                for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
                    env[k] = url
    except Exception:
        pass
    return env


def run_stream(exe: Path, args: list, on_line=None, timeout=3600, visible=False):
    """
    运行命令并逐行回调输出。
    返回 (退出码, 全部输出)
    visible=True 时弹出控制台窗口（需要用户交互的登录用）
    """
    flags = 0 if visible else getattr(subprocess, "CREATE_NO_WINDOW", 0)
    cmd = [str(exe)] + [str(a) for a in args]
    out_lines = []
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=flags, cwd=str(Path(exe).parent),
                             env=_proxy_env(), stdin=subprocess.DEVNULL)
    except Exception as e:
        if on_line:
            on_line(f"启动失败：{e}")
        return -1, ""

    # 心跳：命令长时间无输出时提示，避免用户以为卡死
    import threading as _th
    hb_stop = {"v": False}
    last = {"t": time.time()}

    def heartbeat():
        n = 0
        while not hb_stop["v"]:
            time.sleep(5)
            if hb_stop["v"]:
                break
            if time.time() - last["t"] >= 30:
                n += 1
                if on_line:
                    try:
                        on_line(f"…仍在进行（已等待 {n*30} 秒，命令还没输出）")
                    except Exception:
                        pass
                last["t"] = time.time()

    _th.Thread(target=heartbeat, daemon=True).start()

    try:
        import os
        buf = b""
        fd = p.stdout.fileno()
        while True:
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            buf += chunk
            # 同时按 \n 和 \r 切分（进度条用 \r）
            while True:
                idx_n = buf.find(b"\n")
                idx_r = buf.find(b"\r")
                if idx_n == -1 and idx_r == -1:
                    break
                if idx_r == -1 or (idx_n != -1 and idx_n < idx_r):
                    idx = idx_n
                else:
                    idx = idx_r
                raw = buf[:idx]
                buf = buf[idx + 1:]
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                out_lines.append(line)
                last["t"] = time.time()
                if on_line:
                    try:
                        on_line(line)
                    except Exception:
                        pass
        if buf.strip():
            line = buf.decode("utf-8", "replace").strip()
            out_lines.append(line)
            if on_line:
                try:
                    on_line(line)
                except Exception:
                    pass
        code = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        if on_line:
            on_line("命令超时，已终止")
        code = -9
    except Exception as e:
        p.kill()
        if on_line:
            on_line(f"运行出错：{e}")
        code = -1
    hb_stop["v"] = True
    return code, "\n".join(out_lines)


def installed_versions(exe: Path, on_line=None):
    """列出已安装版本（解析 versions 输出）"""
    code, out = run_stream(exe, ["versions", "--json"], on_line=on_line, timeout=120)
    if code == 0 and out.strip():
        try:
            data = json.loads(out)
            return data
        except Exception:
            pass
    # 退化为文本
    code, out = run_stream(exe, ["versions"], on_line=on_line, timeout=120)
    lines = [l for l in out.splitlines() if l.strip() and not l.lower().startswith("error")]
    return {"_text": lines}


def ensure_install(exe: Path, on_line=None) -> bool:
    v = installed_versions(exe, on_line)
    has = False
    if isinstance(v, dict):
        if v.get("_text"):
            has = len(v["_text"]) > 0
        else:
            has = bool(v.get("installed") or v.get("versions") or v)
    if has:
        if on_line:
            on_line("已安装 Sunrise 版本，跳过安装")
        return True
    if on_line:
        on_line("正在安装 Sunrise 最新版本（download，可能几分钟）…")
    code, _ = run_stream(exe, ["install", "latest"], on_line=on_line, timeout=3600)
    return code == 0


def ensure_prepared(exe: Path, mc_dir: Path, on_line=None) -> bool:
    if on_line:
        on_line(f"正在准备资源（读取你的游戏目录：{mc_dir}）…")
    code, _ = run_stream(exe, ["prepare", "--minecraft", str(mc_dir)],
                         on_line=on_line, timeout=3600)
    return code == 0


def has_account(exe: Path, on_line=None) -> bool:
    code, out = run_stream(exe, ["account", "list", "--json"], on_line=None, timeout=60)
    if code != 0:
        return False
    txt = out.strip()
    if not txt:
        return False
    try:
        data = json.loads(txt)
        if isinstance(data, list):
            return len(data) > 0
        if isinstance(data, dict):
            return bool(data.get("accounts") or data.get("account"))
    except Exception:
        pass
    return "owning" in txt.lower() or "@" in txt or len(txt) > 10


def sign_in(exe: Path, on_line=None):
    """弹出控制台让用户在浏览器里完成微软登录（设备码）"""
    if on_line:
        on_line("请在弹出的黑窗口里按提示完成微软登录…")
    return run_stream(exe, ["account", "sign-in"], on_line=on_line,
                      timeout=900, visible=True)


def play(exe: Path, on_line=None, server: str = ""):
    args = ["play", "--json"]
    if server:
        args += ["--server", server]
    return run_stream(exe, args, on_line=on_line, timeout=60 * 60 * 6)

def account_signed_in(exe: Path) -> bool:
    """快速判断是否已登录微软账号"""
    code, out = run_stream(exe, ["account", "list"], timeout=30)
    return "no microsoft account" not in out.lower()


def version_installed(exe: Path) -> bool:
    """快速判断是否已安装游戏构建"""
    code, out = run_stream(exe, ["versions", "--json"], timeout=30)
    try:
        data = json.loads(out)
        if isinstance(data, dict):
            data = data.get("versions") or data.get("builds") or []
        if isinstance(data, list):
            return any(bool(x.get("installed")) for x in data if isinstance(x, dict))
    except Exception:
        pass
    return "installed" in out.lower()


def _proxy_url():
    """读设置里的代理，返回 http://host:port 或 None"""
    try:
        cfgp = apppaths.app_dir() / "config.json"
        if not cfgp.exists():
            return None
        d = json.loads(cfgp.read_text(encoding="utf-8"))
        if not d.get("proxy_enabled"):
            return None
        url = (d.get("proxy_url") or "").strip()
        if not url:
            return None
        if "://" in url:
            url = url.split("://", 1)[1]
        return url
    except Exception:
        return None


def _set_system_proxy(enable: bool, server: str = ""):
    """临时设置 Windows 系统代理（Horizon 这类 Tauri 应用会读它）"""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                             0, winreg.KEY_SET_VALUE | winreg.KEY_READ)
        if enable:
            old_enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
            try:
                old_server = winreg.QueryValueEx(key, "ProxyServer")[0]
            except Exception:
                old_server = ""
            winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, server)
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 1)
            winreg.CloseKey(key)
            return (old_enable, old_server)
        winreg.CloseKey(key)
    except Exception:
        return None
    return None


def open_gui(exe: Path):
    """打开 Sunrise 界面；若设置了代理，临时开系统代理让它能连 GitHub"""
    import subprocess
    import threading
    import time as _t

    proxy = _proxy_url()
    backup = None
    if proxy:
        backup = _set_system_proxy(True, proxy)

    subprocess.Popen([str(exe)], cwd=str(Path(exe).parent), env=_proxy_env(),
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))

    # 代理保持到 Horizon 退出（安装 26.3 可能要好几分钟）
    if backup:
        def restore():
            # 等 Horizon 主进程结束（最多 2 小时）
            _t.sleep(5)
            import psutil
            for _ in range(7200):
                alive = False
                try:
                    for proc in psutil.process_iter(["name", "exe"]):
                        if (proc.info.get("exe") or "").lower() == str(exe).lower():
                            alive = True
                            break
                except Exception:
                    pass
                if not alive:
                    break
                _t.sleep(1)
            try:
                import winreg
                key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                     r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
                                     0, winreg.KEY_SET_VALUE)
                winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, int(backup[0]))
                if backup[1]:
                    winreg.SetValueEx(key, "ProxyServer", 0, winreg.REG_SZ, backup[1])
                winreg.CloseKey(key)
            except Exception:
                pass
        threading.Thread(target=restore, daemon=True).start()
