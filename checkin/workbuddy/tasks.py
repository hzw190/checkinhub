#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy 成长中心每日任务。

只执行当前服务端仍在下发的任务与活跃玩法：
每日活跃、每日签到、发现应用类 Buddy 任务、星巴克协作活动、猫猫旅行、
盲盒、抽奖、连签兑换、补签、礼包补偿、首只 Buddy 与领奖。
已下线的旧云端任务、小程序任务、专家体验、模板与夜猫子任务不再执行。
"""

from __future__ import annotations

import datetime
import hashlib
import time
import uuid

import requests

from . import campaign
from .client import Api

BASE = "https://www.workbuddy.cn"
CBDOMAIN = "https://www.codebuddy.cn"
DESKTOP_BASE = "https://copilot.tencent.com"
WORKBUDDY_UA_CN = "WorkBuddy/5.12.3 WorkBuddy/5.12.3 CLI/2.181.0"
DESKTOP_VERSION_CN = "5.12.3"
DESKTOP_COMMIT_CN = "ecf7b820832c1ea9d8139651012fe64f67514636"
DESKTOP_RELEASE_CN = 1796233767233
BUDDY_APP_ID = "cb_y5Dy46tPQGGWtueMxXbe"
BUDDY_APP_NAME = "企鹅教师助手"
BEIJING = datetime.timezone(datetime.timedelta(hours=8))

MANUAL_TASK_CODES = {"wb_finder_follow", "wb_wechat_oa_subscribe_task"}
HANDLED_TASK_CODES = {"Buddy_APP_Click", "Buddy_App", "Buddy_App_QQ", "first_buddy"}


# ---------- 查询 ----------


def _as_int(value) -> str:
    """把 859.52000188 这类数值取整成 860；缺失或无法解析时返回"未知"，不要伪装成 0。"""
    if value is None or isinstance(value, bool):
        return "未知"
    try:
        return str(int(round(float(value))))
    except (TypeError, ValueError):
        return "未知"


def _credit_delta(before, after) -> int | None:
    """两次积分合计的净变化；任一值未知时返回 None。"""
    try:
        return int(after) - int(before)
    except (TypeError, ValueError):
        return None


def query_credits(api: Api) -> dict:
    """查询积分。优先用 CreditGroups（带官方分类名），兼容只有 Packages 的旧响应。"""
    payload = api.post_json("/billing/meter/get-user-resource-summary", json={}, timeout=20)
    data = payload.get("data") or {}
    groups: list[dict] = []
    for group in data.get("CreditGroups") or []:
        groups.append(
            {
                "name": str(group.get("Name") or group.get("Kind") or "积分"),
                "remain": _as_int(group.get("CycleRemainCapacity")),
                "total": _as_int(group.get("CycleTotalCapacity")),
            }
        )
    if not groups:
        for package in data.get("Packages") or []:
            groups.append(
                {
                    "name": str(package.get("CapacityUnit") or "积分"),
                    "remain": _as_int(package.get("CycleRemainCapacity")),
                    "total": _as_int(package.get("CycleTotalCapacity")),
                }
            )
    visible = [group for group in groups if group["total"] != "0"] or groups
    text = "；".join("%s %s/%s" % (g["name"], g["remain"], g["total"]) for g in visible) or "无套餐数据"
    return {
        "text": text,
        "paid": data.get("IsPaidUser"),
        "groups": groups,
        "total": _as_int(data.get("TotalCredits")),
    }


def query_usage(api: Api) -> str:
    payload = api.post_json("/billing/meter/get-user-resource", json={}, timeout=20)
    data = ((payload.get("data") or {}).get("Response") or {}).get("Data") or {}
    if not data:
        return "用量数据延迟2-3小时"
    return "资源%s项/总用量%s" % (data.get("TotalCount", "?"), data.get("TotalDosage", "?"))


def _get_json_retry(api: Api, path: str, tries: int = 3, timeout: int = 20) -> dict:
    """读接口瞬时失败时短暂重试，仍失败返回空 dict。"""
    payload: dict = {}
    for index in range(max(1, tries)):
        payload = api.get_json(path, timeout=timeout)
        if payload and payload.get("code") in (0, None):
            return payload
        if index + 1 < tries:
            time.sleep(1.5)
    return payload


def _task_rows(api: Api) -> list[dict]:
    return [task for task in api.tasks() if isinstance(task, dict) and task.get("task_code")]


def _find_task(api: Api, code: str) -> dict:
    for task in _task_rows(api):
        if task.get("task_code") == code:
            return task
    return {}


def _progress(row: dict) -> tuple[int, int]:
    progress = row.get("progress") or {}
    current = progress.get("current")
    target = progress.get("target")
    try:
        return int(current or 0), int(target or 0)
    except (TypeError, ValueError):
        return 0, 0


# ---------- 每日活跃 ----------


def _heatmap_today_score(api: Api) -> int | None:
    payload = _get_json_retry(api, "/v2/activity/growth/heatmap", tries=2)
    cells = (payload.get("data") or {}).get("cells") or []
    today = datetime.datetime.now(BEIJING).date().isoformat()
    for cell in cells:
        if str(cell.get("date", ""))[:10] == today:
            try:
                return int(cell.get("score") or 0)
            except (TypeError, ValueError):
                return 0
    return None


def _daily_activity_event(api: Api) -> dict:
    now = int(time.time() * 1000)
    conv_id = str(uuid.uuid4())
    request_id = "%012x%s" % (now, uuid.uuid4().hex[:20])
    return {
        "eventCode": "chat_request_send",
        "timestamp": now,
        "reportDelay": 0,
        "mode": "craft",
        "conversationId": conv_id,
        "requestId": request_id,
        "inputLength": 12,
        "requestModelId": "deepseek-v4-flash",
        "requestModelName": "DeepSeek V4 Flash",
        "isPlan": False,
        "isAutoExecuteTerminal": False,
        "isAutoModify": False,
        "codebaseEnable": False,
        "maxToken": 0,
        "maxSteps": 0,
        "temperature": 0,
        "maxRetries": 0,
        "mentionContexts": [],
        "knowledgeId": [],
        "knowledgeName": [],
        "codebaseId": "",
        "mentionContextCount": 0,
        "command": "",
        "expertId": "",
        "recommendId": "",
        "skillId": "",
        "skillCount": 0,
        "totalCount": 0,
        "fileUri": "",
        "presentAt": now,
        "traceId": "",
        "rootRequestId": request_id,
        "parentConversationId": conv_id,
        "agentName": "default",
        "agentType": "conversation",
        "userId": api.uid,
    }


def _report_codebuddy_event(api: Api, events: list[dict]) -> int:
    session = requests.Session()
    session.trust_env = False
    headers = {
        "Authorization": api.session.headers.get("Authorization", ""),
        "Content-Type": "application/json",
        "Accept": "application/json, text/plain, */*",
        "Origin": CBDOMAIN,
        "Referer": CBDOMAIN + "/",
        "User-Agent": WORKBUDDY_UA_CN,
        "X-User-Id": api.uid,
        "X-Domain": "copilot.tencent.com",
    }
    try:
        response = session.post(
            CBDOMAIN + "/v2/report", json=events, headers=headers, timeout=20, verify=False
        )
        return response.status_code
    except Exception:
        return 0


def t_daily_activity(api: Api, log) -> None:
    """点亮成长中心活跃连登：先查热力图，已计分就跳过；未计分补事件，仍为 0 再补真实对话。"""
    score = _heatmap_today_score(api)
    if score and score > 0:
        log("  每日活跃: 今日已点亮")
        return
    status = _report_codebuddy_event(api, [_daily_activity_event(api)])
    if status not in (200, 201):
        log("  每日活跃: 上报失败 HTTP %s" % status)
        return
    time.sleep(2.5)
    score = _heatmap_today_score(api)
    if score and score > 0:
        log("  每日活跃: 已点亮（%s 分）" % score)
        return
    conversation_id, text = api.webchat("activity", "你好，回答OK即可")
    if not conversation_id or not text:
        log("  每日活跃: 补真实对话未成功，下轮重试")
        return
    time.sleep(3)
    score = _heatmap_today_score(api)
    if score and score > 0:
        log("  每日活跃: 已点亮（%s 分）" % score)
    else:
        log("  每日活跃: 尚未确认计分，下轮重试")


# ---------- 云端任务 ----------


def t_sign(api: Api, log) -> dict:
    payload = api.post_json("/v2/billing/meter/daily-checkin", json={}, timeout=20)
    if payload.get("code") in (0, 200):
        data = payload.get("data") or {}
        log("  签到成功 +%s积分 连签%s天" % (data.get("credit", "?"), data.get("streak_days", "?")))
        return data
    if api.last_status == 401:
        log("  签到失败：登录已失效（HTTP 401）")
        return {}
    if not payload:
        log("  签到未确认：接口无响应（HTTP %s）" % (api.last_status or "未知"))
        return {}
    log("  签到: %s" % (str(payload.get("msg", ""))[:40] or "已签到"))
    return {}


def t_accept_all(api: Api, log) -> None:
    todo = [task.get("task_code") for task in _task_rows(api) if task.get("accept_status") == "not_accepted"]
    if todo:
        api.post_json(
            "/v2/activity/growth/tasks/accept", json={"task_codes": todo}, timeout=20
        )
        log("  已接受任务: %s" % ",".join(todo))


def derive_id(uid: str, salt: str) -> str:
    return hashlib.sha256(("%s:%s" % (salt, uid)).encode()).hexdigest()[:36]


def desktop_fingerprint(uid: str, nick: str) -> dict:
    """桌面端事件公共指纹，版本口径对齐 5.12.3。"""
    now = int(time.time() * 1000)
    return {
        "timezone": "Asia/Shanghai",
        "reportDelay": 2000,
        "userId": uid,
        "username": nick,
        "userNickname": nick,
        "product": "SaaS",
        "releaseDate": DESKTOP_RELEASE_CN,
        "commit": DESKTOP_COMMIT_CN,
        "qimei36": derive_id(uid, "qimei"),
        "ideName": "WorkBuddy",
        "ideType": "WorkBuddy",
        "ideVersion": DESKTOP_VERSION_CN,
        "machineId": derive_id(uid, "machine"),
        "sessionId": derive_id(uid, "session"),
        "extName": "workbuddy-desktop",
        "extVersion": DESKTOP_VERSION_CN,
        "os": "win32",
        "arch": "x64",
        "osVersion": "10.0.28000",
        "cpuModel": "11th Gen Intel(R) Core(TM) i5-11320H @ 3.20GHz",
        "cpuCores": 8,
        "memorySize": 16,
        "timestamp": now,
        "presentAt": now,
    }


def _report_desktop_events(api: Api, events: list[dict]) -> int:
    fingerprint = desktop_fingerprint(api.uid, api.nick)
    payload = []
    for event in events:
        row = dict(fingerprint)
        row.update(event)
        payload.append(row)
    headers = {
        "Authorization": api.session.headers.get("Authorization", ""),
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json;charset=UTF-8",
        "User-Agent": WORKBUDDY_UA_CN,
        "X-Domain": "copilot.tencent.com",
        "X-Product": "SaaS",
        "X-Request-ID": "%012x%s" % (int(time.time() * 1000), uuid.uuid4().hex[:20]),
        "X-User-Id": api.uid,
    }
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(
            DESKTOP_BASE + "/v2/report", json=payload, headers=headers, timeout=20, verify=False
        )
        return response.status_code
    except Exception:
        return 0


def desktop_buddy5_sequence() -> list[dict]:
    """进入真实 Buddy 应用的 5 条桌面埋点事件链。"""
    events = []

    def add(code: str, extra: dict) -> None:
        row = {
            "eventCode": code,
            "mode": "LOCAL",
            "buddyId": BUDDY_APP_ID,
            "buddyName": BUDDY_APP_NAME,
        }
        row.update(extra)
        events.append(row)

    add("buddyapp_discover_click", {})
    add("buddyapp_show", {"elementId": BUDDY_APP_ID, "elementName": BUDDY_APP_NAME, "position": 2})
    add(
        "buddyapp_enter_click",
        {"elementId": BUDDY_APP_ID, "elementName": BUDDY_APP_NAME, "position": 2, "isFirstPage": True},
    )
    add("buddyapp_auth_confirm_click", {"elementId": BUDDY_APP_ID, "elementName": BUDDY_APP_NAME})
    add("buddyapp_bindaccount_skip_click", {"elementId": BUDDY_APP_ID, "elementName": BUDDY_APP_NAME})
    return events


def _buddy_app_codes(tasks: list[dict]) -> list[str]:
    """从当前任务清单中提取 Buddy 应用类任务（含动态下发的发现应用任务）。"""
    fixed = {"Buddy_App", "Buddy_App_QQ", "Buddy_APP_Click"}
    codes: list[str] = []
    for task in tasks:
        code = str(task.get("task_code") or "").strip()
        if not code or code in codes:
            continue
        blob = " ".join(
            str(task.get(key) or "") for key in ("title", "task_desc", "description")
        )
        if code in fixed or "发现应用" in blob or "Buddy 应用" in blob or "Buddy应用" in blob:
            codes.append(code)
    return codes


def _buddy_app_label(code: str) -> str:
    return {
        "Buddy_APP_Click": "体验发现应用",
        "Buddy_App": "进入 Buddy 应用",
        "Buddy_App_QQ": "企鹅教师助手",
    }.get(code, code)


def t_buddy_apps(api: Api, log) -> None:
    rows = _task_rows(api)
    for code in _buddy_app_codes(rows):
        row = next((item for item in rows if item.get("task_code") == code), {})
        label = _buddy_app_label(code)
        status = row.get("accept_status", "")
        if status in ("completed", "claimed"):
            continue
        if status == "not_accepted":
            api.post_json(
                "/v2/activity/growth/tasks/accept", json={"task_codes": [code]}, timeout=20
            )
            time.sleep(1.5)
        report_status = _report_desktop_events(api, desktop_buddy5_sequence())
        if not (200 <= report_status < 300):
            log("  %s: 上报失败 HTTP %s" % (label, report_status))
            continue
        time.sleep(4)
        after = _find_task(api, code)
        current, target = _progress(after)
        log("  %s: 已上报，回读 %s %s/%s" % (label, after.get("accept_status", "?"), current, target))
        if after.get("accept_status") == "completed":
            api.claim(code)


def t_first_buddy(api: Api, log) -> None:
    row = _find_task(api, "first_buddy")
    if not row:
        return
    if row.get("accept_status") in ("completed", "claimed"):
        return
    result = api.post_json("/v2/activity/growth/buddy/first", json={}, timeout=20)
    if result.get("code") == 0:
        log("  首只Buddy: 领取成功")
    else:
        log("  首只Buddy: %s" % (str(result.get("msg", ""))[:40] or "领取失败"))


# ---------- 互动玩法 ----------


def t_badges(api: Api, log) -> None:
    data = api.get_json("/v2/activity/growth/badges", timeout=20).get("data") or {}
    badges = data.get("badges", data.get("list", []))
    earned = sum(1 for badge in badges if isinstance(badge, dict) and badge.get("earned"))
    log("  徽章: %s个" % earned)


def t_lottery(api: Api, log) -> None:
    payload = api.get_json("/v2/activity/growth/lottery/chances", timeout=20)
    data = payload.get("data") or {}
    chances = data.get("balance", data.get("chances", data.get("remaining", 0))) or 0
    if chances <= 0:
        log("  抽奖: 无次数")
        return
    won = []
    for index in range(int(chances)):
        if index > 0:
            time.sleep(2)
        result = api.post_json(
            "/v2/activity/growth/lottery/draw",
            json={"client_token": "draw-" + str(uuid.uuid4())},
            timeout=20,
        )
        if result.get("code") == 0:
            data = result.get("data") or {}
            won.append(str(data.get("prize_name", data.get("name", "?"))))
        else:
            log("  抽奖失败: %s" % str(result.get("msg", ""))[:40])
            break
    log("  抽奖: %s" % ("、".join(won) if won else "无结果"))


def t_blindbox(api: Api, log) -> None:
    quota = api.get_json("/v2/activity/growth/buddy/quota", timeout=20).get("data") or {}
    affordable = quota.get("affordable", 0) or 0
    if affordable <= 0:
        log("  盲盒: 能量不足 (%s/10)" % quota.get("balance", "?"))
        return
    got = []
    for _ in range(min(affordable, 5)):
        result = api.post_json("/v2/activity/growth/buddy/open", json={"count": 1}, timeout=20)
        if result.get("code") != 0:
            break
        results = (result.get("data") or {}).get("results") or []
        if results:
            item = results[0]
            instance = item.get("instance", {})
            template = item.get("template", {})
            got.append(
                "%s(%s)"
                % (
                    instance.get("name", template.get("name", "?")),
                    instance.get("rarity", template.get("rarity", "")),
                )
            )
        time.sleep(1.5)
    log("  盲盒: %s" % ("、".join(got) if got else "开启失败"))


def t_buddy_info(api: Api, log) -> None:
    payload = api.get_json("/v2/activity/growth/buddy/info", timeout=20)
    if payload.get("code") == 0:
        buddy = (payload.get("data") or {}).get("buddy") or (payload.get("data") or {})
        log(
            "  Buddy: %s (%s)%s"
            % (
                buddy.get("name", "?"),
                buddy.get("rarity", ""),
                ", " + buddy.get("personality") if buddy.get("personality") else "",
            )
        )


def _read_travel_status(api: Api, log) -> tuple[dict, str] | tuple[None, str]:
    payload = _get_json_retry(api, "/v2/activity/growth/buddy/travel/status")
    if not payload or payload.get("code") not in (0, None):
        log("  旅行: 状态获取失败（下次重试）")
        return None, ""
    data = payload.get("data") or {}
    state = str(data.get("state") or "").strip().lower()
    if state not in ("idle", "traveling", "arrived"):
        log("  旅行: 状态无法识别(%s)，跳过" % (state or "空"))
        return None, ""
    return data, state


def t_travel(api: Api, log) -> None:
    data, state = _read_travel_status(api, log)
    if data is None:
        return
    if state == "arrived":
        record_id = data.get("record_id")
        if record_id in (None, "", 0):
            log("  旅行: 已到达但缺少 record_id，跳过")
            return
        result = api.post_json(
            "/v2/activity/growth/buddy/travel/claim",
            json={"record_id": record_id},
            timeout=20,
        )
        reward = (result.get("data") or {}).get("reward_credit")
        if result.get("code") == 0 and reward is not None:
            log("  旅行: 领取礼物 +%s积分" % reward)
        else:
            log("  旅行: 领取未确认 %s" % (str(result.get("msg", ""))[:40] or "无回执"))
            return
        data, state = _read_travel_status(api, log)
        if data is None:
            return
        if state != "idle":
            log("  旅行: 领取后状态为 %s，跳过出发" % state)
            return
    if state == "traveling":
        remain = max(0, (data.get("arrive_at", 0) - data.get("server_now", 0)) // 60)
        log("  旅行: 旅行中，约%s分钟后到达" % remain)
        return
    if data.get("daily_limit_reached"):
        log("  旅行: 今日次数已用尽")
        return
    config = _get_json_retry(api, "/v2/activity/growth/buddy/travel/config")
    locations = (config.get("data") or {}).get("locations") or []
    if not locations:
        log("  旅行: 无目的地或配置读取失败")
        return
    result = api.post_json(
        "/v2/activity/growth/buddy/travel/depart",
        json={"location_id": locations[0].get("id")},
        timeout=20,
    )
    if result.get("code") == 0:
        payload = result.get("data") or {}
        remain = max(0, (payload.get("arrive_at", 0) - payload.get("server_now", 0)) // 3600)
        log("  旅行: 已出发，约%s小时后到达" % remain)
    else:
        log("  旅行: 出发失败 %s" % (str(result.get("msg", ""))[:40] or "无回执"))


def t_redeem(api: Api, log, streak_payload: dict | None = None) -> None:
    streak_payload = streak_payload or {}
    status = streak_payload.get("redemption_status") or {}
    tiers = [("7d", 7, "入门"), ("14d", 14, "进阶"), ("28d", 28, "巅峰")]
    for tier, need, label in tiers:
        tier_status = str(status.get("tier_%s_status" % tier) or "").strip().lower()
        if tier_status in ("claimed", "locked"):
            continue
        result = api.post_json(
            "/v2/activity/growth/redeem",
            json={"tier": tier, "client_token": "redeem-" + tier + "-" + str(uuid.uuid4())},
            timeout=20,
        )
        code = result.get("code", -1)
        if code == 0:
            data = result.get("data") or {}
            log(
                "  兑换%s档: +%s积分 +%s能量 +%s抽奖"
                % (label, data.get("credit_granted", 0), data.get("energy_granted", 0), data.get("chances_granted", 0))
            )
        elif code == 409:
            continue
        elif not result:
            log("  兑换%s档: 请求失败" % label)


def t_gift_compensation(api: Api, log) -> None:
    gift = api.post_json("/billing/meter/claim-gift", json={}, timeout=15)
    if gift.get("code") == 0:
        log("  新手礼包: +%s积分" % (gift.get("data") or {}).get("credit", "?"))
    compensation = api.post_json("/billing/meter/claim-compensation", json={}, timeout=15)
    if compensation.get("code") == 0:
        log("  补偿领取: +%s积分" % (compensation.get("data") or {}).get("credit", "?"))


def t_makeup(api: Api, log) -> None:
    heatmap = _get_json_retry(api, "/v2/activity/growth/heatmap", tries=2)
    cells = (heatmap.get("data") or {}).get("cells") or []
    streak_payload = _get_json_retry(api, "/v2/activity/growth/streak", tries=2).get("data") or {}
    cards = streak_payload.get("makeup_cards") or {}
    balance = cards.get("balance", 0) or 0
    yesterday = (datetime.datetime.now(BEIJING).date() - datetime.timedelta(days=1)).isoformat()
    missed = None
    for cell in cells:
        if str(cell.get("date", ""))[:10] == yesterday and not cell.get("score", 0):
            missed = yesterday
            break
    if missed and balance > 0:
        result = api.post_json(
            "/v2/activity/growth/makeup-cards/use",
            json={"target_date": missed},
            timeout=20,
        )
        log("  补签%s: %s" % (missed, "成功，连签保住" if result.get("code") == 0 else str(result.get("msg", ""))[:40]))
    elif missed:
        log("  昨日(%s)漏签但无补签卡" % missed)
    else:
        log("  无漏签，无需补签")


def _sync_subscribe_tasks(api: Api, log) -> None:
    """同步公众号/视频号关注状态，已达标由服务端转为完成态。"""
    payload = _get_json_retry(api, "/v2/activity/growth/subscribe-task/status", tries=2)
    data = payload.get("data") or {}
    for item in data.values():
        if not isinstance(item, dict):
            continue
        code = str(item.get("task_code") or "")
        if code and str(item.get("task_status") or "") == "completed":
            api.claim(code)


def t_other_tasks(api: Api, log) -> None:
    _sync_subscribe_tasks(api, log)
    rows = _task_rows(api)
    handled = HANDLED_TASK_CODES | MANUAL_TASK_CODES | set(_buddy_app_codes(rows))
    for task in rows:
        code = str(task.get("task_code") or "")
        status = task.get("accept_status")
        if not code or status in ("claimed", "completed"):
            continue
        title = str(task.get("title") or "")
        if code in MANUAL_TASK_CODES:
            log("  需手动: %s %s — 在微信关注公众号/视频号满 24 小时后自动领奖" % (code, title))
            continue
        if code in handled:
            continue
        description = str(task.get("task_desc", task.get("description", "")) or "")
        log("  未覆盖任务: %s %s (%s) — 请反馈更新脚本" % (code, title, description[:50]))


# ---------- 单账号全流程 ----------


def run_account(index: int, token: str, query_only: bool = False) -> dict:
    api = Api(token)
    tag = "账号%d" % index

    def log(message: str) -> None:
        print("[%s][%s] %s" % (time.strftime("%H:%M:%S"), tag, message), flush=True)

    summary = {
        "index": index,
        "done": 0,
        "total": 0,
        "rest": [],
        "level": "?",
        "energy": "?",
        "streak": "?",
        "credits": "?",
    }
    log("")
    log("昵称: %s" % api.nick)

    profile_payload = api.get_json("/v2/activity/growth/profile")
    if api.last_status == 401:
        log("  登录已失效（HTTP 401）：该账号的 Token 已被服务端撤销，需重新登录后更新")
        summary["auth_failed"] = True
        return summary
    profile = (profile_payload.get("data") or {})

    credit_info = query_credits(api)
    usage = query_usage(api)
    energy = (api.get_json("/v2/activity/growth/energy").get("data") or {}).get("balance")
    streak_payload = api.get_json("/v2/activity/growth/streak").get("data") or {}
    streak = streak_payload.get("streak") or {}
    log(
        "积分: 合计%s（%s）%s"
        % (credit_info["total"], credit_info["text"], " [付费]" if credit_info["paid"] else "")
    )
    log("用量: %s" % usage)
    try:
        cells = (api.get_json("/v2/activity/growth/heatmap", timeout=20).get("data") or {}).get("cells") or []
        signed = sum(1 for cell in cells if isinstance(cell, dict) and cell.get("score", 0) > 0)
    except Exception:
        signed = "?"
    log(
        "成长: 等级%s 连签%s天 能量%s 累签%s天"
        % (profile.get("level", "?"), streak.get("days", "?"), energy, signed)
    )
    summary.update(
        {
            "level": profile.get("level", "?"),
            "energy": energy,
            "streak": streak.get("days", "?"),
            "credits": credit_info["total"],
            "credit_groups": credit_info["groups"],
        }
    )
    if query_only:
        return summary

    log("  -- 每日活跃 --")
    t_daily_activity(api, log)

    log("  -- 云端任务 --")
    t_first_buddy(api, log)
    t_accept_all(api, log)
    sign = t_sign(api, log)
    if sign:
        summary.update({"sign_credit": sign.get("credit", "?"), "sign_streak": sign.get("streak_days", "?")})
    t_buddy_apps(api, log)

    log("  -- 活动任务 --")
    campaign.run(api, log)

    log("  -- 互动玩法 --")
    t_badges(api, log)
    t_lottery(api, log)
    t_blindbox(api, log)
    t_buddy_info(api, log)
    t_travel(api, log)
    t_redeem(api, log, streak_payload)
    t_gift_compensation(api, log)
    t_makeup(api, log)
    t_other_tasks(api, log)

    log("  -- 领奖 --")
    claimed = 0
    for task in _task_rows(api):
        if task.get("accept_status") == "completed":
            api.claim(task.get("task_code", ""))
            claimed += 1
            time.sleep(1)
    if claimed == 0:
        log("   无待领奖励")

    all_tasks = _task_rows(api)
    done = sum(1 for task in all_tasks if task.get("accept_status") in ("claimed", "completed"))
    rest = [
        task.get("task_code")
        for task in all_tasks
        if task.get("accept_status") not in ("claimed", "completed")
    ]
    profile = api.get_json("/v2/activity/growth/profile").get("data") or {}
    summary.update({"done": done, "total": len(all_tasks), "rest": rest, "level": profile.get("level", "?")})
    log(
        "完成%s/%s 等级%s 剩余: %s"
        % (done, len(all_tasks), profile.get("level", "?"), ", ".join(rest) if rest else "无")
    )
    after_credits = query_credits(api)
    if after_credits["total"] not in (None, "?", "未知"):
        summary["credits"] = after_credits["total"]
    if after_credits["groups"]:
        summary["credit_groups"] = after_credits["groups"]
    gain = _credit_delta(credit_info["total"], after_credits["total"])
    if gain is not None:
        summary["credit_gain"] = gain
        try:
            sign_value = int(summary.get("sign_credit"))
        except (TypeError, ValueError):
            sign_value = None
        if sign_value is not None:
            summary["activity_credit"] = gain - sign_value
        log(
            "  积分: 本次净增 %+d（签到 %s，活动 %s）"
            % (
                gain,
                "+%d" % sign_value if sign_value is not None else "未知",
                "%+d" % (gain - sign_value) if sign_value is not None else "未知",
            )
        )
    return summary
