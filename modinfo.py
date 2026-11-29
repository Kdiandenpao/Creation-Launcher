"""
读取本地模组信息（名称 / 简介 / 作者 / 版本）
支持：Fabric(fabric.mod.json) / Forge、NeoForge(META-INF/mods.toml|MANIFEST)
"""
import json
import re
import zipfile
from pathlib import Path

_CACHE = {}


def _from_fabric(zf: zipfile.ZipFile) -> dict:
    for name in ("fabric.mod.json", "quilt.mod.json"):
        try:
            raw = zf.read(name).decode("utf-8", "replace")
            j = json.loads(raw)
            meta = j.get("quilt_loader", {}).get("metadata", j)
            md = j.get("metadata") or {}
            name = meta.get("name") or j.get("name") or j.get("id") or ""
            desc = meta.get("description") or md.get("description") or j.get("description") or ""
            if isinstance(desc, dict):
                desc = desc.get("en_us") or next(iter(desc.values()), "")
            authors = meta.get("contributors") or j.get("authors") or []
            if isinstance(authors, dict):
                authors = list(authors.keys())
            elif isinstance(authors, list):
                authors = [a.get("name") if isinstance(a, dict) else str(a) for a in authors]
            ver = meta.get("version") or j.get("version") or ""
            if name or desc:
                return {"name": name, "desc": str(desc), "authors": authors[:3],
                        "version": str(ver), "loader": "Fabric/Quilt"}
        except Exception:
            continue
    return {}


def _from_forge(zf: zipfile.ZipFile) -> dict:
    for name in ("META-INF/mods.toml", "META-INF/neoforge.mods.toml", "mods.toml"):
        try:
            raw = zf.read(name).decode("utf-8", "replace")
        except Exception:
            continue
        out = {}
        m = re.search(r'displayName\s*=\s*"([^"]+)"', raw)
        if m:
            out["name"] = m.group(1)
        m = re.search(r'description\s*=\s*"([^"]+)"', raw, re.S)
        if m:
            out["desc"] = m.group(1)[:500]
        else:
            m = re.search(r"description\s*=\s*'''([^']+)'''", raw, re.S)
            if m:
                out["desc"] = m.group(1)[:500]
        m = re.search(r'authors\s*=\s*"([^"]+)"', raw)
        if m:
            out["authors"] = [m.group(1)]
        m = re.search(r'version\s*=\s*"([^"]+)"', raw)
        if m:
            out["version"] = m.group(1)
        if out.get("name") or out.get("desc"):
            out["loader"] = "Forge/NeoForge"
            return out
    return {}


def read_mod(jar_path) -> dict:
    """读取单个模组 jar 的元数据（带缓存）"""
    p = Path(jar_path)
    key = str(p).lower()
    if key in _CACHE:
        return _CACHE[key]
    info = {"name": p.stem, "desc": "", "authors": [], "version": "", "loader": ""}
    try:
        if p.suffix.lower() not in (".jar", ".zip") or not p.exists():
            return info
        with zipfile.ZipFile(p) as zf:
            info.update({k: v for k, v in _from_fabric(zf).items() if v})
            if not info.get("desc"):
                info.update({k: v for k, v in _from_forge(zf).items() if v})
    except Exception:
        pass
    _CACHE[key] = info
    return info


def short_desc(info: dict, limit=120) -> str:
    d = (info.get("desc") or "").strip().replace("\n", " ")
    d = re.sub(r"\s+", " ", d)
    return d[:limit]
