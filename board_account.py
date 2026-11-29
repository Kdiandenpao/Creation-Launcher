"""
讨论区账号：账号名 + 密码（无短信验证，简易身份）
- 注册：账号名永久锁定，密码哈希存储
- 登录：账号名 + 密码
- 未登录 = 匿名发言
"""
import hashlib
import json
import apppaths
import re
import time
import urllib.request

TOPIC_IDS = "cl-launcher-ids-2026"
BASE = "https://ntfy.sh"
UA = {"User-Agent": "CL-Launcher/1.0"}


def _hash(text: str) -> str:
    return hashlib.sha256(("CL-ID-" + (text or "").strip()).encode()).hexdigest()[:24]


def check_name(name: str):
    name = (name or "").strip()
    if len(name) < 2:
        return False, "账号名至少 2 个字符"
    if len(name) > 16:
        return False, "账号名最多 16 个字符"
    if not re.fullmatch(r"[\u4e00-\u9fa5A-Za-z0-9_]+", name):
        return False, "只能用中文、字母、数字、下划线"
    return True, ""


def check_password(pwd: str):
    pwd = (pwd or "").strip()
    if len(pwd) < 4:
        return False, "密码至少 4 位"
    if len(pwd) > 32:
        return False, "密码最多 32 位"
    return True, ""


def _post(topic: str, payload: dict) -> bool:
    try:
        req = urllib.request.Request(
            f"{BASE}/{topic}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={**UA, "Content-Type": "text/plain; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def _fetch_json(topic: str) -> list:
    out = []
    try:
        req = urllib.request.Request(f"{BASE}/{topic}/json?poll=1&since=all", headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8", errors="replace")
        for line in raw.strip().split("\n"):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                if ev.get("event") == "message":
                    out.append(json.loads(ev.get("message") or "{}"))
            except Exception:
                continue
    except Exception:
        pass
    return out


def _local_file():
    from pathlib import Path
    return apppaths.app_dir() / "board_ids.json"


def _load_local() -> list:
    try:
        p = _local_file()
        if not p.exists():
            return []
        data = json.loads(p.read_text(encoding="utf-8"))
        out = []
        for item in data:
            if isinstance(item, str):
                out.append({"name": item, "ph": ""})
            elif isinstance(item, dict):
                out.append(item)
        return out
    except Exception:
        return []


def _save_local(name: str, pwd_hash: str):
    try:
        data = _load_local()
        if not any(d.get("name") == name for d in data):
            data.append({"name": name, "ph": pwd_hash})
        _local_file().write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    except Exception:
        pass


def list_taken() -> set:
    taken = set()
    for rec in _load_local():
        n = (rec.get("name") or "").strip().lower()
        if n:
            taken.add(n)
    for m in _fetch_json(TOPIC_IDS):
        n = (m.get("name") or "").strip().lower()
        if n:
            taken.add(n)
    return taken


def is_taken(name: str) -> bool:
    return (name or "").strip().lower() in list_taken()


def register(name: str, password: str) -> tuple:
    ok, msg = check_name(name)
    if not ok:
        return False, msg
    ok, msg = check_password(password)
    if not ok:
        return False, msg
    if is_taken(name):
        return False, f"账号名「{name}」已被占用，换一个"
    ph = _hash(password)
    if not _post(TOPIC_IDS, {"name": name, "ph": ph,
                             "t": int(time.time()), "what": "register"}):
        return False, "注册失败：网络不通"
    _save_local(name, ph)
    return True, f"注册成功，账号「{name}」已锁定"


def login(name: str, password: str) -> tuple:
    """账号名 + 密码登录；返回 (成功, 账号名或错误)"""
    ok, msg = check_name(name)
    if not ok:
        return False, msg
    ok, msg = check_password(password)
    if not ok:
        return False, msg
    ph = _hash(password)
    for rec in _load_local():
        if (rec.get("name") or "").lower() == name.lower():
            if rec.get("ph") == ph:
                return True, rec.get("name", name)
            return False, "密码不对"
    for m in _fetch_json(TOPIC_IDS):
        if (m.get("name") or "").lower() == name.lower():
            if m.get("ph") == ph:
                return True, m.get("name", name)
            return False, "密码不对"
    return False, f"没有找到账号「{name}」，先注册"
