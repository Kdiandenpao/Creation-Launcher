"""
加载器支持：原版 / Fabric / Quilt / Forge / NeoForge / OptiFine
- Fabric、Quilt：官方 meta 直接生成 profile（无需运行安装器）
- Forge、NeoForge：下载 installer jar 后静默安装
- OptiFine：引导用户下载后自动安装
"""
import json
import re
import subprocess
import tempfile
import urllib.request
import urllib.error
import fastdl
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

UA = {"User-Agent": "CL-Launcher/1.0"}

LOADERS = ["原版", "Fabric", "Quilt", "Forge", "NeoForge"]
SHADER_TOOLS = ["不安装", "OptiFine"]


def _get(url, timeout=60) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _download(url, dest: Path, timeout=120):
    """走多线程下载器"""
    return fastdl.download(url, Path(dest), connections=8, timeout=timeout)


# ---------------- 版本列表 ----------------
def get_loader_versions(loader: str, mc: str) -> list:
    if loader == "原版":
        return []
    if loader == "Fabric":
        data = json.loads(_get(f"https://meta.fabricmc.net/v2/versions/loader/{mc}").decode())
        stable = [d["loader"]["version"] for d in data if d.get("loader", {}).get("stable")]
        others = [d["loader"]["version"] for d in data if not d.get("loader", {}).get("stable")]
        # 稳定版排前面，后面跟测试版
        return stable + others
    if loader == "Quilt":
        data = json.loads(_get(f"https://meta.quiltmc.org/v3/versions/loader/{mc}").decode())
        return [d["loader"]["version"] for d in data]
    if loader == "Forge":
        xml = _get("https://files.minecraftforge.net/maven/net/minecraftforge/forge/maven-metadata.xml").decode()
        vals = re.findall(r"<version>([^<]+)</version>", xml)
        return [v.split("-", 1)[1] for v in vals if v.startswith(mc + "-")]
    if loader == "NeoForge":
        data = json.loads(_get(
            "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge").decode())
        # neoforge 版本号形如 21.1.80 → 对应 mc 1.21.1
        parts = mc.split(".")
        if len(parts) >= 2:
            prefix = f"{parts[1]}.{parts[2] if len(parts) > 2 else '0'}"
            return [v for v in data.get("versions", []) if v.startswith(prefix + ".")]
        return []
    if loader == "OptiFine":
        return []   # 需要从官网手动下载
    return []


# ---------------- Fabric / Quilt 安装 ----------------
def install_fabric_like(loader: str, mc: str, ver: str, mc_dir: Path,
                        log=print, progress=None) -> str:
    _p = progress or (lambda d, t, s: None)
    base = "https://meta.fabricmc.net" if loader == "Fabric" else "https://meta.quiltmc.org"
    path = "v2" if loader == "Fabric" else "v3"
    log(f"获取 {loader} {ver} 安装配置…")
    prof = json.loads(_get(f"{base}/{path}/versions/loader/{mc}/{ver}/profile/json").decode())

    vid = prof.get("id") or f"{loader.lower()}-{ver}-{mc}"
    vdir = mc_dir / "versions" / vid
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / f"{vid}.json").write_text(
        json.dumps(prof, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"✅ 版本配置已生成：{vid}")

    libs = [(l["name"], l["url"] + _lib_path(l["name"]))
            for l in prof.get("libraries", []) if l.get("url")]
    log(f"需要下载 {len(libs)} 个加载器库文件")
    done = 0
    for name, url in libs:
        dest = mc_dir / "libraries" / _lib_path(name)
        done += 1
        _p(done, len(libs), f"加载器库 {done}/{len(libs)}")
        if dest.exists():
            continue
        try:
            _download(url, dest)
        except Exception as e:
            log(f"⚠️ {name} 下载失败：{e}")
    log("✅ 加载器安装完成")
    return vid


def _lib_path(name: str) -> str:
    parts = name.split(":")
    g, a, v = parts[0], parts[1], parts[2]
    return f"{g.replace('.', '/')}/{a}/{v}/{a}-{v}.jar"


# ---------------- Forge / NeoForge 安装 ----------------
def find_java(mc_dir: Path):
    """找一个能用的 java"""
    cands = []
    for rt in ("java-runtime-delta", "java-runtime-gamma", "java-runtime-beta", "jre-legacy"):
        p = Path.home() / "AppData" / "Roaming" / ".minecraft" / "runtime" / rt / "bin" / "java.exe"
        if p.exists():
            cands.append(p)
    local = mc_dir / "runtime"
    if local.exists():
        for p in local.rglob("java.exe"):
            cands.append(p)
    return cands[0] if cands else None


def install_forge_like(loader: str, mc: str, ver: str, mc_dir: Path,
                       java: Path, log=print) -> str:
    if loader == "Forge":
        url = (f"https://maven.minecraftforge.net/net/minecraftforge/forge/"
               f"{mc}-{ver}/forge-{mc}-{ver}-installer.jar")
        vid = f"{mc}-forge-{ver}"
    else:
        url = (f"https://maven.neoforged.net/releases/net/neoforged/neoforge/"
               f"{ver}/neoforge-{ver}-installer.jar")
        vid = f"neoforge-{ver}"

    log(f"下载 {loader} 安装器…")
    tmp = Path(tempfile.gettempdir()) / f"{loader}-{ver}-installer.jar"
    _download(url, tmp)
    log(f"运行安装器（{tmp.name}）…")
    proc = subprocess.run(
        [str(java), "-jar", str(tmp), "--installClient", str(mc_dir)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=(0x08000000 if __import__("os").name == "nt" else 0))
    if proc.returncode != 0:
        tail = (proc.stdout or "")[-400:] + (proc.stderr or "")[-400:]
        raise RuntimeError(f"安装器失败：{tail}")
    log("✅ 安装器执行完成")
    return vid


# ---------------- OptiFine ----------------
def install_optifine(mc: str, jar_path: Path, mc_dir: Path, java: Path, log=print) -> str:
    """用用户下载的 OptiFine jar 安装"""
    if not jar_path.exists():
        raise FileNotFoundError(f"找不到 OptiFine 安装包：{jar_path}")
    log("运行 OptiFine 安装器…")
    proc = subprocess.run(
        [str(java), "-jar", str(jar_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        input="\n", timeout=600)
    log("✅ OptiFine 安装器已执行（若弹窗请按提示点 Install）")
    return f"OptiFine-{mc}"

# ---------------- 检测版本当前的加载器 ----------------
def detect_loader(vdir: Path) -> dict:
    """返回 {'loader': 'Fabric'/'原版'/..., 'version': 加载器版本, 'mc': 基础MC版本}"""
    vdir = Path(vdir)
    out = {"loader": "原版", "version": "", "mc": ""}
    vj_path = vdir / f"{vdir.name}.json"
    data = None
    if vj_path.exists():
        try:
            data = json.loads(vj_path.read_text(encoding="utf-8", errors="replace"))
        except Exception:
            data = None

    # 基础 MC 版本（优先级：inheritsFrom > 目录名 > assetIndex）
    import re
    if data and data.get("inheritsFrom"):
        out["mc"] = str(data["inheritsFrom"])
    if not out["mc"]:
        m = re.search(r"(1\.\d+(?:\.\d+)?)", vdir.name)
        if m:
            out["mc"] = m.group(1)
    if not out["mc"] and data:
        ai = data.get("assetIndex") or {}
        if ai.get("id") and str(ai["id"]).count(".") >= 1:
            out["mc"] = str(ai["id"])

    # 加载器判断
    name = vdir.name.lower()
    libs = ""
    main = ""
    if data:
        main = (data.get("mainClass") or "").lower()
        libs = " ".join(str(l.get("name", "")) for l in data.get("libraries", [])).lower()
    blob = f"{name} {main} {libs}"

    if "quilt" in blob:
        out["loader"] = "Quilt"
    elif "fabric" in blob:
        out["loader"] = "Fabric"
    elif "neoforge" in blob:
        out["loader"] = "NeoForge"
    elif "forge" in blob:
        out["loader"] = "Forge"
    elif "optifine" in blob:
        out["loader"] = "OptiFine"
    else:
        out["loader"] = "原版"

    # 加载器版本号（从 name 或 libs 里抠）
    import re
    if out["loader"] in ("Fabric", "Quilt"):
        m = re.search(r"loader[/:\-](\d+\.\d+\.\d+)", libs) or \
            re.search(r"(\d+\.\d+\.\d+)", name)
        if m:
            out["version"] = m.group(1)
    elif out["loader"] in ("Forge", "NeoForge"):
        m = re.search(r"(?:forge[/:\-]|forge-)(\d+[\d.\-]*)", libs) or \
            re.search(r"forge-?(\d+[\d.]*)", name)
        if m:
            out["version"] = m.group(1).strip("-")
    return out
