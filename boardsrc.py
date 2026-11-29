"""
讨论区（基于 ntfy.sh 免注册公共消息服务）
- 发帖：POST https://ntfy.sh/<topic>
- 读取：GET  https://ntfy.sh/<topic>/json?poll=1&since=...
- 消息保留期有限（通常 12 小时）
"""
import json
import time
import urllib.request
import uuid

TOPIC = "cl-launcher-board-2026"
BASE = "https://ntfy.sh"
UA = {"User-Agent": "CL-Launcher/1.0"}


def post(user: str, text: str, reply_to: str = "",
         verified: bool = False, uuid_short: str = "",
         ip_masked: str = "", loc: str = "",
         pc: str = "") -> bool:
    """发一条消息；reply_to 是回复的目标消息 id"""
    msg = {
        "id": uuid.uuid4().hex[:10],
        "user": (user or "匿名")[:20],
        "text": (text or "").strip()[:1000],
        "t": int(time.time()),
        "reply_to": reply_to or "",
        "v": 1 if verified else 0,
        "u": uuid_short or "",
        "ip": ip_masked or "",
        "loc": loc or "",
        "pc": pc or "",
    }
    if not msg["text"]:
        return False
    try:
        req = urllib.request.Request(
            f"{BASE}/{TOPIC}",
            data=json.dumps(msg, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={**UA, "Content-Type": "text/plain; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def fetch(since: str = "all") -> list:
    """读取消息列表（按时间升序）"""
    out = []
    try:
        url = f"{BASE}/{TOPIC}/json?poll=1&since={since}"
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8", errors="replace")
        for line in raw.strip().split("\n"):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            if ev.get("event") != "message":
                continue
            body = ev.get("message") or ""
            try:
                m = json.loads(body)
                m.setdefault("id", ev.get("id", ""))
                out.append(m)
            except Exception:
                continue
    except Exception:
        pass
    out.sort(key=lambda m: m.get("t", 0))
    return out


# ---------------- 更新通道 ----------------
UPDATE_TOPIC = "cl-launcher-update-2026"


def publish_update(version: str, url: str, notes: str, force: bool = False) -> bool:
    """发布新版本通知（开发者用）"""
    payload = {"version": version, "url": url, "notes": notes, "force": bool(force),
               "t": int(time.time())}
    try:
        req = urllib.request.Request(
            f"{BASE}/{UPDATE_TOPIC}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={**UA, "Content-Type": "text/plain; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def latest_update():
    """读取最新一条更新通知"""
    try:
        req = urllib.request.Request(
            f"{BASE}/{UPDATE_TOPIC}/json?poll=1&since=all", headers=UA)
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read().decode("utf-8", errors="replace")
        best = None
        for line in raw.strip().split("\n"):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                if ev.get("event") != "message":
                    continue
                d = json.loads(ev.get("message") or "{}")
                if d.get("version") and (best is None or d.get("t", 0) >= best.get("t", 0)):
                    best = d
            except Exception:
                continue
        return best
    except Exception:
        return None


def post_pin(msg_id: str, pinned: bool = True, user: str = "") -> bool:
    """作者置顶/取消置顶某条讨论"""
    payload = {"pin": msg_id, "on": 1 if pinned else 0,
               "user": (user or "作者")[:20], "t": int(time.time())}
    try:
        req = urllib.request.Request(
            f"{BASE}/{TOPIC}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={**UA, "Content-Type": "text/plain; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False


def post_del(msg_id: str, user: str = "") -> bool:
    """标记删除某条消息（3 分钟内自己的才允许）"""
    payload = {"del": msg_id, "user": (user or "")[:20], "t": int(time.time())}
    try:
        req = urllib.request.Request(
            f"{BASE}/{TOPIC}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={**UA, "Content-Type": "text/plain; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status == 200
    except Exception:
        return False
