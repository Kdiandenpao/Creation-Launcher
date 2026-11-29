"""
今日反馈整理
把讨论区当天的帖子（含回复）收集起来，按可做性分类，输出 Markdown 清单
分类：
  🔥 非常重要  —— 影响使用（崩溃/打不开/进不去/报错）
  ✅ 值得做    —— 明确的功能建议
  ❓ 待作者回复 —— 没命中自动回复规则的提问
  🚫 不建议/做不了 —— 外挂、破解、绕过验证之类
  💤 不值得    —— 灌水、情绪、重复
"""
import datetime
import json
from pathlib import Path

import apppaths

# 分类关键词
K_IMPORTANT = ["崩溃", "闪退", "打不开", "进不去", "无法启动", "报错", "卡死",
               "失败", "用不了", "没反应", "启动不了", "黑屏", "白屏", "卡住"]
K_FEATURE = ["希望", "能不能", "建议", "加一个", "增加", "支持", "要是", "可不可以",
             "最好", "求加", "想要", "有没有", "缺少", "可以加"]
K_ASK = ["怎么", "为什么", "如何", "求助", "请问", "咋", "什么情况", "在哪"]
K_REJECT = ["外挂", "破解", "盗版", "白嫖", "绕过", "多开刷", "作弊", "开挂",
            "免费会员", "破解版"]
K_JUNK = ["顶", "水", "哈哈", "哈哈哈", "太长", "666", "路过", "沙发", "。"]

MARK_JUNK_LEN = 6     # 少于这个长度且没有关键词 → 视为灌水


def classify(text: str) -> str:
    t = (text or "").strip()
    low = t.lower()
    if any(k in low for k in K_REJECT):
        return "reject"
    if any(k in low for k in K_IMPORTANT):
        return "important"
    if any(k in low for k in K_FEATURE):
        return "feature"
    if any(k in low for k in K_ASK):
        return "ask"
    if len(t) <= MARK_JUNK_LEN or any(k in low for k in K_JUNK):
        return "junk"
    return "ask"


CATEGORIES = [
    ("important", "🔥 非常重要（影响使用）"),
    ("feature", "✅ 值得做（功能建议）"),
    ("ask", "❓ 待作者回复（提问/反馈）"),
    ("reject", "🚫 不建议 / 做不了"),
    ("junk", "💤 不值得（灌水/重复）"),
]


def collect_today(msgs: list, only_today=True) -> list:
    """筛选今天的帖子（不含自动回复）"""
    today = datetime.date.today()
    out = []
    for m in msgs:
        if m.get("pin") or m.get("del"):
            continue
        txt = m.get("text") or ""
        if "【自动回复】" in txt:
            continue
        ts = m.get("t") or 0
        try:
            d = datetime.date.fromtimestamp(ts)
        except Exception:
            continue
        if only_today and d != today:
            continue
        out.append(m)
    return out


def build_report(msgs: list) -> tuple:
    """返回 (markdown文本, 文件路径)"""
    posts = collect_today(msgs)
    groups = {k: [] for k, _ in CATEGORIES}
    for m in posts:
        groups[classify(m.get("text", ""))].append(m)

    today = datetime.date.today().isoformat()
    lines = [f"# CL 启动器 · {today} 反馈整理", ""]
    lines.append(f"共收集 **{len(posts)}** 条讨论（不含自动回复）")
    lines.append("")

    # 统计表
    lines.append("| 分类 | 数量 |")
    lines.append("|---|---|")
    for key, title in CATEGORIES:
        lines.append(f"| {title} | {len(groups[key])} |")
    lines.append("")

    for key, title in CATEGORIES:
        items = groups[key]
        if not items:
            continue
        lines.append(f"## {title}（{len(items)}）")
        lines.append("")
        for m in sorted(items, key=lambda x: x.get("t", 0)):
            user = m.get("user", "?")
            loc = (m.get("loc") or "").split(" ")[0]
            ts = m.get("t", 0)
            tstr = datetime.datetime.fromtimestamp(ts).strftime("%H:%M") if ts else ""
            text = (m.get("text") or "").replace("\n", " ").strip()
            meta = f"{user}"
            if loc:
                meta += f" · {loc}"
            if tstr:
                meta += f" · {tstr}"
            lines.append(f"- [ ] {text}")
            lines.append(f"      —— {meta}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 怎么用这份清单")
    lines.append("")
    lines.append("1. 在 [ ] 里打勾 = 已处理")
    lines.append("2. 分类不准的，自己挪到对应标题下")
    lines.append("3. 🔥 类优先修，✅ 类排期做，🚫 类直接回绝，💤 类忽略")

    md = "\n".join(lines)

    out_dir = apppaths.app_dir() / "exports"
    out_dir.mkdir(exist_ok=True)
    fp = out_dir / f"反馈清单-{today}.md"
    try:
        fp.write_text(md, encoding="utf-8")
    except Exception:
        pass
    return md, fp
