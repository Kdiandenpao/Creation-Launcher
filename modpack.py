"""
整合包（.mrpack）解析与安装
格式：zip 内含 modrinth.index.json + overrides/
"""
import json
import zipfile
import urllib.request
from pathlib import Path

UA = {"User-Agent": "CL-Launcher/1.0"}


def is_mrpack(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return "modrinth.index.json" in z.namelist()
    except Exception:
        return False


def parse(path: Path) -> dict:
    """解析 mrpack，返回 {name, mc, loader, loader_ver, files[], overrides}"""
    path = Path(path)
    with zipfile.ZipFile(path) as z:
        idx = json.loads(z.read("modrinth.index.json").decode("utf-8"))
        names = z.namelist()
        has_over = any(n.startswith("overrides/") or n.startswith("client-overrides/")
                       for n in names)

    deps = idx.get("dependencies") or {}
    mc = deps.get("minecraft", "")
    loader = "原版"
    loader_ver = ""
    if "fabric-loader" in deps:
        loader = "Fabric"
        loader_ver = deps["fabric-loader"]
    elif "quilt-loader" in deps:
        loader = "Quilt"
        loader_ver = deps["quilt-loader"]
    elif "neoforge" in deps:
        loader = "NeoForge"
        loader_ver = deps["neoforge"]
    elif "forge" in deps:
        loader = "Forge"
        loader_ver = deps["forge"]

    files = []
    for f in idx.get("files", []):
        downloads = f.get("downloads") or []
        if not downloads:
            continue
        files.append({
            "path": f.get("path"),
            "url": downloads[0],
            "size": f.get("fileSize", 0),
        })

    return {
        "name": idx.get("name") or path.stem,
        "versionId": idx.get("versionId", ""),
        "mc": mc,
        "loader": loader,
        "loader_ver": loader_ver,
        "files": files,
        "has_overrides": has_over,
        "zip": str(path),
    }


def download(url: str, dest: Path, progress=None) -> bool:
    """普通下载（整合包本体）"""
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(dest, "wb") as fp:
                while True:
                    chunk = r.read(262144)
                    if not chunk:
                        break
                    fp.write(chunk)
                    done += len(chunk)
                    if progress and total:
                        progress(done, total)
        return dest.stat().st_size > 0
    except Exception:
        return False


def extract_overrides(mrpack: Path, target_dir: Path) -> int:
    """把 overrides/ 和 client-overrides/ 解到版本目录，返回文件数"""
    n = 0
    target_dir = Path(target_dir)
    with zipfile.ZipFile(mrpack) as z:
        for info in z.infolist():
            for prefix in ("overrides/", "client-overrides/"):
                if info.filename.startswith(prefix):
                    rel = info.filename[len(prefix):]
                    if not rel or rel.endswith("/"):
                        continue
                    out = target_dir / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(out, "wb") as dst:
                        dst.write(src.read())
                    n += 1
                    break
    return n
