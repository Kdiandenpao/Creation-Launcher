"""
MCL — 一个最小可用的 Minecraft Java 版启动器（第一版）
功能：离线登录 + 启动已有版本
作者：和 AI 一起写的
"""

import hashlib
import json
import apppaths
import os
import re
import shutil
import subprocess
import time
import sys
import uuid
import zipfile
from pathlib import Path

# ============ 配置 ============
MC_DIR = Path(r"D:\PCL\PCL 正式版 2.13.0.1\.minecraft")
JAVA = Path(r"C:\Users\52027\AppData\Roaming\.minecraft\runtime\java-runtime-delta\bin\java.exe")

# ---------------- 自动选择 Java ----------------
_RUNTIME_ROOTS = [
    Path.home() / "AppData" / "Roaming" / ".minecraft" / "runtime",
    Path.home() / "AppData" / "Local" / "Programs" / "Python" / "Python312" / ".." / ".." / "..",
]



# ---------------- 自动设置简体中文 ----------------
def ensure_chinese(game_dir: Path):
    """把 options.txt 的 lang 写成 zh_cn（保留其它设置）"""
    try:
        game_dir = Path(game_dir)
        game_dir.mkdir(parents=True, exist_ok=True)
        opt = game_dir / "options.txt"
        lines = []
        if opt.exists():
            lines = opt.read_text(encoding="utf-8", errors="replace").splitlines()

        found = False
        for i, ln in enumerate(lines):
            if ln.startswith("lang:"):
                lines[i] = "lang:zh_cn"
                found = True
                break
        if not found:
            lines.append("lang:zh_cn")

        opt.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True
    except Exception:
        return False


def _runtime_major(p: Path) -> int:
    """读 runtime 的 release 文件判断主版本"""
    try:
        rel = p / "release"
        if rel.exists():
            for line in rel.read_text(errors="replace").splitlines():
                if line.startswith("JAVA_VERSION="):
                    v = line.split("=", 1)[1].strip().strip('"')
                    return int(v.split(".")[0]) if v.split(".")[0].isdigit() else 0
    except Exception:
        pass
    return 0


def _java_major(java: Path) -> int:
    """跑一次 java -version 拿主版本"""
    try:
        import subprocess as _sp
        r = _sp.run([str(java), "-version"], capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=6,
                    creationflags=(0x08000000 if __import__("sys").platform == "win32" else 0))
        txt = (r.stderr or "") + (r.stdout or "")
        import re
        m = re.search(r'version "(\d+)(?:\.(\d+))?', txt)
        if m:
            major = int(m.group(1))
            if major == 1 and m.group(2):
                return int(m.group(2))
            return major
    except Exception:
        pass
    return 0


# ============================================================
# Java 扫描思路参考自 PCL（Plain Craft Launcher，作者：龙腾猫跃）
# 上游：https://github.com/Meloong-Git/PCL
# 依据其《合理使用指南》属「轻度使用」：
#   · 仅参考极小部分思路，未复制代码
#   · 已署名，且本项目与 PCL 无任何官方关联
# 如上游指南变更，删除本函数即可回退到原有扫描逻辑。
# ============================================================
def _pcl_style_java_scan():
    """借鉴 PCL 的扫描思路：注册表 + 常见安装目录"""
    cands = []
    try:
        import winreg
        roots = [r"SOFTWARE\JavaSoft\Java Runtime Environment",
                 r"SOFTWARE\JavaSoft\Java Development Kit",
                 r"SOFTWARE\JavaSoft\JRE",
                 r"SOFTWARE\JavaSoft\JDK",
                 r"SOFTWARE\WOW6432Node\JavaSoft\Java Runtime Environment",
                 r"SOFTWARE\WOW6432Node\JavaSoft\Java Development Kit"]
        for r in roots:
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r) as k:
                    n = winreg.QueryInfoKey(k)[0]
                    for i in range(n):
                        home = winreg.QueryValueEx(
                            winreg.OpenKey(k, winreg.EnumKey(k, i)), "JavaHome")[0]
                        cands.append(Path(home) / "bin" / "java.exe")
            except Exception:
                pass
    except Exception:
        pass
    bases = [Path(r"C:\Program Files\Java"), Path(r"C:\Program Files (x86)\Java"),
             Path(r"C:\Program Files\Eclipse Adoptium"), Path(r"C:\Program Files\Microsoft"),
             Path(r"C:\Program Files\Amazon Corretto"), Path(r"C:\Program Files\Zulu"),
             Path(r"C:\Program Files\BellSoft"), Path(r"C:\Program Files\Semeru")]
    for b in bases:
        try:
            for d in b.glob("*"):
                for sub in ("bin/java.exe", "bin/javaw.exe", "jre/bin/java.exe"):
                    f = d / sub
                    if f.exists():
                        cands.append(f)
        except Exception:
            pass
    return cands


def available_javas() -> list:
    """列出所有能找到的 java 可执行文件 [(major, path)]"""
    out = []
    roots = list(_RUNTIME_ROOTS)
    try:
        roots.insert(0, MC_DIR / "runtime")
    except Exception:
        pass
    for root in roots:
        try:
            if not root.exists():
                continue
            for d in root.iterdir():
                exe = d / "bin" / "java.exe"
                if exe.exists():
                    major = _runtime_major(d) or _java_major(exe)
                    out.append((major, exe))
        except Exception:
            pass
    # PCL 风格扫描（注册表 + 常见目录）
    for exe in _pcl_style_java_scan():
        try:
            if exe.exists():
                out.append((_java_major(exe), exe))
        except Exception:
            pass
    # 系统 Java
    import shutil as _sh
    sys_java = _sh.which("java")
    if sys_java:
        out.append((_java_major(Path(sys_java)), Path(sys_java)))
    # 当前配置的
    try:
        if Path(JAVA).exists():
            out.append((_java_major(Path(JAVA)), Path(JAVA)))
    except Exception:
        pass
    # 去重
    seen = set()
    uniq = []
    for major, p in out:
        key = str(p).lower()
        if key not in seen:
            seen.add(key)
            uniq.append((major, p))
    return uniq


def resolve_java(required: int = 0) -> Path:
    """按需要的主版本挑 Java；找不到合适的就抛清楚的中文错误"""
    javas = available_javas()
    if not javas:
        raise RuntimeError("没有找到任何 Java，请先安装 Java 或让启动器下载")
    if required:
        ok = [(m, p) for m, p in javas if m >= required]
        if ok:
            # 优先精确匹配，其次最小的满足版本
            ok.sort(key=lambda x: (abs(x[0] - required), x[0]))
            return ok[0][1]
        have = ", ".join(f"Java {m}" for m, _ in javas)
        raise RuntimeError(
            f"这个版本需要 Java {required}，但本机只有：{have}。\n\n"
            f"解决办法：\n"
            f"  1. 用 PCL 打开该版本，它会自动下载对应 Java\n"
            f"  2. 或者换一个低版本游戏（1.20.1 用 Java 17/21 就行）")
    # 没要求：挑一个够新的，优先 21
    javas.sort(key=lambda x: -x[0])
    for m, p in javas:
        if m >= 17:
            return p
    return javas[0][1]

VERSION = "1.20.1-Music"          # 版本目录名
PLAYER = "Player"                  # 离线玩家名
MEMORY_MB = 2048                   # 分配内存（8G 机器别超过 2048）

# 日志目录（和启动器放一起）
LOG_DIR = Path(__file__).with_name("logs")
CRASH_DIR = Path(__file__).with_name("crashes")

# .minecraft 的标准子目录
# 账号分开存：微软一个文件、第三方一个文件，互不覆盖
ACCOUNT_DIR = apppaths.app_dir()
ACCOUNT_PATHS = {
    "msa": ACCOUNT_DIR / "account_msa.json",
    "3rd": ACCOUNT_DIR / "account_3rd.json",
}
ACCOUNT_PATH = ACCOUNT_PATHS["msa"]      # 兼容旧代码引用
MODE = "offline"          # offline / msa / 3rd
ISOLATION = "all"          # all / moddable / snapshot / both / off


def _migrate_legacy():
    """把老的 account.json 迁移到新的分文件结构"""
    legacy = ACCOUNT_DIR / "account.json"
    if not legacy.exists():
        return
    try:
        d = json.loads(legacy.read_text(encoding="utf-8"))
    except Exception:
        return
    key = "3rd" if d.get("mode") == "3rd" else "msa"
    target = ACCOUNT_PATHS[key]
    if not target.exists():
        try:
            target.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
            # 迁移成功就把旧文件改名，避免"删了又被迁移回来"
            legacy.rename(ACCOUNT_DIR / "account.json.migrated")
        except Exception:
            pass


def load_account(mode=None):
    """按模式读取账号（msa / 3rd）。没有或损坏返回 None"""
    mode = mode or MODE
    p = ACCOUNT_PATHS.get(mode)
    if not p:
        return None
    if not p.exists():
        _migrate_legacy()
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_account(acc):
    """保存账号到对应文件（msa / 3rd 分开）"""
    if not acc:
        return False
    key = "3rd" if acc.get("mode") == "3rd" else "msa"
    try:
        ACCOUNT_PATHS[key].write_text(
            json.dumps(acc, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception:
        return False


def account_valid(acc) -> bool:
    """token 是否还可用（留 5 分钟余量）"""
    if not acc or not acc.get("access_token"):
        return False
    return acc.get("expires_at", 0) > time.time() + 300

MC_SUBDIRS = ["versions", "libraries", "assets", "mods", "resourcepacks", "shaderpacks", "saves", "config", "logs"]


def create_mc_structure(base: Path, log=print) -> bool:
    """创建 .minecraft 标准目录结构。返回 True 表示新建成功"""
    base = Path(base)
    existed = base.exists()
    try:
        base.mkdir(parents=True, exist_ok=True)
        for sub in MC_SUBDIRS:
            (base / sub).mkdir(exist_ok=True)
        if existed:
            log(f"目录已存在，已补全缺失子目录: {base}")
        else:
            log(f"✅ 已创建 .minecraft 结构: {base}")
        return True
    except Exception as e:
        log(f"❌ 创建失败: {e}")
        return False


# ============ 版本隔离 ============
ISOLATION_MODES = {
    "all": "隔离所有版本（默认）",
    "moddable": "只隔离可装模组的版本",
    "snapshot": "只隔离非正式版",
    "both": "隔离可装模组 + 非正式版",
    "off": "关闭隔离（全部共用）",
}

MODDABLE_KEYS = ("fabric", "forge", "quilt", "neoforge", "optifine")


def _read_vjson(vdir: Path):
    p = vdir / f"{vdir.name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def is_moddable_version(vdir: Path) -> bool:
    """装了加载器 → 可以装模组"""
    name = vdir.name.lower()
    if any(k in name for k in MODDABLE_KEYS):
        return True
    j = _read_vjson(vdir)
    if j:
        mc = (j.get("mainClass") or "").lower()
        if any(k in mc for k in MODDABLE_KEYS):
            return True
        ids = " ".join(str(l.get("name", "")) for l in j.get("libraries", []))
        if any(k in ids.lower() for k in MODDABLE_KEYS):
            return True
    return False


def is_snapshot_version(vdir: Path) -> bool:
    """非正式版（快照/测试版）"""
    j = _read_vjson(vdir)
    if j and j.get("type"):
        return j.get("type") != "release"
    return "snapshot" in vdir.name.lower()


def should_isolate(version: str) -> bool:
    """根据当前隔离模式判断这个版本要不要单独目录"""
    mode = ISOLATION or "all"
    if mode == "off":
        return False
    if mode == "all":
        return True
    vdir = MC_DIR / "versions" / version
    moddable = is_moddable_version(vdir)
    snap = is_snapshot_version(vdir)
    if mode == "moddable":
        return moddable
    if mode == "snapshot":
        return snap
    if mode == "both":
        return moddable or snap
    return True


def game_dir_for(version: str) -> Path:
    """返回这个版本应该用的 gameDir"""
    if should_isolate(version):
        return MC_DIR / "versions" / version
    return MC_DIR


def ensure_dirs():
    """确保日志和崩溃目录存在"""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    CRASH_DIR.mkdir(parents=True, exist_ok=True)


# ============ 多实例 & 模组管理 ============

def official_mc_dir() -> Path:
    """官方启动器的 .minecraft 路径"""
    return Path.home() / "AppData" / "Roaming" / ".minecraft"


def version_mods_dir(instance: Path, version: str) -> Path:
    """版本隔离的 mods 目录"""
    return Path(instance) / "versions" / version / "mods"


def global_mods_dir(instance: Path) -> Path:
    """全局 mods 目录"""
    return Path(instance) / "mods"


def list_mods(folder: Path):
    """列出 mods 目录里的 jar（含已禁用的 .jar.disabled）"""
    folder = Path(folder)
    if not folder.exists():
        return []
    out = []
    for f in sorted(folder.iterdir()):
        if not f.is_file():
            continue
        if f.name.endswith(".jar"):
            out.append({"name": f.name, "path": str(f), "enabled": True,
                        "size": f.stat().st_size})
        elif f.name.endswith(".jar.disabled"):
            out.append({"name": f.name[:-9], "path": str(f), "enabled": False,
                        "size": f.stat().st_size})
    return out


def toggle_mod(path: str) -> bool:
    """启用/禁用模组（改扩展名）。返回新状态"""
    p = Path(path)
    if not p.exists():
        return False
    if p.name.endswith(".jar"):
        p.rename(p.with_name(p.name + ".disabled"))
        return False
    if p.name.endswith(".jar.disabled"):
        p.rename(p.with_name(p.name[:-9]))
        return True
    return False


def delete_mod(path: str) -> bool:
    """删除模组文件（只进回收站外的直接删除，调用方须确认）"""
    p = Path(path)
    if not p.exists():
        return False
    p.unlink()
    return True


def scan_instances():
    """扫描常见位置的 .minecraft 实例"""
    found = []
    candidates = [
        (official_mc_dir(), "官方启动器"),
        (MC_DIR, "PCL"),
        (Path(r"D:\PCL\PCL 正式版 2.13.0.1\.minecraft"), "PCL"),
        (Path(r"D:\CL-Launcher\.minecraft"), "CL 自带"),
    ]
    seen = set()
    for path, name in candidates:
        try:
            key = str(Path(path).resolve()).lower()
        except Exception:
            key = str(path).lower()
        if key in seen:
            continue
        seen.add(key)
        if Path(path).exists() and (Path(path) / "versions").exists():
            found.append({"name": name, "path": str(path)})
    return found


def offline_uuid(name: str) -> str:
    """离线模式 UUID：md5("OfflinePlayer:<name>")，按 3 号版本格式化"""
    h = hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest()
    # 设置版本号 3
    b = bytearray(h)
    b[6] = (b[6] & 0x0F) | 0x30
    b[8] = (b[8] & 0x3F) | 0x80
    s = bytes(b).hex()
    return f"{s[0:8]}-{s[8:12]}-{s[12:16]}-{s[16:20]}-{s[20:32]}"


def lib_allowed(lib: dict) -> bool:
    """根据 rules 判断当前系统（windows）是否需要这个库"""
    rules = lib.get("rules")
    if not rules:
        return True
    allowed = False
    for r in rules:
        action = r.get("action")
        os_name = (r.get("os") or {}).get("name")
        if os_name and os_name != "windows":
            continue
        if action == "allow":
            allowed = True
        elif action == "disallow":
            allowed = False
    return allowed


def name_to_path(name: str) -> str:
    """group:artifact:version -> group/artifact/version/artifact-version.jar"""
    parts = name.split(":")
    group, artifact, version = parts[0], parts[1], parts[2]
    return f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.jar"


def collect_libs(version_json: dict):
    """返回 (classpath 列表, natives 列表)"""
    cp, natives = [], []
    for lib in version_json.get("libraries", []):
        if not lib_allowed(lib):
            continue
        name = lib.get("name", "")
        downloads = lib.get("downloads", {})

        # 普通 jar
        artifact = downloads.get("artifact")
        if artifact and artifact.get("path"):
            p = MC_DIR / "libraries" / artifact["path"]
            if p.exists():
                cp.append(str(p))
            else:
                print(f"  ⚠️ 缺少: {artifact['path']}")
        elif name and not downloads:
            # 老格式：没有 downloads，按 name 推路径
            p = MC_DIR / "libraries" / name_to_path(name)
            if p.exists():
                cp.append(str(p))

        # natives（classifiers 里的 natives-windows）
        classifiers = downloads.get("classifiers") or {}
        for key, cls in classifiers.items():
            if "natives-windows" not in key:
                continue
            if cls.get("path"):
                p = MC_DIR / "libraries" / cls["path"]
                if p.exists():
                    natives.append(str(p))
    return cp, natives


def extract_natives(natives, target: Path):
    """把 natives jar 里的 dll 解压出来"""
    target.mkdir(parents=True, exist_ok=True)
    count = 0
    for jar in natives:
        try:
            with zipfile.ZipFile(jar) as z:
                for item in z.namelist():
                    if item.endswith((".dll", ".so", ".dylib")) or "/" not in item:
                        if item.endswith("/"):
                            continue
                        z.extract(item, target)
                        count += 1
        except Exception as e:
            print(f"  ⚠️ 解压失败 {Path(jar).name}: {e}")
    return count


def build_cmd():
    """构建完整的 java 启动命令（供命令行和 UI 共用）"""
    ensure_dirs()

    # 版本文件夹不存在就自动创建
    if not MC_DIR.exists():
        create_mc_structure(MC_DIR)
    elif not (MC_DIR / "versions").exists():
        (MC_DIR / "versions").mkdir(parents=True, exist_ok=True)
        print(f"已自动创建版本文件夹: {MC_DIR / 'versions'}")

    vdir = MC_DIR / "versions" / VERSION
    vjson_path = vdir / f"{VERSION}.json"
    if not vjson_path.exists():
        raise FileNotFoundError(f"找不到版本文件: {vjson_path}")

    vj = json.loads(vjson_path.read_text(encoding="utf-8"))
    asset_index = (vj.get("assetIndex") or {}).get("id") or vj.get("assets")
    assets_dir = MC_DIR / "assets"

    cp, natives = collect_libs(vj)

    game_jar = vdir / f"{VERSION}.jar"
    if game_jar.exists():
        cp.append(str(game_jar))
    else:
        raise FileNotFoundError("缺少游戏本体 jar")

    natives_dir = vdir / f"{VERSION}-natives"
    extract_natives(natives, natives_dir)

    # 选身份：微软正版 / 第三方（Yggdrasil）/ 离线
    acc = load_account(MODE) if MODE in ("msa", "3rd") else None
    yggdrasil_api = ""
    if acc and acc.get("mode") == "3rd" and acc.get("access_token"):
        username = acc.get("name") or PLAYER
        uuid_str = (acc.get("uuid") or offline_uuid(username)).replace("-", "")
        token = acc["access_token"]
        utype = "mojang"
        yggdrasil_api = acc.get("api") or ""
    elif acc and account_valid(acc):
        username, uuid_str, token, utype = acc["name"], acc["uuid"], acc["access_token"], "msa"
    else:
        username, uuid_str, token, utype = PLAYER, offline_uuid(PLAYER), "0", "legacy"
    uid = uuid_str
    cp_str = ";".join(cp)
    # 按这个版本要求的 Java 主版本自动挑
    _req = 0
    try:
        _req = int((vj.get("javaVersion") or {}).get("majorVersion") or 0)
    except Exception:
        _req = 0
    _java = resolve_java(_req)

    cmd = [
        str(_java),
        f"-Xmx{MEMORY_MB}M",
        f"-Xms512M",
        "-Dfile.encoding=UTF-8",
    ]

    # 第三方登录需要 authlib-injector（皮肤/正版验证注入）
    if yggdrasil_api:
        _inj = None
        for _cand in (apppaths.app_dir() / "authlib-injector.jar",
                      MC_DIR / "authlib-injector.jar"):
            if _cand.exists():
                _inj = _cand
                break
        if _inj:
            cmd.append(f"-javaagent:{_inj}={yggdrasil_api}")
        else:
            print("⚠️ 未找到 authlib-injector.jar（皮肤不显示，但可以进游戏）")
    # 内存优化 / 高级 JVM 参数（PCL 同款）
    try:
        import json as _json
        from pathlib import Path as _P
        _cfg = {}
        _cf = _P(__file__).parent / "config.json"
        if _cf.exists():
            _cfg = _json.loads(_cf.read_text(encoding="utf-8"))
        _preset = _cfg.get("jvm_preset", "pcl")
        if _preset in ("pcl", "lite"):
            _cand = None
            if _preset == "pcl":
                _cand = [
                    "-XX:+UnlockExperimentalVMOptions", "-XX:+UseG1GC",
                    "-XX:-UseAdaptiveSizePolicy", "-XX:-OmitStackTraceInFastThrow",
                    "-XX:+UseStringDeduplication", "-XX:+ParallelRefProcEnabled",
                    "-XX:MaxGCPauseMillis=50", "-XX:G1HeapRegionSize=16M",
                    "-XX:+PerfDisableSharedMem", "-XX:+AlwaysPreTouch",
                    "-XX:G1NewSizePercent=20", "-XX:G1ReservePercent=20",
                    "-XX:MaxTenuringThreshold=1",
                ]
            else:
                _cand = ["-XX:+UseG1GC", "-XX:MaxGCPauseMillis=100"]
            # 先验证这套参数能不能被当前 Java 接受，不接受就全部不用
            try:
                import subprocess as _sp
                r = _sp.run([str(_java)] + _cand + ["-version"],
                            capture_output=True, timeout=8)
                if r.returncode == 0:
                    cmd += _cand
            except Exception:
                pass
        if False:
            cmd += [
                "-XX:+UnlockExperimentalVMOptions",
                "-XX:+UseG1GC",
                "-XX:-UseAdaptiveSizePolicy",
                "-XX:-OmitStackTraceInFastThrow",
                "-XX:+UseStringDeduplication",
                "-XX:+ParallelRefProcEnabled",
                "-XX:MaxGCPauseMillis=50",
                "-XX:G1HeapRegionSize=16M",
                "-XX:+PerfDisableSharedMem",
                "-XX:+AlwaysPreTouch",
                "-XX:G1NewSizePercent=20",
                "-XX:G1ReservePercent=20",
                "-XX:MaxTenuringThreshold=1",
            ]
        elif _preset == "lite":
            cmd += ["-XX:+UseG1GC", "-XX:MaxGCPauseMillis=100"]
    except Exception:
        pass
    cmd += [
        f"-Djava.library.path={natives_dir}",
        f"-Djna.tmpdir={natives_dir}",
        "-Dminecraft.launcher.brand=MCL",
        "-Dminecraft.launcher.version=1.0",
        "-cp", cp_str,
        vj["mainClass"],
        "--username", username,
        "--uuid", uuid_str,
        "--accessToken", token,
        "--userType", utype,
        "--version", VERSION,
        "--gameDir", str(game_dir_for(VERSION)),
        "--assetsDir", str(assets_dir),
        "--assetIndex", str(asset_index),
        "--versionType", "MCL",
        "--width", "854",
        "--height", "480",
    ]

    return cmd


def main():
    """命令行模式"""
    print("=" * 48)
    print(" MCL 启动器 v1 — 离线模式")
    print("=" * 48)
    print(f"版本: {VERSION} | 玩家: {PLAYER} | 内存: {MEMORY_MB}MB")
    try:
        cmd = build_cmd()
    except FileNotFoundError as e:
        print(f"❌ {e}")
        sys.exit(1)
    print(f"参数构建完成，共 {len(cmd)} 项")
    print("启动中…（关闭游戏后这个窗口才能退出）")
    try:
        subprocess.run(cmd, cwd=str(MC_DIR / "versions" / VERSION))
    except FileNotFoundError:
        print(f"❌ 找不到 Java: {JAVA}")
        sys.exit(1)
    print("游戏已退出。")


if __name__ == "__main__":
    main()
