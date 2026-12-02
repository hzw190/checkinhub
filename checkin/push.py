#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Server酱每日汇总推送。

只发送统计结果和需要处理的问题，不包含任何 Cookie、Token 或账号密码。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import requests

from .common import TIMEOUT, Result, env

SERVERCHAN_URL = "https://sctapi.ftqq.com/%s.send"
BEIJING = timezone(timedelta(hours=8))

PLATFORM_NAMES = {
    "workbuddy": "WorkBuddy",
    "tieba": "百度贴吧",
    "bilibili": "B站",
    "netease": "网易云音乐",
}


def enabled() -> bool:
    """配置了 SendKey，并且本次运行被标记为需要推送时才发送。"""
    if not env("SERVERCHAN_SENDKEY"):
        return False
    return env("CHECKIN_PUSH").lower() in ("1", "true", "yes", "on")


def status_text(result: Result) -> str:
    if result.skipped:
        return "未配置，已跳过"
    if result.warnings:
        return "需要处理"
    if result.failed:
        return "有失败"
    return "正常"


def build_summary(results: list[Result], now: datetime | None = None) -> tuple[str, str]:
    """生成 (标题, Markdown 正文)。标题控制在 Server酱的 32 字以内。"""
    now = now or datetime.now(BEIJING)
    title = "CheckinHub 每日汇总 %s" % now.strftime("%m-%d")

    lines = [
        "## CheckinHub 每日汇总",
        "",
        "时间：%s（北京时间）" % now.strftime("%Y-%m-%d %H:%M"),
        "",
    ]
    for result in results:
        name = PLATFORM_NAMES.get(result.platform, result.platform)
        lines.append("### %s" % name)
        lines.append("")
        lines.append("- 状态：%s" % status_text(result))
        if not result.skipped:
            lines.append("- 成功 %d，失败 %d" % (result.ok, result.failed))
            for detail in result.details:
                lines.append("- %s" % detail)
        lines.append("")

    issues = [
        (PLATFORM_NAMES.get(result.platform, result.platform), warning)
        for result in results
        for warning in result.warnings
    ]
    if issues:
        lines.append("---")
        lines.append("")
        lines.append("### 需要处理")
        lines.append("")
        for index, (name, warning) in enumerate(issues, 1):
            lines.append("%d. %s %s" % (index, name, warning))
        lines.append("")

    lines.append("由 CheckinHub 自动发送")
    return title, "\n".join(lines)


def send(title: str, body: str) -> bool:
    key = env("SERVERCHAN_SENDKEY")
    if not key:
        return False
    try:
        response = requests.post(
            SERVERCHAN_URL % key,
            data={"title": title, "desp": body},
            timeout=TIMEOUT,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        print("Server酱推送失败：%s" % exc, flush=True)
        return False
    if payload.get("code") == 0:
        print("已推送 Server酱：%s" % title, flush=True)
        return True
    print(
        "Server酱推送失败：code=%s %s" % (payload.get("code"), payload.get("message", "")),
        flush=True,
    )
    return False


def push_daily(results: list[Result], force: bool = False) -> bool:
    """推送每日汇总；没有任何平台实际运行时直接跳过。"""
    if not any(result.ran for result in results):
        return False
    if not force and not enabled():
        return False
    if not env("SERVERCHAN_SENDKEY"):
        print("未配置 SERVERCHAN_SENDKEY，跳过推送", flush=True)
        return False
    title, body = build_summary(results)
    return send(title, body)
