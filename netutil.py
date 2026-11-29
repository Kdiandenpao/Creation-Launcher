"""网络连通性检测（快速、带缓存）"""
import socket
import time

_cache = {"t": 0.0, "v": None}
_CACHE_SEC = 5


def online(timeout=1.5) -> bool:
    """快速判断是否有网（1.5 秒内出结果，结果缓存 5 秒）"""
    now = time.time()
    if _cache["v"] is not None and now - _cache["t"] < _CACHE_SEC:
        return _cache["v"]

    ok = False
    # 优先 DNS（53 端口基本都放行），再试 HTTPS
    for host, port in (("223.5.5.5", 53), ("119.29.29.29", 53),
                       ("ntfy.sh", 443), ("api.minecraftservices.com", 443)):
        try:
            s = socket.create_connection((host, port), timeout=timeout)
            s.close()
            ok = True
            break
        except Exception:
            continue
    _cache["t"] = now
    _cache["v"] = ok
    return ok


def offline_message() -> str:
    return "请检查你的网络连接（当前处于离线状态）"
