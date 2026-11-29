"""
Minecraft 基岩版（Windows 商店版）工具
- 检测是否安装、读取已装版本
- 查询微软商店上的最新更新日期/大小
- 启动（minecraft://）、打开商店安装/更新页

说明：微软没有提供"直接下载基岩版客户端"的公开接口，
客户端只能通过微软商店（MSIX/UWP）安装与更新，
所以这里做的是"检测 + 一键跳转安装/更新 + 启动"。
"""
import json
import os
import re
import subprocess
import time
import urllib.request

PRODUCT_ID = "9NBLGGH2JHXJ"          # Minecraft for Windows
PKG_NAME = "Microsoft.MinecraftUWP"   # Appx 包名
STORE_API = ("https://storeedgefd.dsx.mp.microsoft.com/v9.0/products/"
             f"{PRODUCT_ID}?market=CN&locale=zh-CN&deviceFamily=Windows.Desktop")
UA = {"User-Agent": "Mozilla/5.0"}
_SI = None


def _no_window():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def installed_version():
    """返回已安装版本号，例如 '1.26.6501.0'；没装返回 None"""
    ps = (f"Get-AppxPackage -Name {PKG_NAME} | "
          "Select-Object -First 1 -ExpandProperty Version")
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=25,
            creationflags=_no_window())
        v = (out.stdout or "").strip().splitlines()
        return v[0].strip() if v and v[0].strip() else None
    except Exception:
        return None


def install_location():
    ps = (f"Get-AppxPackage -Name {PKG_NAME} | "
          "Select-Object -First 1 -ExpandProperty InstallLocation")
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=25,
            creationflags=_no_window())
        loc = (out.stdout or "").strip().splitlines()
        return loc[0].strip() if loc and loc[0].strip() else None
    except Exception:
        return None


def store_info(timeout=15):
    """查微软商店的最近更新日期与体积：{'updated': '2026-11-25', 'size_mb': 1990.5}"""
    try:
        req = urllib.request.Request(STORE_API, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
        p = data.get("Payload") or {}
        upd = (p.get("LastUpdateDateUtc") or "")[:10]
        size = p.get("ApproximateSizeInBytes") or 0
        return {"updated": upd, "size_mb": round(size / 1048576, 1)}
    except Exception:
        return {}


def launch():
    """启动基岩版；返回 (ok, 说明)"""
    try:
        os.startfile("minecraft://")
        return True, "已调用 minecraft:// 启动"
    except Exception as e:
        return False, str(e)


def open_store(updates=False):
    """打开商店：安装页 或 更新页"""
    uri = ("ms-windows-store://downloadsandupdates" if updates
           else f"ms-windows-store://pdp/?productid={PRODUCT_ID}")
    try:
        os.startfile(uri)
        return True
    except Exception:
        return False


def check(log=print):
    """
    检查基岩版状态，供启动时调用。
    返回 dict: installed / version / store_updated / needs_attention / message
    """
    ver = installed_version()
    info = store_info()
    res = {
        "installed": bool(ver),
        "version": ver or "",
        "store_updated": info.get("updated", ""),
        "size_mb": info.get("size_mb", 0),
        "needs_attention": False,
        "message": "",
    }
    if not ver:
        res["needs_attention"] = True
        res["message"] = "未安装基岩版（点「启动基岩版」会自动打开商店）"
        log(res["message"])
        return res

    res["message"] = f"基岩版已安装 {ver}"
    if info.get("updated"):
        res["message"] += f"（商店最近更新 {info['updated']}）"
    log(res["message"])
    return res
