"""
机器指纹：用来绑定"这台笔记本"
组合：主板 UUID + 系统盘序列号 + 计算机名 + CPU ID
换电脑后指纹会变，可用管理员密码重新绑定（自动切换）
"""
import hashlib
import subprocess


def _run(cmd, timeout=8) -> str:
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, encoding="gbk", errors="replace",
            timeout=timeout,
            creationflags=(0x08000000 if __import__("sys").platform == "win32" else 0))
        return (out.stdout or "").strip()
    except Exception:
        return ""


def raw_parts() -> dict:
    """采集原始硬件信息"""
    parts = {}
    # 主板/整机 UUID
    try:
        out = _run(["wmic", "csproduct", "get", "uuid"])
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        parts["uuid"] = lines[1] if len(lines) > 1 else ""
    except Exception:
        parts["uuid"] = ""
    # 系统盘序列号
    try:
        out = _run(["cmd", "/c", "vol", "C:"])
        for line in out.splitlines():
            if "Serial Number" in line or "序列号" in line:
                parts["disk"] = line.split()[-1]
                break
        parts.setdefault("disk", "")
    except Exception:
        parts["disk"] = ""
    # 计算机名
    try:
        out = _run(["hostname"])
        parts["host"] = out.splitlines()[0] if out else ""
    except Exception:
        parts["host"] = ""
    # CPU ID
    try:
        out = _run(["wmic", "cpu", "get", "ProcessorId"])
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        parts["cpu"] = lines[1] if len(lines) > 1 else ""
    except Exception:
        parts["cpu"] = ""
    return parts


def fingerprint() -> str:
    """机器指纹（短哈希）"""
    p = raw_parts()
    blob = "|".join([p.get("uuid", ""), p.get("disk", ""),
                     p.get("host", ""), p.get("cpu", "")])
    return hashlib.sha256(blob.encode()).hexdigest()[:24]


def short(fp: str) -> str:
    """显示用：前 8 位"""
    return (fp or "")[:8].upper()
