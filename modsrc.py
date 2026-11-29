"""
模组下载源（走 mcimirror 国内镜像，无需 API Key）
- Modrinth：搜索/版本/文件全部走镜像，文件下载走 /data/... 代理
- CurseForge：搜索/版本走镜像代理，文件优先官方 CDN（edge.forgecdn.net 可直连）
"""
import json
import urllib.parse
import urllib.request
import urllib.error

UA = {"User-Agent": "CL-Launcher/1.0", "Accept": "application/json"}

MIRROR = "https://mod.mcimirror.top"
MODRINTH_DIRECT = "https://api.modrinth.com/v2"
CF_DIRECT = "https://api.curseforge.com/v1"

LOADER_MAP = {
    "Fabric": "fabric",
    "Quilt": "quilt",
    "Forge": "forge",
    "NeoForge": "neoforge",
    "原版": "",
}

CF_LOADER_ID = {"Fabric": 4, "Quilt": 5, "Forge": 1, "NeoForge": 6}


def _get_json(url: str, headers=None, timeout=25, prefer_mirror_fallback=None):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception as e:
        if prefer_mirror_fallback:
            req2 = urllib.request.Request(prefer_mirror_fallback, headers=h)
            with urllib.request.urlopen(req2, timeout=timeout) as r:
                return json.loads(r.read().decode())
        raise RuntimeError(f"请求失败: {e}")


# ---------------- Modrinth ----------------
def search_modrinth(query: str, mc: str = "", loader: str = "", limit: int = 20,
                    project_type: str = "mod", categories=None, index: str = "relevance"):
    facets = [[f"project_type:{project_type}"]]
    if mc:
        facets.append([f"versions:{mc}"])
    ld = LOADER_MAP.get(loader, "")
    if ld and project_type == "mod":
        facets.append([f"categories:{ld}"])
    if categories:
        cats = categories if isinstance(categories, (list, tuple)) else [categories]
        facets.append([f"categories:{c}" for c in cats if c])
    q = urllib.parse.urlencode({"query": query, "limit": limit,
                                "facets": json.dumps(facets),
                                "index": index})
    data = _get_json(f"{MIRROR}/modrinth/v2/search?{q}",
                     prefer_mirror_fallback=f"{MODRINTH_DIRECT}/search?{q}")
    out = []
    for h in data.get("hits", []):
        out.append({
            "id": h.get("project_id") or h.get("slug"),
            "slug": h.get("slug"),
            "title": h.get("title"),
            "desc": (h.get("description") or "")[:160],
            "downloads": h.get("downloads", 0),
            "icon": h.get("icon_url") or "",
            "source": "Modrinth",
        })
    return out


def modrinth_files(project_id: str, mc: str = "", loader: str = ""):
    ld = LOADER_MAP.get(loader, "")
    params = {}
    if mc:
        params["game_versions"] = json.dumps([mc])
    if ld:
        params["loaders"] = json.dumps([ld])
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    data = _get_json(f"{MIRROR}/modrinth/v2/project/{project_id}/version{q}",
                     prefer_mirror_fallback=f"{MODRINTH_DIRECT}/project/{project_id}/version{q}")
    out = []
    for v in data[:12]:
        files = v.get("files") or []
        if not files:
            continue
        f = next((x for x in files if x.get("primary")), files[0])
        fname = f.get("filename") or ""
        vid = v.get("id") or ""
        # 走镜像下载（比直连快上千倍）
        url = f"{MIRROR}/data/{project_id}/versions/{vid}/{urllib.parse.quote(fname)}"
        deps = []
        for d in (v.get("dependencies") or []):
            if d.get("dependency_type") == "required":
                deps.append({"project_id": d.get("project_id"),
                             "version_id": d.get("version_id")})
        out.append({
            "name": fname, "url": url, "version": v.get("version_number"),
            "loaders": v.get("loaders", []), "mc": v.get("game_versions", []),
            "deps": deps,
        })
    return out


def project_info(project_id: str):
    try:
        d = _get_json(f"{MIRROR}/modrinth/v2/project/{project_id}")
        return {"id": d.get("id") or project_id,
                "title": d.get("title") or project_id,
                "desc": (d.get("description") or "")[:100],
                "icon": d.get("icon_url") or ""}
    except Exception:
        return {"id": project_id, "title": project_id, "desc": "", "icon": ""}


# ---------------- CurseForge（免 Key，走镜像） ----------------
def search_curseforge(query: str, mc: str = "", loader: str = "",
                      api_key: str = "", limit: int = 20):
    # 有 Key 走官方接口，没有则走镜像
    base = f"{CF_DIRECT}/mods/search" if api_key else f"{MIRROR}/curseforge/v1/mods/search"
    params = {
        "gameId": 432, "classId": 6, "searchFilter": query,
        "pageSize": limit, "sortField": 2, "sortOrder": "desc",
    }
    if mc:
        params["gameVersion"] = mc
    ml = CF_LOADER_ID.get(loader)
    if ml:
        params["modLoaderType"] = ml
    q = urllib.parse.urlencode(params)
    hdr = {"x-api-key": api_key} if api_key else None
    try:
        data = _get_json(f"{base}?{q}", headers=hdr)
    except Exception:
        # 官方失败就退回镜像
        data = _get_json(f"{MIRROR}/curseforge/v1/mods/search?{q}")
    out = []
    for m in data.get("data", []):
        out.append({
            "id": m.get("id"), "slug": m.get("slug"),
            "title": m.get("name"),
            "desc": (m.get("summary") or "")[:160],
            "downloads": m.get("downloadCount") or 0,
            "icon": (m.get("logo") or {}).get("thumbnailUrl") or "",
            "source": "CurseForge",
        })
    return out


def curseforge_files(mod_id, mc: str = "", loader: str = "", api_key: str = ""):
    base = f"{CF_DIRECT}/mods/{mod_id}/files" if api_key else f"{MIRROR}/curseforge/v1/mods/{mod_id}/files"
    params = {"pageSize": 12}
    if mc:
        params["gameVersion"] = mc
    ml = CF_LOADER_ID.get(loader)
    if ml:
        params["modLoaderType"] = ml
    q = urllib.parse.urlencode(params)
    hdr = {"x-api-key": api_key} if api_key else None
    try:
        data = _get_json(f"{base}?{q}", headers=hdr)
    except Exception:
        data = _get_json(f"{MIRROR}/curseforge/v1/mods/{mod_id}/files?{q}")
    out = []
    for f in data.get("data", []):
        url = f.get("downloadUrl") or ""
        fid = str(f.get("id") or "")
        if not url and len(fid) >= 5:
            # 走镜像的文件代理：/files/{前4}/{后}/文件名
            url = (f"{MIRROR}/files/{fid[:4]}/{fid[4:]}/"
                   f"{urllib.parse.quote(f.get('fileName') or 'file.jar')}")
        out.append({
            "name": f.get("fileName"),
            "url": url,
            "version": f.get("displayName"),
            "loaders": [], "mc": f.get("gameVersions", []),
            "deps": [],
        })
    return out


# ---------------- 统一入口 ----------------
def search(source: str, query: str, mc: str = "", loader: str = "",
           cf_key: str = "", limit: int = 20, project_type: str = "mod",
           categories=None, index: str = "relevance"):
    if source == "CurseForge":
        return search_curseforge(query, mc, loader, cf_key, limit)
    return search_modrinth(query, mc, loader, limit, project_type,
                           categories=categories, index=index)


def files(source: str, mod_id, mc: str = "", loader: str = "", cf_key: str = ""):
    if source == "CurseForge":
        return curseforge_files(mod_id, mc, loader, cf_key)
    return modrinth_files(mod_id, mc, loader)


def search_all(query: str, mc: str = "", loader: str = "", cf_key: str = "",
               limit: int = 20, project_type: str = "mod"):
    """两个源一起搜，合并去重后按下载量排序"""
    from concurrent.futures import ThreadPoolExecutor
    out = []

    def one(src):
        try:
            return search(src, query, mc, loader, cf_key, limit, project_type)
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=2) as ex:
        for part in ex.map(one, ["Modrinth", "CurseForge"]):
            out.extend(part or [])

    # 去重（同名只留下载量高的）
    best = {}
    for item in out:
        key = (item.get("title") or "").strip().lower()
        if not key:
            continue
        if key not in best or item.get("downloads", 0) > best[key].get("downloads", 0):
            best[key] = item
    merged = sorted(best.values(), key=lambda x: -x.get("downloads", 0))
    return merged[:limit * 2]


def projects_info(ids):
    """批量取项目信息（加载器 / 支持的游戏版本 / 下载量）：{id: {...}}"""
    out = {}
    ids = [i for i in (ids or []) if i]
    for i in range(0, len(ids), 40):
        chunk = ids[i:i + 40]
        url = (MIRROR + "/modrinth/v2/projects?ids=" +
               urllib.parse.quote(json.dumps(chunk)))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "CL-Launcher/1.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            for p in data or []:
                pid = p.get("id")
                if pid:
                    out[pid] = {
                        "title": p.get("title") or p.get("slug") or "",
                        "slug": p.get("slug") or "",
                        "loaders": p.get("loaders") or [],
                        "game_versions": p.get("game_versions") or [],
                        "downloads": p.get("downloads", 0),
                    }
        except Exception:
            continue
    return out


def versions(project_id):
    """取某个项目的全部版本（含加载器、游戏版本、文件、前置）"""
    url = MIRROR + f"/modrinth/v2/project/{project_id}/version"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CL-Launcher/1.0"})
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return []
    out = []
    for v in raw or []:
        files = v.get("files") or []
        main = None
        for f in files:
            if f.get("primary"):
                main = f
                break
        if main is None and files:
            main = files[0]
        if not main:
            continue
        deps = []
        for d in (v.get("dependencies") or []):
            if d.get("dependency_type") == "required" and d.get("project_id"):
                deps.append(d["project_id"])
        out.append({
            "version": v.get("version_number") or "",
            "mc": v.get("game_versions") or [],
            "loaders": v.get("loaders") or [],
            "date": (v.get("date_published") or "")[:10],
            "name": main.get("filename") or "",
            "url": main.get("url") or "",
            "size": main.get("size") or 0,
            "deps": deps,
        })
    out.sort(key=lambda x: x["date"], reverse=True)
    return out
