"""完整登录测试：拿码 → 开浏览器 → 轮询 → 换 MC token → 存账号"""
import json
import subprocess
import sys
from pathlib import Path

import auth_ms

ACC = Path(__file__).with_name("account.json")


def main():
    code = auth_ms.request_code()
    user_code = code["user_code"]
    uri = code.get("verification_uri", "https://www.microsoft.com/link")

    print(f"CODE={user_code}", flush=True)
    print(f"URI={uri}", flush=True)

    # 复制到剪贴板
    try:
        subprocess.run("clip", input=user_code.encode(), check=False)
        print("COPIED=1", flush=True)
    except Exception:
        print("COPIED=0", flush=True)

    # 打开浏览器
    try:
        import webbrowser
        webbrowser.open(uri)
    except Exception:
        pass

    print("等待你在浏览器确认…", flush=True)
    tok = auth_ms.poll(code, log=lambda m: print(m, flush=True))

    info = auth_ms.finish(tok["access_token"], tok.get("refresh_token", ""),
                          log=lambda m: print(m, flush=True))
    ACC.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"SUCCESS=1", flush=True)
    print(f"NAME={info['name']}", flush=True)
    print(f"UUID={info['uuid']}", flush=True)


if __name__ == "__main__":
    main()
