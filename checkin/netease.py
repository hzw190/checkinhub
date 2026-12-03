#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网易云每日任务：黑胶乐签、会员任务奖励、云贝签到+广告任务、听歌打卡、免费听。

加解密由外部 api-enhanced 实例完成，本模块只做 HTTP 调度。
"""

from __future__ import annotations

import json
import time

from .common import ConfigError, Result, env, make_session, split_accounts

SCROBBLE_LIMIT = 30
FREE_LISTEN_TARGET = int(env("NETEASE_FREE_LISTEN_MINUTES", "1440") or 1440)
FREE_LISTEN_ROUNDS = max(0, min(60, (FREE_LISTEN_TARGET + 29) // 30))
# 云贝广告任务：distribution/create 只是"申请云贝分配"，返回 true 不代表到账；
# 奖励会以"待解锁"形式留在 App 里，需要在客户端看视频/听歌解锁。
# 默认关闭，确认账号能正常解锁后再把 NETEASE_YUNBEI_AD_MAX 设为 1-10。
YUNBEI_AD_MAX = max(0, min(10, int(env("NETEASE_YUNBEI_AD_MAX", "0") or 0)))
YUNBEI_AD_INTERVAL = 0.8
FREE_LISTEN_GAIN_MINUTES = 30
# 会员任务奖励一键领取；没有会员或没有可领项时接口会返回非 0，按软失败处理。
VIP_REWARD_ENABLED = (env("NETEASE_VIP_REWARD", "1") or "1").strip().lower() not in ("0", "false", "off", "no")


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

    def call(self, method: str, path: str, *, query_cookie: bool = False, label: str = "", soft: bool = False, **kwargs) -> dict:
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
            if not soft:
                self.failed += 1
            # 不要把 url / 异常原文打出来：query_cookie 模式下 URL 里带 MUSIC_U。
            status = getattr(getattr(exc, "response", None), "status_code", None)
            reason = ("HTTP %s" % status) if status else type(exc).__name__
            print("  [账号%d] %s 请求失败：%s（%s）" % (self.index, label or path, reason, path), flush=True)
            return {}
        if isinstance(payload, dict):
            code = payload.get("code")
            has_error = bool(payload.get("error"))
        else:
            # 部分接口成功时直接返回 true / 字符串，没有 code 字段。
            code = None
            has_error = False
        if soft:
            pass
        elif code in (200, 0, None) and not has_error:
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

    def vip_reward(self) -> None:
        """一键领取会员成长值/等级任务奖励；没有可领项时静默跳过。"""
        if not VIP_REWARD_ENABLED:
            return
        payload = self.call("POST", "/vip/growthpoint/getall", label="会员任务奖励", soft=True)
        if payload is True or (isinstance(payload, dict) and payload.get("code") in (200, 0)):
            self.notes.append("会员任务奖励：已领取（+成长值）")
        else:
            self.notes.append("会员任务奖励：%s（+0 成长值）" % summarize(payload))

    def yunbei_sign(self) -> None:
        sign = self.call("POST", "/yunbei/sign", query_cookie=True, label="云贝签到")
        self.notes.append("云贝签到：%s" % summarize(sign))
        self.yunbei_ad_tasks()

    def yunbei_ad_tasks(self) -> None:
        """云贝广告任务：提交"云贝分配"申请（默认关闭）。

        `POST /api/ad/power/yunbei/distribution/create` 成功只返回 true，表示
        申请已受理；奖励以"待解锁"形式留在 App 的云贝中心，需要在客户端看视频/
        听歌解锁后才真正到账。因此这里不宣称"+N 云贝"。
        """
        if YUNBEI_AD_MAX <= 0:
            return
        status = self.call("GET", "/yunbei/task/list/v1", query_cookie=True, label="云贝任务状态", soft=True)
        data = status.get("data") if isinstance(status, dict) else None
        if not isinstance(data, dict):
            data = status if isinstance(status, dict) else {}
        times = data.get("times")
        times = int(times) if isinstance(times, (int, float)) else 0
        amount = data.get("singleAmount")
        amount = int(amount) if isinstance(amount, (int, float)) and amount > 0 else 150
        remaining = max(0, YUNBEI_AD_MAX - times)
        if remaining <= 0:
            print("  [账号%d] 云贝广告任务今日已达上限（%d/%d），跳过" % (self.index, times, YUNBEI_AD_MAX), flush=True)
            self.notes.append("云贝广告任务：今日已达上限（%d/%d，未提交）" % (times, YUNBEI_AD_MAX))
            return
        gained = 0
        for i in range(remaining):
            payload = self.call(
                "POST",
                "/yunbei/task/finish/v1",
                label="云贝任务领取",
                soft=True,
                json={"yunbeiAmount": amount},
            )
            if not payload:
                break
            if isinstance(payload, dict):
                code = payload.get("code")
                if code == 400:
                    print("  [账号%d] 云贝任务已达单日上限" % self.index, flush=True)
                    break
                if code not in (0, 200, None) or payload.get("error"):
                    break
            gained += 1
            if i + 1 < remaining:
                time.sleep(YUNBEI_AD_INTERVAL)
        if gained:
            print("  [账号%d] 云贝广告任务：提交 %d 次分配申请（待解锁）" % (self.index, gained), flush=True)
            self.notes.append("云贝广告任务：提交 %d 次分配申请（待解锁，未到账）" % gained)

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
        failed = 0
        total = 0
        for track in tracks:
            song_id = track.get("id")
            if not song_id:
                continue
            total += 1
            params = {"id": song_id, "sourceid": self.playlist_id, "time": 61}
            if track.get("name"):
                params["name"] = track["name"]
            if track.get("dt"):
                params["total"] = int(track["dt"] // 1000)
            payload = {}
            for attempt in range(2):
                payload = self.call(
                    "GET",
                    "/scrobble/v1",
                    query_cookie=True,
                    label="听歌上报 %s" % song_id,
                    params=params,
                    soft=True,
                )
                if payload:
                    break
                if attempt == 0:
                    time.sleep(1.0)
            if payload:
                played += 1
            else:
                failed += 1
            time.sleep(0.2)
        print("  [账号%d] 听歌打卡上报成功 %d/%d 首" % (self.index, played, total), flush=True)
        if played:
            self.notes.append("听歌打卡：%d/%d 首" % (played, total))
        if failed:
            # 逐首失败不单独计 30 项，汇总成一条，避免汇总里刷屏。
            self.failed += 1
            self.notes.append("听歌打卡：%d 首上报失败" % failed)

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
        self.notes.append("免费听：领取 %d 次（+%d 分钟）" % (gained, gained * FREE_LISTEN_GAIN_MINUTES))

    def run(self) -> bool:
        """执行全部任务；返回 False 表示 Cookie 已失效。"""
        payload = self.account_info()
        if not isinstance(payload, dict) or not (payload.get("account") or payload.get("profile")):
            return False
        self.vip_sign()
        self.vip_reward()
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
            logger("  [账号%d] 异常：%s" % (index, type(exc).__name__))
        if not authed:
            result.warn("账号%d：MUSIC_U 已失效，请重新登录网易云后更新 Secret" % index)
        result.ok += account.ok
        result.failed += account.failed
        for note in account.notes:
            result.detail("账号%d：%s" % (index, note))
        if not account.notes:
            result.detail("账号%d：任务完成" % index)
    return result
