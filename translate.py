"""
免费中文翻译（MyMemory API + 本地缓存）
- 英文 → 简体中文
- 结果缓存到 translate_cache.json，避免重复请求
"""
import json
import apppaths
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE_FILE = apppaths.app_dir() / "translate_cache.json"
API = "https://api.mymemory.translated.net/get"
UA = {"User-Agent": "CL-Launcher/1.0"}

_cache = None
_last_call = 0.0

# 常用模组中文名 → 英文（搜不到的可以自己往里加）
MOD_ALIAS = {
    "机械动力": "create",
    "钠": "sodium",
    "光影": "shaders",
    "光影包": "shaders",
    "背包": "backpack",
    "匠魂": "tinkers construct",
    "工业": "industrial craft",
    "通用机械": "mekanism",
    "热力膨胀": "thermal expansion",
    "神秘时代": "thaumcraft",
    "植物魔法": "botania",
    "林业": "forestry",
    "抽屉": "storage drawers",
    "沉浸工程": "immersive engineering",
    "应用能源": "applied energistics",
    "星辉魔法": "astral sorcery",
    "冰火传说": "ice and fire",
    "史诗战斗": "epic fight",
    "更好的战斗": "better combat",
    "自动钓鱼": "autofish",
    "家具": "furniture",
    "装饰": "decorations",
    "小地图": "journeymap",
    "地图": "map",
    "任务": "quests",
    "优化": "optimization",
    "光影前置": "iris",
    "铁箱子": "iron chests",
    "竹": "bamboo",
    "农业": "agriculture",
    "钓鱼": "fishing",
    "合成": "crafting",
    "配方": "recipe",
    "附魔": "enchantment",
    "村庄": "villages",
    "生物": "mobs",
    "怪物": "monsters",
    "武器": "weapons",
    "盔甲": "armor",
    "魔法": "magic",
    "科技": "tech",
    "能源": "energy",
    "存储": "storage",
    "渲染": "rendering",
    "界面": "ui",
    "音效": "sound",
}


def _load():
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except Exception:
            _cache = {}
    return _cache


def _save():
    try:
        CACHE_FILE.write_text(json.dumps(_cache, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    except Exception:
        pass


def _clean(s: str) -> str:
    """去掉 MyMemory 返回的 <g> 标签、HTML 实体和 ★ 标记"""
    import re as _re
    import html as _html
    s = _re.sub(r"<[^>]+>", "", s or "")
    s = _html.unescape(s).strip()
    s = _re.sub(r"^[★☆\*\s]+|[★☆\*\s]+$", "", s)
    return s.strip()


def has_chinese(s: str) -> bool:
    return any("\u4e00" <= ch <= "\u9fff" for ch in s or "")


def translate(text: str, timeout: int = 12, force: bool = False) -> str:
    """英文→中文；失败或本来就是中文则返回原文（force=True 忽略缓存）"""
    global _last_call
    text = (text or "").strip()
    if not text or has_chinese(text):
        return text

    c = _load()
    key = text[:300]
    if key in c:
        return _clean(c[key])

    # 简单限速，避免被封
    gap = 0.6 - (time.time() - _last_call)
    if gap > 0:
        time.sleep(gap)
    _last_call = time.time()

    url = f"{API}?q={urllib.parse.quote(key)}&langpair=en|zh-CN"
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
        out = (data.get("responseData") or {}).get("translatedText") or ""
        out = _clean(out)
        if out and not out.lower().startswith("my memory"):
            c[key] = out
            if len(c) > 3000:
                # 简单裁剪，避免无限增长
                for k in list(c.keys())[:500]:
                    c.pop(k, None)
            _save()
            return out
    except Exception:
        pass
    return text


def translate_pair(title: str, desc: str):
    """一次翻标题和简介"""
    return translate(title), translate(desc)


def to_english(text: str, timeout: int = 12) -> str:
    """中文 → 英文（用于搜索）。优先查常用模组别名表，失败返回原文"""
    global _last_call
    text = (text or "").strip()
    if not text or not has_chinese(text):
        return text

    # 1) 常用模组中文名 → 英文名（人工维护，比机器翻译准得多）
    low = text.lower()
    for cn, en in MOD_ALIAS.items():
        if cn in low:
            return en

    c = _load()
    key = "EN:" + text[:160]
    if key in c:
        return _clean(c[key])

    gap = 0.6 - (time.time() - _last_call)
    if gap > 0:
        time.sleep(gap)
    _last_call = time.time()

    url = f"{API}?q={urllib.parse.quote(text)}&langpair=zh-CN|en"
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
        out = _clean((data.get("responseData") or {}).get("translatedText") or "")
        if out and not out.lower().startswith("my memory"):
            c[key] = out
            _save()
            return out
    except Exception:
        pass
    return text
