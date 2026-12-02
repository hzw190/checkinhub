#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台读取 WorkBuddy 桌面端登录凭据。

输出一行 `手机号:AT:RT` 或 `--json`。只读取本机文件，不联网、不修改客户端。
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from pathlib import Path

RELATIVE = Path("CodeBuddyExtension") / "Data" / "Public" / "auth" / "workbuddy-desktop.info"


def default_path() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / RELATIVE
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / RELATIVE
    return Path.home() / ".config" / RELATIVE


def decode_claims(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        payload += "=" * (4 - len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


def encrypted_hint(value) -> str:
    if isinstance(value, dict) and value.get("$wbEncrypted") == 1:
        return "认证字段是加密格式（$wbEncrypted），当前客户端版本需要用 WorkBuddy 运行时解密，无法直接读取。"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="读取 WorkBuddy 桌面端 AT/RT")
    parser.add_argument("--file", help="手动指定 workbuddy-desktop.info 路径")
    parser.add_argument("--json", action="store_true", help="输出 JSON（手机号 -> AT/RT）")
    args = parser.parse_args()

    path = Path(args.file) if args.file else default_path()
    if not path.exists():
        print("找不到认证文件：%s" % path, file=sys.stderr)
        print("请先安装并登录 WorkBuddy 桌面端，进入主界面后再运行。", file=sys.stderr)
        return 1

    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        print("读取失败：%s" % exc, file=sys.stderr)
        return 1

    auth = data.get("auth") or {}
    access = data.get("accessToken") or auth.get("accessToken")
    refresh = data.get("refreshToken") or auth.get("refreshToken")

    for name, value in (("accessToken", access), ("refreshToken", refresh)):
        if value is None:
            print("认证文件缺少 %s" % name, file=sys.stderr)
            return 1
        hint = encrypted_hint(value)
        if hint:
            print("%s：%s" % (name, hint), file=sys.stderr)
            return 1
        if not isinstance(value, str) or not value:
            print("%s 为空或格式不正确" % name, file=sys.stderr)
            return 1

    phone = decode_claims(access).get("preferred_username")
    if not phone:
        print("accessToken 中缺少 preferred_username，无法确定手机号", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({phone: {"access_token": access, "refresh_token": refresh}}, ensure_ascii=False, indent=2))
    else:
        print("%s:%s:%s" % (phone, access, refresh))
    return 0


if __name__ == "__main__":
    sys.exit(main())
