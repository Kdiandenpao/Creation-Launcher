"""
第三方登录（Yggdrasil 协议）
支持：LittleSkin、Blessing Skin 系列、任意兼容 Yggdrasil 的服务器
"""
import json
import uuid
import urllib.request
import urllib.error

UA = {"User-Agent": "CL-Launcher/1.0", "Content-Type": "application/json"}

PRESETS = {
    "LittleSkin": "https://littleskin.cn/api/yggdrasil",
    "Blessing Skin": "https://skin.example.com/api/yggdrasil",
}

DEFAULT_API = PRESETS["LittleSkin"]


def _post(url, payload, timeout=15):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers=UA, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def authenticate(api: str, username: str, password: str) -> dict:
    """登录，返回 {accessToken, clientToken, name, uuid, api}"""
    api = (api or DEFAULT_API).strip().rstrip("/")
    client_token = uuid.uuid4().hex
    data = _post(f"{api}/authserver/authenticate", {
        "username": username, "password": password,
        "clientToken": client_token, "agent": {"name": "Minecraft", "version": 1},
    })
    prof = data.get("selectedProfile") or {}
    if not prof:
        raise RuntimeError("该账号没有 Minecraft 角色")
    return {
        "mode": "3rd",
        "api": api,
        "access_token": data.get("accessToken", ""),
        "client_token": data.get("clientToken", client_token),
        "name": prof.get("name", username),
        "uuid": prof.get("id", ""),
        "server_name": _server_name(api),
    }


def _server_name(api: str) -> str:
    for k, v in PRESETS.items():
        if v.rstrip("/") == api.rstrip("/"):
            return k
    try:
        host = api.split("//")[1].split("/")[0]
        return host
    except Exception:
        return api


def refresh(acc: dict) -> dict:
    """用 accessToken 续期"""
    api = (acc.get("api") or DEFAULT_API).rstrip("/")
    data = _post(f"{api}/authserver/refresh", {
        "accessToken": acc.get("access_token", ""),
        "clientToken": acc.get("client_token", ""),
    })
    prof = data.get("selectedProfile") or {}
    acc = dict(acc)
    acc["access_token"] = data.get("accessToken", acc.get("access_token"))
    if prof:
        acc["name"] = prof.get("name", acc.get("name"))
        acc["uuid"] = prof.get("id", acc.get("uuid"))
    return acc


def validate(acc: dict) -> bool:
    api = (acc.get("api") or DEFAULT_API).rstrip("/")
    try:
        _post(f"{api}/authserver/validate", {
            "accessToken": acc.get("access_token", ""),
            "clientToken": acc.get("client_token", ""),
        })
        return True
    except Exception:
        return False


def parse_drop_file(path: str) -> dict | None:
    """
    解析拖进来的文件：
    - JSON：{api, username/email, password} 或 {api, accessToken, name, uuid}
    - 纯文本：第一行 API 地址（可选第二行 邮箱 第三行 密码）
    """
    from pathlib import Path
    p = Path(path)
    if not p.exists() or p.stat().st_size > 256 * 1024:
        return None
    txt = p.read_text(encoding="utf-8", errors="replace").strip()
    if not txt:
        return None

    if txt.startswith("{"):
        try:
            j = json.loads(txt)
        except Exception:
            return None
        out = {"api": j.get("api") or j.get("apiRoot") or DEFAULT_API}
        if j.get("accessToken") or j.get("access_token"):
            out["access_token"] = j.get("accessToken") or j.get("access_token")
            out["client_token"] = j.get("clientToken") or j.get("client_token") or ""
            out["name"] = j.get("name") or j.get("username") or ""
            out["uuid"] = j.get("uuid") or j.get("id") or ""
            out["mode"] = "3rd-token"
        else:
            out["username"] = j.get("username") or j.get("email") or ""
            out["password"] = j.get("password") or ""
            out["mode"] = "3rd"
        return out if (out.get("username") and out.get("password")) or out.get("access_token") else None

    lines = [x.strip() for x in txt.splitlines() if x.strip()]
    out = {"api": DEFAULT_API, "mode": "3rd"}
    if lines and ("http://" in lines[0] or "https://" in lines[0]):
        out["api"] = lines[0].rstrip("/")
        lines = lines[1:]
    if len(lines) >= 2:
        out["username"], out["password"] = lines[0], lines[1]
        return out
    return None
