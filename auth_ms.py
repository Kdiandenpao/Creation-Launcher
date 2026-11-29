from pathlib import Path
"""
微软正版登录 —— Live 设备码流程（和 PCL 一样）
1. 请求设备码 → 显示 8 位码 + 自动复制
2. 用户去 login.live.com/oauth20_remoteconnect.srf 输入
3. 轮询拿 token → Xbox → XSTS → Minecraft
"""
import json
import time
import urllib.parse
import urllib.request
import urllib.error

CLIENT_ID = "00000000402b5328"
SCOPE = "XboxLive.signin offline_access"
CONNECT = "https://login.live.com/oauth20_connect.srf"
TOKEN = "https://login.live.com/oauth20_token.srf"
REMOTE = "https://login.live.com/oauth20_remoteconnect.srf"
TIMEOUT = 30


def _form_post(url: str, data: dict):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return json.loads(e.read().decode(errors="replace"))


def _json_post(url: str, data: dict):
    req = urllib.request.Request(url, data=json.dumps(data).encode(), method="POST",
                                 headers={"Content-Type": "application/json",
                                          "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")


def _get(url: str, token: str):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")


# ---------------- 设备码 ----------------
def request_code():
    """返回 {user_code, device_code, verification_uri, interval, expires_in}"""
    r = _form_post(CONNECT, {
        "client_id": CLIENT_ID,
        "scope": SCOPE,
        "response_type": "device_code",
    })
    if "device_code" not in r:
        raise RuntimeError(f"获取设备码失败: {r}")
    return r


def poll(code: dict, log=print):
    """轮询直到用户完成授权"""
    interval = int(code.get("interval", 5))
    deadline = time.time() + int(code.get("expires_in", 900))
    while time.time() < deadline:
        time.sleep(interval)
        r = _form_post(TOKEN, {
            "client_id": CLIENT_ID,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "device_code": code["device_code"],
        })
        if "access_token" in r:
            return r
        err = r.get("error", "")
        if err == "authorization_pending":
            log("  等待确认…")
            continue
        if err == "slow_down":
            interval += 5
            continue
        if err in ("expired_token", "code_expired"):
            raise RuntimeError("登录码已过期，请重新点登录")
        if err == "authorization_declined":
            raise RuntimeError("你拒绝了授权")
        raise RuntimeError(f"登录失败: {r}")
    raise RuntimeError("登录超时")


# ---------------- Xbox / Minecraft ----------------
def xbox_live(ms_token: str):
    r = _json_post("https://user.auth.xboxlive.com/user/authenticate", {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com",
                       "RpsTicket": f"d={ms_token}"},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"})
    return r["Token"], r["DisplayClaims"]["xui"][0]["uhs"]


def xsts(xbl: str):
    r = _json_post("https://xsts.auth.xboxlive.com/xsts/authorize", {
        "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl]},
        "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"})
    return r["Token"], r["DisplayClaims"]["xui"][0]["uhs"]


def minecraft(xsts_token: str, uhs: str):
    r = _json_post("https://api.minecraftservices.com/authentication/login_with_xbox",
                   {"identityToken": f"XBL3.0 x={uhs};{xsts_token}"})
    return r["access_token"], r.get("expires_in", 86400)


def profile(mc_token: str):
    r = _get("https://api.minecraftservices.com/minecraft/profile", mc_token)
    if "id" not in r:
        raise RuntimeError("这个账号没有 Minecraft Java 版")
    return r["id"], r["name"]


def finish(ms_token: str, refresh: str = "", log=print) -> dict:
    log("  → Xbox Live…")
    xbl, u1 = xbox_live(ms_token)
    log("  → XSTS…")
    xs, uhs = xsts(xbl)
    log("  → Minecraft 登录…")
    mc, exp = minecraft(xs, uhs)
    log("  → 玩家资料…")
    uid, name = profile(mc)
    return {"uuid": uid, "name": name, "access_token": mc,
            "ms_refresh": refresh, "expires_at": int(time.time()) + exp,
            "type": "msa"}


def login(log=print, on_code=None, open_url=None):
    """完整登录，on_code(user_code, uri) 用于 UI 回调"""
    code = request_code()
    if on_code:
        on_code(code["user_code"], code.get("verification_uri", REMOTE))
    else:
        log(f"登录码：{code['user_code']}")
        log(f"打开：{code.get('verification_uri', REMOTE)}")
    if open_url:
        try:
            open_url(code.get("verification_uri", REMOTE))
        except Exception:
            pass
    tok = poll(code, log)
    return finish(tok["access_token"], tok.get("refresh_token", ""), log)


if __name__ == "__main__":
    info = login()
    print(json.dumps(info, ensure_ascii=False, indent=2))

# ---------------- 浏览器跳转流程（WebView2 用） ----------------
def build_url() -> str:
    return ("https://login.live.com/oauth20_authorize.srf"
            "?client_id=00000000402b5328"
            "&response_type=token"
            "&scope=XboxLive.signin+offline_access"
            "&redirect_uri=https%3A%2F%2Flogin.live.com%2Foauth20_desktop.srf"
            "&prompt=select_account")


def parse_callback(url: str) -> dict:
    """从跳转地址解析 token"""
    if "#" not in url:
        raise ValueError("地址里没有 #，没拿到 token")
    frag = url.split("#", 1)[1]
    data = dict(urllib.parse.parse_qsl(frag))
    if "access_token" not in data:
        err = data.get("error_description") or data.get("error") or "未知错误"
        raise ValueError(f"授权失败：{err}")
    return data
# ---------------- 皮肤 / 披风 ----------------
def get_profile_full(mc_token: str) -> dict:
    """拿完整资料（含 skins / capes）"""
    return _get("https://api.minecraftservices.com/minecraft/profile", mc_token)


def upload_skin(mc_token: str, png_path: Path, variant: str = "classic") -> bool:
    """
    上传皮肤到 Mojang 账号
    variant: classic（经典 4px 手臂） / slim（纤细 3px 手臂）
    """
    import uuid as _uuid
    png_path = Path(png_path)
    data = png_path.read_bytes()
    boundary = "----CL" + _uuid.uuid4().hex

    def part(name, value):
        return (f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n").encode()

    body = b""
    body += part("variant", variant)
    body += (f"--{boundary}\r\n"
             f'Content-Disposition: form-data; name="file"; filename="skin.png"\r\n'
             f"Content-Type: image/png\r\n\r\n").encode()
    body += data + b"\r\n"
    body += f"--{boundary}--\r\n".encode()

    req = urllib.request.Request(
        "https://api.minecraftservices.com/minecraft/profile/skins",
        data=body, method="POST",
        headers={
            "Authorization": f"Bearer {mc_token}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:300]
        raise RuntimeError(f"HTTP {e.code}: {msg}")


def reset_skin(mc_token: str) -> bool:
    """恢复默认皮肤"""
    req = urllib.request.Request(
        "https://api.minecraftservices.com/minecraft/profile/skins/active",
        method="DELETE",
        headers={"Authorization": f"Bearer {mc_token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")


def download_image(url: str, dest: Path) -> bool:
    """下载皮肤/披风图片（独立请求，不带 token）"""
    import urllib.request as _u
    try:
        if url.startswith("http://"):
            url = "https://" + url[7:]
        req = _u.Request(url, headers={"User-Agent": "CL-Launcher/1.0"})
        with _u.urlopen(req, timeout=30) as r:
            data = r.read()
        if not data:
            return False
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(data)
        return True
    except Exception as e:
        print("下载图片失败:", e)
        return False
