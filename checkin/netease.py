#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网易云每日任务：黑胶乐签、会员任务奖励、云贝签到、听歌打卡、免费听、可选小众听歌。

加解密由外部 api-enhanced 实例完成，本模块只做 HTTP 调度；小众听歌的 eapi
上报在本地用 cryptography 加密，不需要给 api-enhanced 加模块。
"""

from __future__ import annotations

import hashlib
import json
import random
import time

from .common import ConfigError, Result, env, make_session, split_accounts

SCROBBLE_LIMIT = 30
FREE_LISTEN_TARGET = int(env("NETEASE_FREE_LISTEN_MINUTES", "1440") or 1440)
FREE_LISTEN_ROUNDS = max(0, min(60, (FREE_LISTEN_TARGET + 29) // 30))
FREE_LISTEN_GAIN_MINUTES = 30
# 会员任务奖励一键领取；没有会员或没有可领项时接口会返回非 0，按软失败处理。
VIP_REWARD_ENABLED = (env("NETEASE_VIP_REWARD", "1") or "1").strip().lower() not in ("0", "false", "off", "no")
# 小众听歌：默认关闭。每首约 150 云贝，单日最多 10 次；实测 35 秒间隔只计
# 3/9，180 秒间隔才正常计数，因此默认 5 次、间隔 180 秒。
INDIE_LISTEN_ENABLED = (env("NETEASE_INDIE_LISTEN", "0") or "0").strip().lower() not in ("0", "false", "off", "no")
INDIE_LISTEN_TIMES = max(0, min(10, int(env("NETEASE_INDIE_LISTEN_TIMES", "5") or 5)))
INDIE_LISTEN_INTERVAL = max(0, int(env("NETEASE_INDIE_LISTEN_INTERVAL", "180") or 180))
INDIE_LISTEN_AMOUNT = 150
EAPI_HOST = "https://interface3.music.163.com"
EAPI_KEY = b"e82ckenh8dichen8"
MOBILE_UA = "NeteaseMusic/9.1.65.2407291735(9016500);Dalvik/2.1.0"


def _cookie_value(cookie: str, name: str) -> str:
    for part in cookie.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


def _pkcs7(data: bytes) -> bytes:
    pad = 16 - len(data) % 16
    return data + bytes([pad]) * pad


def _eapi_encrypt(url: str, payload: dict) -> str:
    """网易云 eapi：AES-ECB + MD5 摘要，返回 hex params。"""
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    message = "nobody%suse%smd5forencrypt" % (url, text)
    digest = hashlib.md5(message.encode()).hexdigest()
    data = "%s-36cd479b6b5-%s-36cd479b6b5-%s" % (url, text, digest)
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError as exc:  # pragma: no cover - 依赖缺失时给出明确提示
        raise RuntimeError("小众听歌需要 cryptography，请先安装 requirements.txt") from exc
    encryptor = Cipher(algorithms.AES(EAPI_KEY), modes.ECB()).encryptor()
    return (encryptor.update(_pkcs7(data.encode())) + encryptor.finalize()).hex()


def _error_detail(exc, cookie: str = "") -> str:
    """从失败响应里取 api-enhanced 的 msg（502 时这里才是真实异常），并抹掉可能出现的凭证。"""
    response = getattr(exc, "response", None)
    if response is None:
        return ""
    try:
        data = response.json()
    except Exception:  # noqa: BLE001 - 非 JSON 错误页时忽略
        return ""
    message = ""
    if isinstance(data, dict):
        message = str(data.get("msg") or data.get("message") or "")
    if not message:
        return ""
    # Actions 日志在公开仓库是公开的：带 cookie / MUSIC_U 的内容一律不打印。
    if cookie:
        message = message.replace(cookie, "***")
        music_u = _cookie_value(cookie, "MUSIC_U")
        if music_u:
            message = message.replace(music_u, "***")
    lowered = message.lower()
    if "cookie=" in lowered or "music_u" in lowered:
        return "：<错误信息含凭证，已隐藏>"
    return "：%s" % message[:160]


def _legacy_scrobble_ok(payload) -> bool:
    """旧 /scrobble 固定返回 code=200，真正的结果在 details.startplay/play 里。"""
    if not isinstance(payload, dict) or payload.get("code") not in (0, 200):
        return False
    details = payload.get("details") or {}
    for key in ("startplay", "play"):
        body = details.get(key)
        if isinstance(body, dict) and body.get("code") not in (0, 200, None):
            return False
    return True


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
        payload = None
        for attempt in range(2):
            try:
                response = self.session.request(method, url, timeout=30, **kwargs)
                status = response.status_code
                # 临时实例偶发 502/503/504：退避后重试一次。
                if status in (502, 503, 504) and attempt == 0:
                    time.sleep(1.5)
                    continue
                response.raise_for_status()
                payload = response.json()
                break
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (502, 503, 504) and attempt == 0:
                    time.sleep(1.5)
                    continue
                if not soft:
                    self.failed += 1
                # 不要把 url / 异常原文打出来：query_cookie 模式下 URL 里带 MUSIC_U。
                reason = ("HTTP %s" % status) if status else type(exc).__name__
                detail = _error_detail(exc, self.cookie)
                print("  [账号%d] %s 请求失败：%s%s（%s）" % (
                    self.index, label or path, reason, detail, path), flush=True)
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
        pending: list[dict] = []
        v1_blocked = False
        streak = 0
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
            if v1_blocked:
                pending.append(params)
                failed += 1
                continue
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
                streak = 0
            else:
                failed += 1
                pending.append(params)
                streak += 1
                if streak >= 3:
                    # v1 的 502 是 api-enhanced 上传 clientlog3 失败（机房 IP 常被拦），
                    # 连续失败就别再逐首撞，剩下的统一交给旧接口补报。
                    v1_blocked = True
                    print("  [账号%d] 听歌打卡：v1 连续 3 首失败，剩余改用旧接口补报" % self.index, flush=True)
            time.sleep(0.2)

        # 旧 /scrobble 走 interface.music.163.com 的 eapi weblog，和 clientlog3 不是同一条
        # 链路；一条被机房 IP 拦住时，另一条通常还能通。
        recovered = 0
        if pending:
            for params in pending:
                payload = self.call(
                    "GET",
                    "/scrobble",
                    query_cookie=True,
                    label="听歌上报(旧接口) %s" % params.get("id"),
                    params=params,
                    soft=True,
                )
                if _legacy_scrobble_ok(payload):
                    recovered += 1
                time.sleep(0.2)
            if recovered:
                played += recovered
                failed -= recovered

        print("  [账号%d] 听歌打卡上报成功 %d/%d 首%s" % (
            self.index, played, total,
            "（旧接口补报 %d 首）" % recovered if recovered else ""), flush=True)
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

    def _device_id(self) -> str:
        override = env("NETEASE_DEVICE_ID")
        if override:
            return override
        # 固定到账号，保证多次上报使用同一设备身份
        return hashlib.md5(self.cookie.encode("utf-8")).hexdigest().upper()[:32]

    def _album_id(self, song_id) -> int | None:
        payload = self.call(
            "GET",
            "/song/detail",
            query_cookie=True,
            soft=True,
            label="歌曲详情",
            params={"ids": str(song_id)},
        )
        songs = payload.get("songs") if isinstance(payload, dict) else None
        if not songs:
            return None
        return (songs[0].get("al") or {}).get("id")

    def _eapi_listen(self, song_id, album_id) -> bool:
        csrf = _cookie_value(self.cookie, "__csrf")
        music_u = _cookie_value(self.cookie, "MUSIC_U")
        device = self._device_id()
        buildver = str(int(time.time()))
        header = {
            "osver": "16",
            "deviceId": device,
            "os": "android",
            "appver": "9.1.65",
            "versioncode": "140",
            "mobilename": "Pixel",
            "buildver": buildver,
            "resolution": "1080x1920",
            "__csrf": csrf,
            "channel": "netease",
            "requestId": "%d_%d" % (int(time.time() * 1000), random.randint(0, 9999)),
        }
        payload = {
            "header": header,
            "songId": str(song_id),
            "albumId": str(album_id),
            "scene": 1,
        }
        params = _eapi_encrypt("/api/vipmall/interest/trialsong/listen", payload)
        cookie = (
            "MUSIC_U=%s; __csrf=%s; os=android; appver=9.1.65; osver=16; "
            "deviceId=%s; channel=netease; mobilename=Pixel; resolution=1080x1920; buildver=%s"
            % (music_u, csrf, device, buildver)
        )
        try:
            response = self.session.post(
                EAPI_HOST + "/eapi/vipmall/interest/trialsong/listen",
                data={"params": params},
                headers={
                    "Cookie": cookie,
                    "User-Agent": MOBILE_UA,
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                timeout=30,
            )
            result = response.json()
        except Exception as exc:
            self.failed += 1
            print("  [账号%d] 小众听歌上报失败：%s（/trialsong/listen）" % (self.index, type(exc).__name__), flush=True)
            return False
        code = result.get("code") if isinstance(result, dict) else None
        print("  [账号%d] 小众听歌上报 -> code=%s" % (self.index, code), flush=True)
        if code != 200:
            self.failed += 1
            return False
        return True

    def indie_listen(self) -> None:
        """探索小众歌曲听歌任务（默认关闭）。

        每首：模拟播放 31 秒 → 申请云贝分配 → 冷却 → eapi 上报。实测 35 秒
        间隔只计 3/9，180 秒间隔才正常计数，因此默认 5 次、间隔 180 秒。
        """
        if not INDIE_LISTEN_ENABLED or INDIE_LISTEN_TIMES <= 0:
            return
        payload = self.call(
            "POST",
            "/yunbei/task/recommend/song",
            soft=True,
            label="小众听歌推荐",
            json={"offset": 0, "limit": 10},
        )
        songs = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(songs, list) or not songs:
            print("  [账号%d] 小众听歌：获取推荐失败，跳过" % self.index, flush=True)
            self.notes.append("小众听歌：获取推荐失败")
            return
        done = 0
        for song in songs:
            if done >= INDIE_LISTEN_TIMES:
                break
            song_id = song.get("songId")
            if not song_id:
                continue
            album_id = self._album_id(song_id)
            if not album_id:
                continue
            if done > 0 and INDIE_LISTEN_INTERVAL > 0:
                print("  [账号%d] 小众听歌：冷却 %ds..." % (self.index, INDIE_LISTEN_INTERVAL), flush=True)
                time.sleep(INDIE_LISTEN_INTERVAL)
            print("  [账号%d] 小众听歌：模拟播放 31s..." % self.index, flush=True)
            time.sleep(31)
            create = self.call(
                "POST",
                "/yunbei/task/finish/v1",
                soft=True,
                label="小众听歌凭证",
                json={"yunbeiAmount": INDIE_LISTEN_AMOUNT},
            )
            if isinstance(create, dict) and create.get("code") == 400:
                print("  [账号%d] 小众听歌：今日已达上限" % self.index, flush=True)
                self.notes.append("小众听歌：今日已达上限")
                break
            if not create:
                print("  [账号%d] 小众听歌：申请凭证失败，停止" % self.index, flush=True)
                break
            time.sleep(2 + random.randint(0, 3))
            if not self._eapi_listen(song_id, album_id):
                continue
            done += 1
            print("  [账号%d] 小众听歌：完成 %d/%d" % (self.index, done, INDIE_LISTEN_TIMES), flush=True)
        if done:
            self.notes.append("小众听歌：完成 %d 次（+%d 云贝）" % (done, done * INDIE_LISTEN_AMOUNT))
        else:
            self.notes.append("小众听歌：本次未完成")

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
        self.indie_listen()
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
