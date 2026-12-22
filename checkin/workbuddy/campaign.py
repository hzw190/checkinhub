#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy 运营活动任务：代码走 /portal/activity/* 接口，当前仅保留仍开放的星巴克协作。"""

from __future__ import annotations

import hashlib
import json
import os
import time
import uuid
from urllib.parse import urlparse

import requests

CAMPAIGN_BASE = "https://www.codebuddy.cn"
CAMPAIGN_GAP = 3
CAMPAIGN_POLL = 6
CAMPAIGN_SLOW_GAP = 10
CAMPAIGN_SLOW_POLL = 6
CAMPAIGN_CLAIM_GAP = 4
CAMPAIGN_CLAIM_POLL = 5

CAMPAIGN_SPECS = [
    {
        "code": "campaign_starbucks_2026",
        "label": "星巴克协作",
        "page": {
            "pageURL": "subpackages/secondary/starbucks-activity-428/index",
            "pageName": "starbucks_activity",
        },
        "tasks": [
            {"task": "ai_chat", "label": "与 AI 对话3次", "kind": "chat", "times": 3, "credit": 100},
            {"task": "expert", "label": "召唤专家并对话", "kind": "expert", "credit": 100},
            {"task": "app", "label": "解锁 App 强大能力", "kind": "app", "credit": 100},
        ],
    },
]

MP_REPORT_HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "X-Client-Product": "workbuddy-mp",
    "X-Client-Version": "2.4.0",
    "X-Client-Platform": "mp-weixin",
    "X-Platform": "wechatmp",
}
MP_EXPERT_CATEGORY = "16-BackToSchool"
MP_EXPERT_FALLBACK = {"WorkspaceBuilder": "工作台搭建师"}

CAMPAIGN_APP_HOST = "https://copilot.tencent.com"
CAMPAIGN_APP_BOOT = 120
CAMPAIGN_APP_WAIT = 30
CAMPAIGN_APP_POLL = 5
CAMPAIGN_APP_PROMPT = '你只需要回复"Hi"'
CAMPAIGN_APP_BOX_DOMAINS = (
    "tencent.com",
    "codebuddy.cn",
    "workbuddy.cn",
    "workbuddy.agentos-worker.net",
)
CAMPAIGN_APP_SUCCESS_STOP_REASONS = ("end_turn",)

_CAMPAIGN_APP_PENDING_CLEANUP: list[dict] = []


def _headers(api) -> dict:
    headers = dict(MP_REPORT_HEADERS)
    headers["Authorization"] = api.session.headers.get("Authorization", "")
    if api.uid:
        headers["X-User-Id"] = api.uid
    return headers


def _call(api, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    session = requests.Session()
    session.trust_env = False
    try:
        if method == "GET":
            response = session.get(
                CAMPAIGN_BASE + path, headers=_headers(api), timeout=20, verify=False
            )
        else:
            response = session.post(
                CAMPAIGN_BASE + path, headers=_headers(api), json=body or {}, timeout=20, verify=False
            )
        payload = response.json() if response.content else {}
        return response.status_code, payload if isinstance(payload, dict) else {}
    except Exception:
        return 0, {}


def campaign_tasks(api, camp: str, log=None) -> dict:
    status, payload = _call(api, "GET", "/portal/activity/tasks?activity_code=" + camp)
    code = (payload or {}).get("code")
    if status != 200 or code not in (None, 0):
        if log:
            log("  活动任务读取失败[%s]: HTTP %s %s" % (camp, status, str(payload)[:80]))
        return {}
    data = (payload or {}).get("data") or {}
    progress = {row.get("task_code"): row for row in (data.get("progress") or []) if isinstance(row, dict)}
    rows = {}
    for task in data.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        task_code = task.get("task_code")
        if not task_code:
            continue
        row = progress.get(task_code) or {}
        rows[task_code] = {
            "target": task.get("target_count") or 0,
            "progress": row.get("progress") or 0,
            "completed_at": row.get("completed_at"),
            "claimed_at": row.get("claimed_at"),
            "need_view": task.get("need_view"),
            "credit": task.get("reward_credit") or 0,
        }
    return rows


def _view(api, camp: str, task: str) -> None:
    _call(api, "POST", "/portal/activity/tasks/%s/viewed?activity_code=%s" % (task, camp))


def _claim(api, camp: str, task: str, log, credit: int = 0) -> bool:
    status, payload = _call(
        api, "POST", "/portal/activity/tasks/%s/claim?activity_code=%s" % (task, camp)
    )
    if not (status == 200 and (payload or {}).get("code") == 0):
        log("    领奖[%s/%s]: 提交失败 HTTP %s %s" % (camp, task, status, str(payload)[:80]))
        return False
    for index in range(CAMPAIGN_CLAIM_POLL):
        if index:
            time.sleep(CAMPAIGN_CLAIM_GAP)
        row = campaign_tasks(api, camp, log).get(task) or {}
        if row.get("claimed_at"):
            log("    领奖[%s/%s]: 已确认 +%s积分" % (camp, task, credit))
            return True
    log("    领奖[%s/%s]: 已提交但未回读到到账，下轮重试" % (camp, task))
    return False


def _poll(api, camp: str, code: str, target: int, tries: int | None = None, gap: float | None = None, log=None) -> int:
    current = 0
    for _ in range(tries if tries is not None else CAMPAIGN_POLL):
        time.sleep(gap if gap is not None else CAMPAIGN_GAP)
        row = campaign_tasks(api, camp, log).get(code) or {}
        current = row.get("progress") or 0
        if row.get("completed_at") or current >= target:
            return max(current, target)
    return current


def _new_conversation_id() -> str:
    return str(uuid.uuid4())


def _new_message_id() -> str:
    return "%012x%s" % (int(time.time() * 1000), uuid.uuid4().hex[:20])


def _mp_machine_id(uid: str) -> str:
    digest = hashlib.md5(("mp:%s" % uid).encode()).hexdigest()
    return "%s-%s-%s-%s-%s" % (
        digest[:8], digest[8:12], digest[12:16], digest[16:20], digest[20:32]
    )


def _mp_base(uid: str, nick: str) -> dict:
    return {
        "timestamp": int(time.time() * 1000),
        "ideType": "WorkBuddy_MP",
        "ideVersion": "2.4.0",
        "extName": "workbuddy-mp",
        "extVersion": "2.4.0",
        "product": "SaaS",
        "ideName": "wx_app_cloud",
        "platform": "mini_program",
        "source": "mini_program",
        "os": "android",
        "osVersion": "14",
        "arch": "arm64",
        "machineId": _mp_machine_id(uid),
        "timezone": "Asia/Shanghai",
        "userId": uid,
        "userNickname": nick,
    }


def _mp_chat_event(uid: str, nick: str, conversation_id: str | None = None, activity_id: str | None = None) -> dict:
    conv_id = conversation_id or _new_conversation_id()
    request_id = _new_message_id()
    event = {
        "eventCode": "chat_request_send",
        "mode": "chat",
        "inputLength": 12,
        "isPlan": False,
        "isAutoExecuteTerminal": False,
        "isAutoModify": False,
        "codebaseEnable": False,
        "maxToken": 0,
        "maxSteps": 500,
        "temperature": 0,
        "maxRetries": 0,
        "mentionContexts": [],
        "knowledgeId": [],
        "knowledgeName": [],
        "codebaseId": "",
        "mentionContextCount": 0,
        "command": "",
        "recommendId": "",
        "skillId": "",
        "skillCount": 0,
        "totalCount": 0,
        "requestId": request_id,
        "traceId": request_id,
        "rootRequestId": request_id,
        "parentConversationId": conv_id,
        "conversationId": conv_id,
        "messageId": "msg-" + request_id[-8:],
        "agentName": "mp",
        "agentType": "main",
        "codebuddy.session_id": conv_id,
        "codebuddy.conversation_request_id": request_id,
    }
    if activity_id:
        event["activityId"] = activity_id
    return event


def _mp_expert_use_events(uid: str, nick: str, expert_id: str, expert_name: str, conv_id: str, activity_id: str | None = None) -> list[dict]:
    request_id = _new_message_id()
    events = [
        {
            "eventCode": "expert_summon_click",
            "id": expert_id,
            "name": expert_id,
            "expertTitle": expert_name,
            "type": MP_EXPERT_CATEGORY,
            "position": 0,
        },
        {
            "eventCode": "expert_summoned",
            "id": expert_id,
            "name": expert_id,
            "expertTitle": expert_name,
        },
        {
            "eventCode": "expert_actual_use",
            "id": expert_id,
            "name": expert_id,
            "expertTitle": expert_name,
            "type": MP_EXPERT_CATEGORY,
            "characterCount": 14,
            "expertType": "builtin",
        },
        {
            "eventCode": "chat_request_send",
            "inputLength": 14,
            "isPlan": False,
            "isAutoExecuteTerminal": False,
            "isAutoModify": False,
            "codebaseEnable": False,
            "maxToken": 0,
            "maxSteps": 500,
            "temperature": 0,
            "maxRetries": 0,
            "mentionContexts": [],
            "knowledgeId": [],
            "knowledgeName": [],
            "codebaseId": "",
            "mentionContextCount": 0,
            "command": "",
            "recommendId": "",
            "skillId": "",
            "skillCount": 0,
            "totalCount": 0,
            "traceId": request_id,
            "rootRequestId": request_id,
            "parentConversationId": conv_id,
            "conversationId": conv_id,
            "messageId": "msg-" + request_id[-8:],
            "agentName": "mp",
            "agentType": "main",
            "expertId": expert_id,
            "expertName": expert_name,
            "codebuddy.session_id": conv_id,
            "codebuddy.conversation_request_id": request_id,
        },
    ]
    if activity_id:
        for event in events:
            event["activityId"] = activity_id
    return events


def _mp_report(api, events: list[dict], env_extra: dict | None = None) -> int:
    base = _mp_base(api.uid, api.nick)
    if env_extra:
        base.update(env_extra)
    payload = []
    for event in events:
        row = dict(base)
        row.update(event)
        payload.append(row)
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(
            CAMPAIGN_BASE + "/v2/report",
            json=payload,
            headers=_headers(api),
            timeout=20,
            verify=False,
        )
        return response.status_code
    except Exception:
        return 0


def _pick_expert(api) -> tuple[str, str]:
    body = {
        "edition_mode": "all,domestic",
        "page": 1,
        "page_size": 20,
        "sort_by": "use_count",
        "sort_order": "desc",
        "categories": [MP_EXPERT_CATEGORY],
        "expert_type": "agent",
    }
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(
            CAMPAIGN_BASE + "/v2/operation-platform/market/expert/list",
            json=body,
            headers={
                "Authorization": api.session.headers.get("Authorization", ""),
                "X-User-Id": api.uid,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            timeout=20,
            verify=False,
        )
        for expert in ((response.json().get("data") or {}).get("experts") or []):
            expert_id = expert.get("expert_id")
            if not expert_id:
                continue
            display = expert.get("display_name_zh") or {}
            name = (display.get("zh") if isinstance(display, dict) else display) or expert_id
            return expert_id, name
    except Exception:
        pass
    for expert_id, name in MP_EXPERT_FALLBACK.items():
        return expert_id, name
    return "", ""


def _app_machine(uid: str) -> str:
    return hashlib.sha1(("workbuddy-app-machine:%s" % (uid or "")).encode()).hexdigest()[:8]


def _app_headers(token: str, uid: str, accept: str = "application/json") -> dict:
    return {
        "Authorization": "Bearer " + (token or ""),
        "X-User-Id": uid,
        "User-Agent": "WorkBuddyApp/2.8.0",
        "X-Client-Version": "2.8.0",
        "X-Client-Product": "workbuddy-app",
        "X-Client-Platform": "android",
        "Accept": accept,
    }


def _app_box_url(raw_url) -> str:
    raw_url = str(raw_url or "").strip().rstrip("/")
    try:
        parsed = urlparse(raw_url)
        host = (parsed.hostname or "").rstrip(".").lower()
        port = parsed.port
    except (TypeError, ValueError):
        return ""
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username
        or parsed.password
        or port not in (None, 443)
    ):
        return ""
    if not any(host == domain or host.endswith("." + domain) for domain in CAMPAIGN_APP_BOX_DOMAINS):
        return ""
    return raw_url


def _app_sse_payload(line):
    if isinstance(line, bytes):
        line = line.decode("utf-8", "replace")
    line = str(line or "").strip()
    if not line or line.startswith(":"):
        return None
    if line.lower().startswith("event:"):
        return {"_event": line.split(":", 1)[1].strip()}
    if line.lower().startswith("data:"):
        line = line.split(":", 1)[1].strip()
    if not line:
        return None
    try:
        payload = json.loads(line)
    except (TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _app_sse_event(event_name: str, data_lines: list[str]):
    event_name = str(event_name or "").strip().lower()
    data = "\n".join(str(line or "") for line in (data_lines or [])).strip()
    if not data and event_name != "error":
        return None
    if data == "[DONE]":
        data = "{}"
    if not data:
        payload = {}
    else:
        try:
            payload = json.loads(data)
        except (TypeError, ValueError):
            return None
    if not isinstance(payload, dict):
        return None
    if event_name:
        payload["_event"] = event_name
    return payload


def _app_terminal(payload):
    if not isinstance(payload, dict):
        return None, None
    event_kind = str(payload.get("_event") or payload.get("event") or "").strip().lower()
    payload_kind = str(payload.get("type") or "").strip().lower()
    if event_kind == "error" or payload_kind == "error" or payload.get("error"):
        return None, "error"
    if "stopReason" in payload:
        reason = payload.get("stopReason")
        if isinstance(reason, str) and reason.strip():
            reason = reason.strip()
            if reason in CAMPAIGN_APP_SUCCESS_STOP_REASONS:
                return reason, None
            return None, reason
    for value in payload.values():
        if isinstance(value, dict):
            reason, error = _app_terminal(value)
            if reason or error:
                return reason, error
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    reason, error = _app_terminal(item)
                    if reason or error:
                        return reason, error
    return None, None


def _app_cleanup(meta: dict, log) -> bool:
    session_id = str(meta.get("id") or meta.get("sessionId") or "")
    token = str(meta.get("token") or "")
    uid = str(meta.get("uid") or "")
    if not session_id:
        return False
    session = requests.Session()
    session.trust_env = False
    attempts = (
        ("POST", CAMPAIGN_APP_HOST + "/v2/as/conversations/%s/delete" % session_id),
        ("DELETE", CAMPAIGN_APP_HOST + "/v2/as/conversations/%s" % session_id),
        ("POST", CAMPAIGN_APP_HOST + "/v2/as/conversations/%s/close" % session_id),
    )
    for method, url in attempts:
        try:
            kwargs = {"headers": _app_headers(token, uid), "timeout": 20, "verify": True}
            if method == "POST":
                kwargs["json"] = {}
            response = session.request(method, url, **kwargs)
            if response.status_code < 300:
                log("    App 会话已清理 %s" % session_id[:12])
                return True
        except Exception:
            continue
    log("    App 会话清理未成功（不影响任务到账）")
    return False


def _app_flush_cleanup(log) -> None:
    while _CAMPAIGN_APP_PENDING_CLEANUP:
        _app_cleanup(_CAMPAIGN_APP_PENDING_CLEANUP.pop(0), log)


def _app_chat(api, log, prompt: str | None = None) -> bool:
    token = (api.session.headers.get("Authorization") or "").replace("Bearer ", "").strip()
    if not token:
        log("    App 对话: 缺少 access token")
        return False
    session = requests.Session()
    session.trust_env = False
    stream = None
    try:
        response = session.post(
            CAMPAIGN_APP_HOST + "/v2/as/conversations/",
            json={"name": "开始新对话", "conversationOrigin": "agents"},
            headers=_app_headers(token, api.uid),
            timeout=60,
            verify=True,
        )
        data = (response.json() or {}).get("data") or {}
        session_info = data.get("session") or {}
        box = session_info.get("boxUrl") or ""
        box_token = session_info.get("token") or ""
        if not box or not box_token:
            log("    App 对话: 建会话失败 HTTP %s %s" % (response.status_code, str(response.text)[:80]))
            return False
        box = _app_box_url(box)
        if not box:
            log("    App 对话: 建会话失败，boxUrl 不是受信任的 HTTPS 官方域名")
            return False
        _CAMPAIGN_APP_PENDING_CLEANUP.append(
            {
                "id": session_info.get("id") or session_info.get("conversationId") or session_info.get("sessionId") or "",
                "token": box_token,
                "uid": api.uid,
            }
        )
        info = {
            "ideType": "WorkBuddy_APP",
            "ideName": "app_cloud",
            "ideVersion": "2.8.0",
            "extName": "WorkBuddy_APP",
            "extVersion": "2.8.0",
            "machineId": _app_machine(api.uid),
            "userId": api.uid,
            "userNickname": api.nick,
        }
        meta = {"codebuddy.ai": {"telemetryClientInfo": info}}
        span = uuid.uuid4().hex[:16]
        body = {
            "initialize": {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": 1,
                    "clientCapabilities": {},
                    "clientInfo": {"name": "WorkBuddyApp", "version": "2.8.0"},
                },
            },
            "sessionNew": {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "session/new",
                "params": {"cwd": "/workspace", "mcpServers": [], "_meta": meta},
            },
            "prompt": {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "session/prompt",
                "params": {"prompt": [{"type": "text", "text": prompt or CAMPAIGN_APP_PROMPT}], "_meta": meta},
            },
        }
        headers = _app_headers(box_token, api.uid, "application/json, text/event-stream")
        headers.update(
            {
                "Content-Type": "application/json",
                "X-Span-Id": span,
                "X-Client-Request-Id": "sse_" + uuid.uuid4().hex[:10],
                "Traceparent": "00-%s-%s-01" % (uuid.uuid4().hex, span),
            }
        )
        stream = session.post(
            box + "/acp/bootstrap?includeUserEcho=true",
            json=body,
            headers=headers,
            stream=True,
            timeout=CAMPAIGN_APP_BOOT,
            verify=True,
        )
        if stream.status_code != 200 or not stream.headers.get("Acp-Connection-Id"):
            log("    App 对话: bootstrap 失败 HTTP %s" % stream.status_code)
            return False
        deadline = time.time() + CAMPAIGN_APP_BOOT
        event_name = ""
        data_lines: list[str] = []

        def finish_event():
            nonlocal event_name, data_lines
            payload = _app_sse_event(event_name, data_lines)
            event_name = ""
            data_lines = []
            return _app_terminal(payload)

        for line in stream.iter_lines(decode_unicode=True):
            if time.time() > deadline:
                log("    App 对话: 超时，未收到有效 stopReason")
                return False
            if isinstance(line, bytes):
                line = line.decode("utf-8", "replace")
            text = str(line or "")
            if not text.strip():
                reason, error = finish_event()
                if error:
                    log("    App 对话: 失败 %s" % str(error)[:60])
                    return False
                if reason:
                    return True
                continue
            if text.startswith(":"):
                continue
            if text.lower().startswith("event:"):
                event_name = text.split(":", 1)[1].strip()
                continue
            if text.lower().startswith("data:"):
                data_lines.append(text.split(":", 1)[1].lstrip())
                continue
            payload = _app_sse_payload(text)
            if payload is None:
                continue
            reason, error = _app_terminal(payload)
            if error:
                log("    App 对话: 失败 %s" % str(error)[:60])
                return False
            if reason:
                return True
        reason, error = finish_event()
        if error:
            log("    App 对话: 失败 %s" % str(error)[:60])
            return False
        if reason:
            return True
        log("    App 对话: 流在 stopReason 前结束")
        return False
    except Exception as exc:
        log("    App 对话: 异常 %s" % type(exc).__name__)
        return False
    finally:
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass
        session.close()


def _fire(api, spec: dict, task: dict, log) -> bool:
    kind = task.get("kind")
    page = spec.get("page") or None
    if kind == "app":
        if os.environ.get("WORKBUDDY_SKIP_CAMPAIGN_APP", "").strip().lower() in ("1", "true", "yes", "on"):
            log("    %s: 已按配置跳过 App 对话" % task["label"])
            return False
        return _app_chat(api, log)
    if kind == "chat":
        return _mp_report(api, [_mp_chat_event(api.uid, api.nick, None)], env_extra=page) == 200
    if kind == "expert":
        expert_id = task.get("expert_id")
        expert_name = task.get("expert_name")
        if not expert_id:
            expert_id, expert_name = _pick_expert(api)
        if not expert_id:
            log("    %s: 取不到专家 ID，跳过" % task["label"])
            return False
        return _mp_report(
            api,
            _mp_expert_use_events(api.uid, api.nick, expert_id, expert_name, _new_conversation_id()),
            env_extra=page,
        ) == 200
    return False


def run(api, log) -> int:
    gained = 0
    for spec in CAMPAIGN_SPECS:
        camp = spec["code"]
        rows = campaign_tasks(api, camp, log)
        if not rows:
            log("  %s: 活动任务未下发或已结束" % spec["label"])
            continue
        spec_tasks = spec["tasks"]
        if all((rows.get(task["task"]) or {}).get("claimed_at") for task in spec_tasks):
            log("  %s: 全部已领奖 %d/%d" % (spec["label"], len(spec_tasks), len(spec_tasks)))
            continue
        log("  %s（%s）" % (spec["label"], camp))
        for task in spec_tasks:
            code = task["task"]
            label = task["label"]
            row = rows.get(code) or {}
            if not row:
                log("    %s: 未下发，跳过" % label)
                continue
            target = row.get("target") or task.get("times") or 1
            if row.get("claimed_at"):
                log("    %s: 已领奖" % label)
                continue
            if not row.get("completed_at"):
                if row.get("need_view", True):
                    _view(api, camp, code)
                current = row.get("progress") or 0
                kind = task.get("kind")
                if kind == "app":
                    if current < target:
                        if not _fire(api, spec, task, log):
                            log("    %s: 触发失败，下轮重试" % label)
                            _app_flush_cleanup(log)
                            continue
                        _poll(
                            api,
                            camp,
                            code,
                            target,
                            tries=max(2, CAMPAIGN_APP_WAIT // CAMPAIGN_APP_POLL),
                            gap=CAMPAIGN_APP_POLL,
                            log=log,
                        )
                        _app_flush_cleanup(log)
                else:
                    for _ in range(max(1, target - current)):
                        if current >= target:
                            break
                        if not _fire(api, spec, task, log):
                            break
                        current = _poll(api, camp, code, target, log=log)
                    if current < target:
                        current = _poll(
                            api,
                            camp,
                            code,
                            target,
                            tries=CAMPAIGN_SLOW_POLL,
                            gap=CAMPAIGN_SLOW_GAP,
                            log=log,
                        )
            refreshed = campaign_tasks(api, camp, log).get(code) or {}
            credit = refreshed.get("credit") or task.get("credit") or 0
            current, target = _progress_from_row(refreshed, target)
            if not (refreshed.get("completed_at") or current >= target):
                log("    %s: 判据延迟未落库（%s/%s），下轮自动补领" % (label, current, target))
                continue
            log("    %s: 已完成 %s/%s" % (label, target, target))
            if _claim(api, camp, code, log, credit):
                gained += credit
        _app_flush_cleanup(log)
    if gained:
        log("  活动任务本轮入账 %s 积分" % gained)
    return gained


def _progress_from_row(row: dict, default_target: int) -> tuple[int, int]:
    try:
        return int(row.get("progress") or 0), int(row.get("target") or default_target)
    except (TypeError, ValueError):
        return 0, default_target
