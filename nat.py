"""
NAT 相关：UPnP 端口映射 + 直连可达性检测
- 优先尝试 UPnP 开端口（家庭宽带常见，成功即可直连，延迟低、带宽大）
- 失败则退回 bore 中转（一定能连）
"""
import socket
import struct
import time
import urllib.request
import re


def _local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def discover_igd(timeout=3):
    """SSDP 搜索 UPnP 网关，返回 (location, control_url)"""
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        "HOST: 239.255.255.250:1900\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 2\r\n"
        "ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1\r\n\r\n"
    ).encode()
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        s.sendto(msg, ("239.255.255.250", 1900))
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                break
            text = data.decode("utf-8", "replace")
            m = re.search(r"LOCATION:\s*(\S+)", text, re.I)
            if m:
                return m.group(1).strip(), addr[0]
    except Exception:
        pass
    finally:
        s.close()
    return None, None


def _soap(url, service, action, args, timeout=5):
    body = (
        '<?xml version="1.0"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
        's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        f"<s:Body><u:{action} xmlns:u=\"{service}\">"
        + "".join(f"<{k}>{v}</{k}>" for k, v in args.items())
        + f"</u:{action}></s:Body></s:Envelope>"
    ).encode()
    req = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": 'text/xml; charset="utf-8"',
                 "SOAPAction": f'"{service}#{action}"'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def upnp_map(port: int, desc="CL-Launcher", timeout=5):
    """尝试 UPnP 映射端口；成功返回 (公网IP, 端口)，失败 None"""
    location, host = discover_igd()
    if not location:
        return None
    try:
        xml = urllib.request.urlopen(location, timeout=timeout).read().decode("utf-8", "replace")
    except Exception:
        return None

    # 找 WANIPConnection / WANPPPConnection 的 controlURL
    ctrl = None
    svc_type = None
    for m in re.finditer(r"<service>(.*?)</service>", xml, re.S):
        block = m.group(1)
        if "WANIPConnection" in block or "WANPPPConnection" in block:
            t = re.search(r"<serviceType>(.*?)</serviceType>", block, re.S)
            c = re.search(r"<controlURL>(.*?)</controlURL>", block, re.S)
            if t and c:
                svc_type = t.group(1).strip()
                ctrl = c.group(1).strip()
                break
    if not ctrl:
        return None
    base = re.match(r"(https?://[^/]+)", location)
    base = base.group(1) if base else location
    url = ctrl if ctrl.startswith("http") else base + (ctrl if ctrl.startswith("/") else "/" + ctrl)

    local = _local_ip()
    args = {
        "NewRemoteHost": "",
        "NewExternalPort": port,
        "NewProtocol": "TCP",
        "NewInternalPort": port,
        "NewInternalClient": local,
        "NewEnabled": 1,
        "NewPortMappingDescription": desc,
        "NewLeaseDuration": 0,
    }
    try:
        _soap(url, svc_type, "AddPortMapping", args)
    except Exception:
        return None

    # 取公网 IP
    ext_ip = ""
    try:
        r = _soap(url, svc_type, "GetExternalIPAddress", {})
        m = re.search(r"<NewExternalIPAddress>(.*?)</NewExternalIPAddress>", r, re.S)
        if m:
            ext_ip = m.group(1).strip()
    except Exception:
        pass
    if not ext_ip:
        return None
    return ext_ip, port


def unmap(port: int):
    try:
        location, _ = discover_igd()
        if not location:
            return
        xml = urllib.request.urlopen(location, timeout=4).read().decode("utf-8", "replace")
        ctrl = svc = None
        for m in re.finditer(r"<service>(.*?)</service>", xml, re.S):
            b = m.group(1)
            if "WANIPConnection" in b or "WANPPPConnection" in b:
                t = re.search(r"<serviceType>(.*?)</serviceType>", b, re.S)
                c = re.search(r"<controlURL>(.*?)</controlURL>", b, re.S)
                if t and c:
                    svc, ctrl = t.group(1).strip(), c.group(1).strip()
                    break
        if not ctrl:
            return
        base = re.match(r"(https?://[^/]+)", location)
        base = base.group(1) if base else location
        url = ctrl if ctrl.startswith("http") else base + (ctrl if ctrl.startswith("/") else "/" + ctrl)
        _soap(url, svc, "DeletePortMapping",
              {"NewRemoteHost": "", "NewExternalPort": port, "NewProtocol": "TCP"})
    except Exception:
        pass


def tcp_reachable(host: str, port: int, timeout=3) -> bool:
    """从本机尝试 TCP 连接（玩家端用来验证房主地址）"""
    try:
        s = socket.create_connection((host, port), timeout=timeout)
        s.close()
        return True
    except Exception:
        return False
