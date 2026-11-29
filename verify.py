"""
启动前文件完整性校验
检查：版本 json / 主 jar / 库文件 / 资源索引 / 部分资源对象
"""
import json
from pathlib import Path

import apppaths


def _mc_dir() -> Path:
    try:
        import launcher as core
        return core.MC_DIR
    except Exception:
        return apppaths.app_dir() / ".minecraft"


def _load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return None


def verify_version(version: str, sample_assets: int = 40) -> dict:
    """返回 {'ok': bool, 'missing': {...}, 'summary': '...'}"""
    vdir = _mc_dir() / "versions" / version
    res = {"ok": True, "missing": {"json": [], "jar": [], "libs": [],
                                   "assets": [], "index": []},
           "summary": ""}

    if not vdir.exists():
        res["ok"] = False
        res["missing"]["json"].append(f"版本目录不存在：versions/{version}")
        res["summary"] = "版本目录不存在"
        return res

    vj_path = vdir / f"{version}.json"
    vj = _load_json(vj_path)
    if vj is None:
        res["ok"] = False
        res["missing"]["json"].append(f"{version}.json")
        res["summary"] = "版本 json 缺失或损坏"
        return res

    # ---- 主 jar（可能继承自父版本）----
    jar_ok = False
    cur = vj
    cur_dir = vdir
    depth = 0
    while cur is not None and depth < 5:
        name = cur_dir.name
        if (cur_dir / f"{name}.jar").exists():
            jar_ok = True
            break
        inh = cur.get("inheritsFrom")
        if not inh:
            break
        cur_dir = _mc_dir() / "versions" / inh
        cur = _load_json(cur_dir / f"{inh}.json")
        depth += 1
    if not jar_ok:
        res["ok"] = False
        res["missing"]["jar"].append(f"{version}.jar")

    # ---- 库文件（只检查本系统需要的）----
    libs_base = _mc_dir() / "libraries"
    try:
        import launcher as _core
        _allowed = _core.lib_allowed
        _name2path = getattr(_core, "name_to_path", None)
    except Exception:
        _allowed = lambda lib: True
        _name2path = None

    checked = 0
    for lib in (vj.get("libraries") or []):
        try:
            if not _allowed(lib):
                continue
        except Exception:
            pass
        dl = (lib.get("downloads") or {}).get("artifact") or {}
        rel = dl.get("path")
        if not rel and _name2path:
            nm = lib.get("name")
            if nm:
                rel = _name2path(nm)
        if not rel:
            continue
        checked += 1
        pp = libs_base / rel
        if not pp.exists() or pp.stat().st_size == 0:
            res["missing"]["libs"].append(rel)

    # ---- 资源索引 ----
    assets_base = _mc_dir() / "assets"
    ai = vj.get("assetIndex") or {}
    idx_id = ai.get("id")
    idx_path = assets_base / "indexes" / f"{idx_id}.json"
    if idx_id and not idx_path.exists():
        res["ok"] = False
        res["missing"]["index"].append(f"{idx_id}.json")
        idx = None
    else:
        idx = _load_json(idx_path) if idx_id else None

    # ---- 抽样资源对象 ----
    if idx and idx.get("objects"):
        objs = list(idx["objects"].items())[:sample_assets]
        for name, obj in objs:
            h = obj.get("hash", "")
            if not h:
                continue
            p = assets_base / "objects" / h[:2] / h
            if not p.exists() or p.stat().st_size == 0:
                res["missing"]["assets"].append(name)

    total_missing = sum(len(v) for v in res["missing"].values())
    if total_missing:
        res["ok"] = False
        parts = []
        if res["missing"]["json"]:
            parts.append(f"配置 {len(res['missing']['json'])}")
        if res["missing"]["jar"]:
            parts.append("主程序 jar")
        if res["missing"]["libs"]:
            parts.append(f"库文件 {len(res['missing']['libs'])}")
        if res["missing"]["index"]:
            parts.append("资源索引")
        if res["missing"]["assets"]:
            parts.append(f"资源文件 {len(res['missing']['assets'])}+")
        res["summary"] = "、".join(parts)
    else:
        res["summary"] = f"完整（检查了 {checked} 个库文件）"
    return res


def detail_text(res: dict, limit: int = 8) -> str:
    """生成给弹窗看的明细文本"""
    lines = []
    m = res.get("missing", {})
    for key, label in (("json", "版本配置"), ("jar", "主程序"),
                       ("libs", "库文件"), ("index", "资源索引"),
                       ("assets", "资源文件")):
        items = m.get(key) or []
        if not items:
            continue
        lines.append(f"· {label}：缺 {len(items)} 个")
        for it in items[:limit]:
            lines.append(f"    - {it}")
        if len(items) > limit:
            lines.append(f"    … 还有 {len(items) - limit} 个")
    return "\n".join(lines) if lines else "没有发现问题"
