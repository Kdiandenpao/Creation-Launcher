"""
房间系统：房主开房间 → 得到 6 位房间号
别人输入房间号 → 拿到公网地址 → 直接连
底层用 ntfy 公共频道做"房间登记簿"（零注册）
"""
import json
import random
import string
import time
import urllib.request

TOPIC = "cl-launcher-rooms-2026"
BASE = "https://ntfy.sh"
UA = {"User-Agent": "CL-Launcher/1.0"}


def _post(payload: dict) -> bool:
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


def _fetch() -> list:
    out = []
    try:
        req = urllib.request.Request(f"{BASE}/{TOPIC}/json?poll=1&since=30m", headers=UA)
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read().decode("utf-8", errors="replace")
        for line in raw.strip().split("\n"):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
                if ev.get("event") != "message":
                    continue
                d = json.loads(ev.get("message") or "{}")
                if d.get("code"):
                    out.append(d)
            except Exception:
                continue
    except Exception:
        pass
    return out


def new_code() -> str:
    """生成 6 位房间号（避免易混淆字符）"""
    pool = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(random.choice(pool) for _ in range(6))


def publish(code: str, addr: str, port: int, host: str, note: str = "",
            direct: str = "") -> bool:
    """登记房间（房主定时调用维持存活）
    addr   = 中转地址（bore.pub:端口，一定能连）
    direct = 直连地址（公网IP:端口，能连就更快）
    """
    return _post({
        "code": code.upper(), "addr": addr, "direct": direct or "", "port": port,
        "host": host or "房主", "note": note,
        "t": int(time.time()), "what": "room",
    })


def lookup(code: str, retries: int = 3):
    """按房间号查地址；返回最近一条（10 分钟内）——带重试，防止刚发布读不到"""
    code = (code or "").strip().upper()
    if not code:
        return None
    for attempt in range(max(1, retries)):
        now = time.time()
        best = None
        for d in _fetch():
            if str(d.get("code", "")).upper() != code:
                continue
            if now - int(d.get("t", 0)) > 600:   # 10 分钟过期
                continue
            if best is None or d.get("t", 0) >= best.get("t", 0):
                best = d
        if best:
            return best
        if attempt < retries - 1:
            time.sleep(1.5)
    return None


def close(code: str, host: str = "") -> bool:
    """关闭房间（发一条关闭标记）"""
    return _post({"code": (code or "").upper(), "closed": 1,
                  "host": host, "t": int(time.time()), "what": "close"})
