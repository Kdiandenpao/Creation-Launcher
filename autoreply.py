"""
作者自动回复
规则存在 auto_reply.json，格式：
[
  {"keywords": ["卡", "帧数"], "reply": "试试设置里的低配模式…"},
  {"keywords": ["Java", "闪退"], "reply": "……"}
]
匹配规则：帖子正文包含任一关键词（不区分大小写）→ 回复
"""
import json
from pathlib import Path

import apppaths

RULE_FILE = apppaths.app_dir() / "auto_reply.json"
MARK = "【自动回复】"


def load_rules() -> list:
    try:
        if not RULE_FILE.exists():
            save_rules([])
            return []
        data = json.loads(RULE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def save_rules(rules: list) -> bool:
    try:
        RULE_FILE.write_text(json.dumps(rules, ensure_ascii=False, indent=2),
                             encoding="utf-8")
        return True
    except Exception:
        return False


def match(text: str):
    """返回命中的回复文本，未命中返回 None"""
    text = (text or "").lower()
    if not text:
        return None
    for r in load_rules():
        if r.get("enabled", True) is False:
            continue
        kws = r.get("keywords") or []
        reply = r.get("reply") or ""
        if not reply or not kws:
            continue
        if any(str(k).lower() in text for k in kws):
            return reply
    return None


def ensure_template():
    """首次运行生成一个模板文件，方便作者直接编辑"""
    if RULE_FILE.exists():
        return
    template = [
        {"keywords": ["示例关键词1", "示例2"],
         "reply": "这里写你想自动回复的内容（把这条删掉或改成 enabled:false）",
         "enabled": False},
        {"keywords": ["怎么开服"],
         "reply": "启动器 → 开服 → 选服务端类型 → 创建并开服，日志在右侧。",
         "enabled": False},
    ]
    save_rules(template)


def is_auto_reply(msg: dict) -> bool:
    return MARK in (msg.get("text") or "")
