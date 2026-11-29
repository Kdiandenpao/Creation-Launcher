"""
多线程高速下载器
- 大文件：按 Range 分块，多线程并行写入
- 小文件：直接单线程
- 失败自动降级为单线程
"""
import os
import threading
import urllib.request
from pathlib import Path

UA = {"User-Agent": "CL-Launcher/1.0"}
CHUNK = 1024 * 1024        # 每块 1MB
MIN_MULTI = 2 * 1024 * 1024  # 大于 2MB 才分块

# 代理（形如 http://127.0.0.1:7890），由界面设置
PROXY = ""

# 下载线程数（由界面设置，默认 8）
CONNECTIONS = 8


def set_connections(n):
    global CONNECTIONS
    try:
        CONNECTIONS = max(1, min(32, int(n)))
    except Exception:
        pass
_OPENER = None


def set_proxy(proxy: str):
    """设置下载代理，空字符串表示直连"""
    global PROXY, _OPENER
    PROXY = (proxy or "").strip()
    if PROXY:
        handler = urllib.request.ProxyHandler({"http": PROXY, "https": PROXY})
        _OPENER = urllib.request.build_opener(handler)
    else:
        _OPENER = None


def _open(url, headers=None, timeout=30):
    h = dict(UA)
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    return _OPENER.open(req, timeout=timeout) if _OPENER else urllib.request.urlopen(req, timeout=timeout)


def get_size(url, timeout=20):
    """HEAD 拿大小，失败返回 0"""
    try:
        with _open(url, timeout=timeout) as r:
            return int(r.headers.get("Content-Length") or 0)
    except Exception:
        return 0


def _single(url, dest: Path, timeout=60, progress=None):
    tmp = dest.with_suffix(dest.suffix + ".part")
    done = 0
    total = 0
    with _open(url, timeout=timeout) as r:
        try:
            total = int(r.headers.get("Content-Length") or 0)
        except Exception:
            total = 0
        with open(tmp, "wb") as f:
            while True:
                b = r.read(262144)      # 256KB 大块，速度差好几倍
                if not b:
                    break
                f.write(b)
                done += len(b)
                if progress:
                    progress(done, total or done)
    if dest.exists():
        dest.unlink()
    tmp.rename(dest)
    return dest.stat().st_size


# 这些域名分块反而更慢，强制单线程
SINGLE_HOSTS = ("mcimirror.top", "forgecdn.net", "minecraft.net")


def download(url: str, dest: Path, connections=None, timeout=30, progress=None) -> int:
    connections = connections or CONNECTIONS
    try:
        import urllib.parse as _up
        host = (_up.urlparse(url).hostname or "").lower()
        if any(h in host for h in SINGLE_HOSTS):
            connections = 1
    except Exception:
        pass
    """
    下载一个文件，返回字节数
    progress(done_bytes, total_bytes) 可选
    """
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    size = 0
    accepts_ranges = False
    try:
        with _open(url, headers={"Range": "bytes=0-0"}, timeout=timeout) as r:
            accepts_ranges = (r.status == 206)
            if accepts_ranges:
                cr = r.headers.get("Content-Range") or ""
                if "/" in cr:
                    try:
                        size = int(cr.split("/")[-1])
                    except Exception:
                        size = 0
    except Exception:
        pass

    # 小文件或服务器不支持分段 → 单线程
    if not accepts_ranges or size < MIN_MULTI:
        n = _single(url, dest, timeout, progress)
        if progress:
            progress(n, n)
        return n

    parts = max(1, min(connections, size // CHUNK))
    step = size // parts + 1
    done = [0] * parts
    lock = threading.Lock()
    errors = []
    tmp = dest.with_suffix(dest.suffix + ".part")

    with open(tmp, "wb") as f:
        f.truncate(size)

    def worker(idx):
        start = idx * step
        end = min(start + step - 1, size - 1)
        if start > end:
            return
        try:
            with _open(url, headers={"Range": f"bytes={start}-{end}"}, timeout=timeout) as r:
                with open(tmp, "r+b") as f:
                    f.seek(start)
                    while True:
                        b = r.read(65536)
                        if not b:
                            break
                        f.write(b)
                        with lock:
                            done[idx] += len(b)
                            if progress:
                                progress(sum(done), size)
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(parts)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    got = os.path.getsize(tmp) if tmp.exists() else 0
    if errors or got < size * 0.98:
        # 降级：整文件重下
        try:
            tmp.unlink()
        except Exception:
            pass
        n = _single(url, dest, timeout, progress)
        if progress:
            progress(n, n)
        return n

    if dest.exists():
        dest.unlink()
    tmp.rename(dest)
    return dest.stat().st_size
