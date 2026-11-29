"""
自动下载 Minecraft Java 运行时（Mojang 官方清单）
用法：download_runtime("java-runtime-epsilon", target_dir, log, progress)
"""
import json
import os
import stat
import time
import urllib.request
from pathlib import Path

UA = {"User-Agent": "CL-Launcher/1.0"}
ALL_URL = ("https://launchermeta.mojang.com/v1/products/java-runtime/"
           "2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json")

# 组件 → 对应 Java 主版本（大致）
COMPONENT_FOR_MAJOR = {
    25: "java-runtime-epsilon",
    21: "java-runtime-delta",
    17: "java-runtime-beta",
    16: "java-runtime-alpha",
    8: "jre-legacy",
}


def _get_json(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def component_for(major: int) -> str:
    if major in COMPONENT_FOR_MAJOR:
        return COMPONENT_FOR_MAJOR[major]
    # 取最接近且不小于的
    for m in sorted(COMPONENT_FOR_MAJOR):
        if m >= major:
            return COMPONENT_FOR_MAJOR[m]
    return COMPONENT_FOR_MAJOR[25]


def find_runtime(component: str):
    """返回 (manifest_url, version_name)"""
    data = _get_json(ALL_URL)
    win = data.get("windows-x64", {})
    arr = win.get(component) or []
    if not arr:
        raise RuntimeError(f"没有找到 {component} 的 Windows 版本")
    return arr[0]["manifest"]["url"], arr[0].get("version", {}).get("name", "")


def download_runtime(component: str, target: Path, log=print, progress=None):
    """下载并解压运行时到 target（target 即 runtime 组件目录）"""
    target = Path(target)
    manifest_url, ver = find_runtime(component)
    log(f"获取 Java 运行时清单：{component} {ver}")
    manifest = _get_json(manifest_url)
    files = manifest.get("files", {})
    total = len(files)
    log(f"需要下载 {total} 个文件")

    target.mkdir(parents=True, exist_ok=True)
    done = 0
    failed = 0
    for rel, info in files.items():
        done += 1
        if info.get("type") == "directory":
            (target / rel).mkdir(parents=True, exist_ok=True)
            continue
        raw = info.get("downloads", {}).get("raw", {})
        url = raw.get("url")
        if not url:
            # 可能是 lzma 包或软链接，跳过
            continue
        out = target / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if out.exists() and out.stat().st_size == raw.get("size", -1):
            continue
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            out.write_bytes(data)
            if info.get("executable"):
                try:
                    os.chmod(out, out.stat().st_mode | stat.S_IEXEC)
                except Exception:
                    pass
        except Exception:
            failed += 1
        if progress:
            progress(done, total)
        if done % 30 == 0:
            log(f"  已下载 {done}/{total}")
    log(f"Java 运行时安装完成（失败 {failed} 个）")
    return target / "bin" / "java.exe"


if __name__ == "__main__":
    import sys
    comp = sys.argv[1] if len(sys.argv) > 1 else "java-runtime-epsilon"
    dest = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("runtime") / comp
    download_runtime(comp, dest)
