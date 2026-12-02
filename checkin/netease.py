#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网易云每日任务：黑胶乐签、云贝签到+领奖、听歌打卡、免费听。

加解密由外部 api-enhanced 实例完成，本模块只做 HTTP 调度。
"""

from __future__ import annotations

import json
import time

from .common import ConfigError, Result, env, make_session, split_accounts

SCROBBLE_LIMIT = 30
FREE_LISTEN_TARGET = int(env("NETEASE_FREE_LISTEN_MINUTES", "1440") or 1440)
FREE_LISTEN_ROUNDS = max(0, min(60, (FREE_LISTEN_TARGET + 29) // 30))


class NeteaseAccount:
    def __init__(self, base: str, cookie: str, playlist_id: str, index: int):
        self.base = base.rstrip("/")
        self.cookie = cookie
        self.playlist_id = playlist_id
        self.index = index
        self.session = make_session()
        self.ok = 0
        self.failed = 0
        self.notes: list[str] = []

    def call(self, method: str, path: str, *, query_cookie: bool = False, label: str = "", **kwargs) -> dict:
        url = self.base + path
        if query_cookie:
            params = dict(kwargs.pop("params", {}) or {})
            params["cookie"] = self.cookie
            kwargs["params"] = params
        else:
            body = dict(kwargs.pop("json", {}) or {})
            body["cookie"] = self.cookie
            kwargs["json"] = body
        try:
            response = self.session.request(method, url, timeout=30, **kwargs)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            self.failed += 1
            print("  [账号%d] %s 请求失败：%s" % (self.index, label or path, exc), flush=True)
            return {}
        code = payload.get("code") if isinstance(payload, dict) else None
        if code in (200, 0, None) and not payload.get("error"):
            self.ok += 1
        else:
            self.failed += 1
        print("  [账号%d] %s -> %s" % (self.index, label or path, summarize(payload)), flush=True)
        return payload

    def account_info(self) -> dict:
        payload = self.call("POST", "/user/account", label="账号信息")
        profile = (payload.get("profile") or payload.get("data") or {})
        if isinstance(profile, dict) and profile.get("nickname"):
            print("  [账号%d] 昵称：%s" % (self.index, profile["nickname"]), flush=True)
        return payload

    def vip_sign(self) -> None:
        payload = self.call("POST", "/vip/sign", label="黑胶乐签")
        self.notes.append("黑胶乐签：%s" % summarize(payload))

    def yunbei_sign(self) -> None:
        sign = self.call("POST", "/yunbei/sign", query_cookie=True, label="云贝签到")
        claim = self.call(
            "POST",
            "/yunbei/task/finish/v1",
            label="云贝任务领奖",
            json={"yunbeiAmount": 150},
        )
        self.notes.append("云贝签到：%s" % summarize(sign))
        self.notes.append("云贝任务领奖：%s" % summarize(claim))

    def scrobble(self) -> None:
        if not self.playlist_id:
            print("  [账号%d] 未配置歌单 ID，跳过听歌打卡" % self.index, flush=True)
            return
        payload = self.call(
            "GET",
            "/playlist/detail",
            query_cookie=True,
            label="歌单详情",
            params={"id": self.playlist_id},
        )
        playlist = payload.get("playlist") or {}
        tracks = playlist.get("tracks") or playlist.get("trackIds") or []
        tracks = tracks[:SCROBBLE_LIMIT]
        if not tracks:
            print("  [账号%d] 歌单为空，跳过听歌打卡" % self.index, flush=True)
            return
        played = 0
        for track in tracks:
            song_id = track.get("id")
            if not song_id:
                continue
            self.call(
                "GET",
                "/scrobble/v1",
                query_cookie=True,
                label="听歌上报 %s" % song_id,
                params={"id": song_id, "sourceid": self.playlist_id, "time": 61},
            )
            played += 1
            time.sleep(0.2)
        print("  [账号%d] 听歌打卡上报 %d 首" % (self.index, played), flush=True)
        if played:
            self.notes.append("听歌打卡 %d 首" % played)

    def free_listen(self) -> None:
        if FREE_LISTEN_ROUNDS <= 0:
            return
        self.call(
            "GET",
            "/ad/listening/rights",
            query_cookie=True,
            label="免费听状态",
            params={"timestamp": int(time.time() * 1000)},
        )
        gained = 0
        for _ in range(FREE_LISTEN_ROUNDS):
            payload = self.call(
                "POST",
                "/ad/listening/rights/gain",
                label="免费听领取",
                params={"timestamp": int(time.time() * 1000)},
            )
            if not payload:
                break
            gained += 1
            time.sleep(0.5)
        self.notes.append("免费听：领取 %d 次" % gained)

    def run(self) -> bool:
        """执行全部任务；返回 False 表示 Cookie 已失效。"""
        payload = self.account_info()
        if not isinstance(payload, dict) or not (payload.get("account") or payload.get("profile")):
            return False
        self.vip_sign()
        self.yunbei_sign()
        self.scrobble()
        self.free_listen()
        return True


def summarize(payload) -> str:
    if not isinstance(payload, dict):
        return str(payload)[:60]
    if not payload:
        return "请求失败"
    code = payload.get("code")
    if code in (0, 200, None) and not payload.get("error"):
        data = payload.get("data")
        if isinstance(data, dict):
            for key in ("msg", "message", "point", "yunbei", "amount"):
                if key in data:
                    return "成功 %s=%s" % (key, data[key])
        return "成功"
    message = payload.get("message") or payload.get("msg") or payload.get("error") or ""
    return "code=%s %s" % (code, str(message)[:40])


def run(logger=print, dry_run: bool = False) -> Result:
    result = Result("netease")
    base = env("NETEASE_API_BASE")
    accounts = split_accounts(env("NETEASE_ACCOUNTS"), 2)
    accounts = [row for row in accounts if row[0]]
    if not base or not accounts:
        raise ConfigError("未配置 NETEASE_API_BASE 或 NETEASE_ACCOUNTS")

    result.ran = True
    for index, (cookie, playlist_id) in enumerate(accounts, 1):
        if "MUSIC_U=" not in cookie:
            logger("  [账号%d] Cookie 缺少 MUSIC_U，跳过" % index)
            result.failed += 1
            result.warn("账号%d：Cookie 缺少 MUSIC_U，请重新复制" % index)
            continue
        account = NeteaseAccount(base, cookie, playlist_id, index)
        authed = True
        try:
            authed = account.run()
        except Exception as exc:
            account.failed += 1
            logger("  [账号%d] 异常：%s" % (index, exc))
        if not authed:
            result.warn("账号%d：MUSIC_U 已失效，请重新登录网易云后更新 Secret" % index)
        result.ok += account.ok
        result.failed += account.failed
        for note in account.notes:
            result.detail("账号%d：%s" % (index, note))
        if not account.notes:
            result.detail("账号%d：任务完成" % index)
    return result
