"""获取本机公网 IP 与归属地（用于讨论区显示，默认打码）"""
import json
import re
import time
import urllib.request

UA = {"User-Agent": "CL-Launcher/1.0"}
_cache = {"t": 0.0, "data": None}
_TTL = 1800   # 30 分钟缓存


def mask_ip(ip: str) -> str:
    """打码：IPv4 保留前两段，IPv6 保留前两组"""
    ip = (ip or "").strip()
    if not ip:
        return ""
    if ":" in ip:                      # IPv6
        parts = ip.split(":")
        keep = ":".join(parts[:2])
        return keep + ":*:*:*:*:*:*"
    parts = ip.split(".")
    if len(parts) == 4:
        return f"{parts[0]}.{parts[1]}.*.*"
    return ip[:6] + "***"


def lookup(force=False) -> dict:
    """返回 {ip, masked, loc, isp}；失败返回空值"""
    now = time.time()
    if not force and _cache["data"] and now - _cache["t"] < _TTL:
        return _cache["data"]

    data = {"ip": "", "masked": "", "loc": "", "isp": ""}

    # 1) myip.ipip.net（国内，带地区，最快）
    try:
        req = urllib.request.Request("https://myip.ipip.net/", headers=UA)
        with urllib.request.urlopen(req, timeout=6) as r:
            txt = r.read().decode("utf-8", "replace")
        m = re.search(r"IP：\s*([0-9a-fA-F:.]+).*?来自于：\s*(.+)$", txt)
        if m:
            data["ip"] = m.group(1).strip()
            tail = m.group(2).strip().split()
            if len(tail) >= 2:
                prov = tail[1]
                for suf in ("省", "市", "自治区", "特别行政区"):
                    prov = prov.replace(suf, "")
                data["loc"] = prov          # 只保留省份
            if len(tail) >= 4:
                data["isp"] = tail[3]
    except Exception:
        pass

    # 2) 兜底 ipinfo.io
    if not data["ip"]:
        try:
            req = urllib.request.Request("https://ipinfo.io/json", headers=UA)
            with urllib.request.urlopen(req, timeout=6) as r:
                j = json.loads(r.read().decode())
            data["ip"] = j.get("ip", "")
            reg = j.get("region") or ""
            for suf in ("省", "市", "Province", "Sheng"):
                reg = reg.replace(suf, "")
            data["loc"] = reg.strip()       # 只保留省份
            data["isp"] = (j.get("org") or "").split(" ")[-1]
        except Exception:
            pass

    data["masked"] = mask_ip(data["ip"])
    _cache["t"] = now
    _cache["data"] = data
    return data


def short_label() -> str:
    """给讨论区用的短标签，如「江苏 苏州」"""
    d = lookup()
    return d.get("loc", "")
