"""
Minecraft 原版下载器
支持官方源与 BMCLAPI 镜像源，带进度回调
"""
import json
import os
import threading
import urllib.request
import urllib.error
import fastdl
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

UA = {"User-Agent": "CL-Launcher/1.0"}

SOURCES = {
    "官方源": {
        "manifest": "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json",
        "libraries": "https://libraries.minecraft.net/",
        "assets": "https://resources.download.minecraft.net/",
    },
    "镜像源（BMCLAPI）": {
        "manifest": "https://bmclapi2.bangbang93.com/mc/game/version_manifest_v2.json",
        "libraries": "https://bmclapi2.bangbang93.com/maven/",
        "assets": "https://bmclapi2.bangbang93.com/assets/",
    },
}

def source_names():
    return list(SOURCES.keys())


def _get(url: str, timeout=30) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _download(url: str, dest: Path, timeout=60) -> int:
    """走多线程下载器"""
    return fastdl.download(url, Path(dest), connections=8, timeout=timeout)


def fix_url(url: str, source: str, version_id: str = "") -> str:
    """把 Mojang 地址换成镜像地址"""
    if source not in SOURCES or "BMCLAPI" not in SOURCES[source]["manifest"]:
        return url
    base = "https://bmclapi2.bangbang93.com"
    if "piston-meta.mojang.com/v1/packages" in url and version_id:
        return f"{base}/version/{version_id}/json"
    if "launchermeta.mojang.com" in url or "piston-meta.mojang.com" in url:
        return url.replace("https://piston-meta.mojang.com", base).replace(
            "https://launchermeta.mojang.com", base)
    if "libraries.minecraft.net" in url:
        return url.replace("https://libraries.minecraft.net/", base + "/maven/")
    if "resources.download.minecraft.net" in url:
        return url.replace("https://resources.download.minecraft.net/", base + "/assets/")
    return url


# ---------------- 版本清单 ----------------
def get_versions(source: str = "官方源", only_release=True):
    """返回 [{'id':..., 'type':..., 'url':...}]"""
    raw = _get(SOURCES[source]["manifest"])
    data = json.loads(raw.decode())
    out = []
    for v in data.get("versions", []):
        if only_release and v.get("type") != "release":
            continue
        out.append({"id": v["id"], "type": v.get("type"), "url": v.get("url")})
    return out, data.get("latest", {})


# ---------------- 下载一个版本 ----------------
def download_version(version_id: str, source: str, mc_dir: Path,
                     progress=None, log=print, threads=8) -> bool:
    """
    下载指定版本到 mc_dir（会创建 versions/<id>/、libraries/、assets/）
    progress(done, total, text) 用于 UI 进度
    """
    mc_dir = Path(mc_dir)
    vdir = mc_dir / "versions" / version_id
    vdir.mkdir(parents=True, exist_ok=True)

    _p = progress or (lambda d, t, s: None)

    # 1) 版本清单 → 找到这个版本的 json 地址
    log(f"获取 {version_id} 的版本信息…")
    raw = _get(SOURCES[source]["manifest"])
    manifest = json.loads(raw.decode())
    entry = next((v for v in manifest["versions"] if v["id"] == version_id), None)
    if not entry:
        log(f"❌ 找不到版本 {version_id}")
        return False

    vurl = fix_url(entry["url"], source, version_id)
    vjson = json.loads(_get(vurl).decode())

    # 保存版本 json
    (vdir / f"{version_id}.json").write_text(
        json.dumps(vjson, ensure_ascii=False, indent=2), encoding="utf-8")
    log("✅ 版本信息已保存")

    # 2) 客户端 jar
    client = vjson.get("downloads", {}).get("client")
    jar_path = vdir / f"{version_id}.jar"
    if client:
        url = fix_url(client["url"], source, version_id)
        if not jar_path.exists() or jar_path.stat().st_size != client.get("size", 0):
            log(f"下载客户端主体（{client.get('size', 0) / 1048576:.1f} MB）…")
            _download(url, jar_path)
        log("✅ 客户端主体完成")

    # 3) 库文件
    libs = vjson.get("libraries", [])
    lib_tasks = []
    for lib in libs:
        art = lib.get("downloads", {}).get("artifact")
        if not art or not art.get("url"):
            continue
        dest = mc_dir / "libraries" / art["path"]
        if dest.exists() and dest.stat().st_size == art.get("size", 0):
            continue
        lib_tasks.append((fix_url(art["url"], source, version_id), dest))

    # natives
    for lib in libs:
        for key, cls in (lib.get("downloads", {}).get("classifiers") or {}).items():
            if "natives-windows" not in key:
                continue
            dest = mc_dir / "libraries" / cls["path"]
            if dest.exists() and dest.stat().st_size == cls.get("size", 0):
                continue
            lib_tasks.append((fix_url(cls["url"], source, version_id), dest))

    total_libs = len(lib_tasks)
    log(f"需要下载 {total_libs} 个库文件")
    done = 0
    if total_libs:
        with ThreadPoolExecutor(max_workers=threads) as ex:
            futs = {ex.submit(_download, u, d): d for u, d in lib_tasks}
            for fut in as_completed(futs):
                done += 1
                _p(done, total_libs, f"库文件 {done}/{total_libs}")
                try:
                    fut.result()
                except Exception as e:
                    log(f"⚠️ 库文件失败: {futs[fut].name} ({e})")
    log("✅ 库文件完成")

    # 4) 资源文件
    ai = vjson.get("assetIndex")
    if ai:
        index_path = mc_dir / "assets" / "indexes" / f"{ai['id']}.json"
        if not index_path.exists():
            log("下载资源索引…")
            _download(fix_url(ai["url"], source, version_id), index_path)
        index = json.loads(index_path.read_text(encoding="utf-8"))
        objects = index.get("objects", {})
        tasks = []
        for name, obj in objects.items():
            h = obj["hash"]
            dest = mc_dir / "assets" / "objects" / h[:2] / h
            if dest.exists() and dest.stat().st_size == obj.get("size", 0):
                continue
            url = SOURCES[source]["assets"] + f"{h[:2]}/{h}"
            tasks.append((url, dest))

        total_assets = len(tasks)
        log(f"需要下载 {total_assets} 个资源文件")
        done = 0
        if total_assets:
            with ThreadPoolExecutor(max_workers=threads) as ex:
                futs = {ex.submit(_download, u, d): d for u, d in tasks}
                for fut in as_completed(futs):
                    done += 1
                    _p(done, total_assets, f"资源文件 {done}/{total_assets}")
                    try:
                        fut.result()
                    except Exception:
                        pass
        log("✅ 资源文件完成")

    _p(1, 1, "全部完成")
    log(f"🎉 {version_id} 下载完成")
    return True

# ---------------- 版本分类 ----------------
# 愚人节版本（Mojang 每年 4 月 1 日的整活版）
APRIL_FOOLS = {
    "1.rv-pre1", "3d shareware v1.34", "15w14a", "20w14infinite",
    "22w13oneblockatatime", "23w13a_or_b", "24w14potato",
    "25w14craftmine", "2.0", "1.9_april_fools",
}

CATEGORIES = ["原版（正式版）", "快照版", "远古版", "愚人节版"]


def categorize(ver_id: str, ver_type: str) -> str:
    """判断一个版本属于哪一类"""
    low = ver_id.lower()
    if low in APRIL_FOOLS or any(k in low for k in
                                 ("oneblockatatime", "potato", "craftmine",
                                  "infinite", "or_b", "shareware", "april")):
        return "愚人节版"
    if ver_type in ("old_beta", "old_alpha"):
        return "远古版"
    if ver_type == "snapshot":
        return "快照版"
    return "原版（正式版）"


def get_all_versions(source: str = "官方源"):
    """返回全部版本（含快照/远古/愚人节），带分类"""
    raw = _get(SOURCES[source]["manifest"])
    data = json.loads(raw.decode())
    out = []
    for v in data.get("versions", []):
        out.append({
            "id": v["id"],
            "type": v.get("type"),
            "url": v.get("url"),
            "category": categorize(v["id"], v.get("type", "")),
        })
    return out, data.get("latest", {})
