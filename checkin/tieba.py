#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""贴吧自动签到：BDUSS -> tbs -> 关注列表 -> 逐吧签到（失败重试一轮）。"""

from __future__ import annotations

import hashlib
import random
import time

import requests

from .common import ConfigError, Result, UA_PC, env, make_session, parse_lines, sleep

TBS_URL = "https://tieba.baidu.com/dc/common/tbs"
LIKE_URL = "https://c.tieba.baidu.com/c/f/forum/like"
SIGN_URL = "https://c.tieba.baidu.com/c/c/forum/sign"
SIGN_KEY = "tiebaclient!!!"

CLIENT = {
    "_client_type": "2",
    "_client_version": "9.7.8.0",
    "_phone_imei": "000000000000000",
    "model": "MI+5",
    "net_type": "1",
}


def signature(data: dict) -> str:
    """按 key 升序拼接 k=v（无分隔符），追加 tiebaclient!!! 后取大写 MD5。"""
    raw = "".join("%s=%s" % (key, data[key]) for key in sorted(data))
    return hashlib.md5((raw + SIGN_KEY).encode("utf-8")).hexdigest().upper()


def signed_post(session: requests.Session, url: str, data: dict) -> dict:
    """补 timestamp 与 sign 后提交；sign 不参与自身计算。"""
    payload = dict(data)
    payload["timestamp"] = str(int(time.time()))
    payload["sign"] = signature(payload)
    try:
        response = session.post(url, data=payload, timeout=10)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError):
        return {}


def get_tbs(session: requests.Session) -> str:
    try:
        response = session.get(TBS_URL, timeout=10)
        response.raise_for_status()
        return str(response.json().get("tbs", ""))
    except (requests.RequestException, ValueError):
        return ""


def get_forums(session: requests.Session, bduss: str) -> list[dict]:
    forums: list[dict] = []
    page = 1
    while page <= 100:
        data = dict(CLIENT)
        data.update(
            {
                "BDUSS": bduss,
                "_client_id": "wappc_1534235498291_488",
                "from": "1008621y",
                "page_no": str(page),
                "page_size": "200",
                "vcode_tag": "11",
            }
        )
        payload = signed_post(session, LIKE_URL, data)
        forum_list = payload.get("forum_list") or {}
        for key in ("non-gconforum", "gconforum"):
            value = forum_list.get(key)
            if isinstance(value, list):
                forums.extend(item for item in value if isinstance(item, dict))
            elif isinstance(value, dict):
                forums.append(value)
        if str(payload.get("has_more")) != "1":
            break
        page += 1
    return forums


def sign_forum(session: requests.Session, bduss: str, forum: dict, tbs: str) -> str:
    data = dict(CLIENT)
    data.update({"BDUSS": bduss, "fid": forum.get("id", ""), "kw": forum.get("name", ""), "tbs": tbs})
    payload = signed_post(session, SIGN_URL, data)
    code = str(payload.get("error_code"))
    if code == "0":
        return "success"
    if code == "160002":
        return "exist"
    if code == "340006":
        return "shield"
    return "error"


def sign_account(bduss: str, index: int, dry_run: bool) -> tuple[dict, list[dict]]:
    """返回 (统计, 失败贴吧列表)。"""
    session = make_session()
    session.cookies.set("BDUSS", bduss, domain=".baidu.com")

    tbs = get_tbs(session)
    if not tbs:
        raise RuntimeError("BDUSS 失效或获取 tbs 失败")

    forums = get_forums(session, bduss)
    stats = {"total": len(forums), "success": 0, "exist": 0, "shield": 0, "error": 0}
    print("  [账号%d] 关注贴吧 %d 个" % (index, len(forums)), flush=True)
    if dry_run or not forums:
        return stats, []

    failed: list[dict] = []
    for position, forum in enumerate(forums, 1):
        sleep(random.uniform(1.0, 2.5))
        if position % 10 == 0:
            sleep(random.uniform(5, 10))
        status = sign_forum(session, bduss, forum, tbs)
        if status in stats:
            stats[status] += 1
        else:
            stats["error"] += 1
        if status == "error":
            failed.append(forum)
        if position % 20 == 0:
            print(
                "  [账号%d] 进度 %d/%d  成功%d 已签%d 屏蔽%d 失败%d"
                % (index, position, len(forums), stats["success"], stats["exist"], stats["shield"], stats["error"]),
                flush=True,
            )

    if failed:
        print("  [账号%d] %d 个失败，15 秒后刷新 tbs 重试" % (index, len(failed)), flush=True)
        sleep(15)
        tbs = get_tbs(session) or tbs
        retry_failed: list[dict] = []
        for forum in failed:
            sleep(random.uniform(1.5, 3.0))
            status = sign_forum(session, bduss, forum, tbs)
            if status == "success":
                stats["error"] -= 1
                stats["success"] += 1
            elif status == "exist":
                stats["error"] -= 1
                stats["exist"] += 1
            elif status == "shield":
                stats["error"] -= 1
                stats["shield"] += 1
            else:
                retry_failed.append(forum)
        failed = retry_failed

    return stats, failed


def run(logger=print, dry_run: bool = False) -> Result:
    result = Result("tieba")
    raw = env("TIEBA_BDUSS")
    accounts = parse_lines(raw)
    if not accounts:
        raise ConfigError("未配置 TIEBA_BDUSS")

    result.ran = True
    for index, bduss in enumerate(accounts, 1):
        try:
            stats, failed = sign_account(bduss, index, dry_run)
        except Exception as exc:
            result.failed += 1
            logger("  [账号%d] 失败：%s" % (index, exc))
            result.warn("账号%d：签到失败（%s），请重新登录贴吧后更新 TIEBA_BDUSS" % (index, str(exc)[:50]))
            continue
        result.ok += stats["success"] + stats["exist"]
        result.failed += len(failed)
        detail = "账号%d：本次新签 %d 个，今日已签 %d 个" % (
            index,
            stats["success"],
            stats["success"] + stats["exist"],
        )
        if failed:
            detail += "，失败 %d 个" % len(failed)
        result.detail(detail)
        logger(
            "  [账号%d] 完成：成功%d 已签%d 屏蔽%d 失败%d%s"
            % (
                index,
                stats["success"],
                stats["exist"],
                stats["shield"],
                stats["error"],
                "" if not failed else "，仍未成功：%s" % "、".join(str(f.get("name", "?")) for f in failed[:10]),
            )
        )
    return result
