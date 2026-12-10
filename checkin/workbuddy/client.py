#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy API 客户端：Session、任务进度、领奖、遥测上报、对话。"""

from __future__ import annotations

import base64
import json
import time
import uuid

import requests

from .auth import jwt_nick, jwt_uid

BASE = "https://www.workbuddy.cn"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) WorkBuddy/5.5.4 Chrome/138.0.7204.251 Electron/37.10.3 Safari/537.36"
)
QQ_TPL = "cb_y5Dy46tPQGGWtueMxXbe"  # 企鹅教师助手模板
THEME_KEY = "theme-tkmw7j"  # 和平精英激战金秋
LIB_DOC_URL = "https://www.workbuddy.cn/space/d/o0KWYeynteVv06UnAZqIFm"
EXPERT_MARKETPLACE_URL = (
    "https://acc-1258344699.cos.accelerate.myqcloud.com/workbuddy/expert-marketplace/expert_center.json"
)

# 服务端也用 400/403/409 表达预期业务结果（今日已签到、已领取、连签不足等），
# 这些响应体里通常带 code/msg，交给上层按业务码判断，不能当网络异常吞掉。
BUSINESS_STATUS = (400, 403, 409)

_expert_cache: dict | None = None


def extract_name(value) -> str:
    if isinstance(value, dict):
        return str(value.get("zh") or value.get("en") or value)
    return str(value)


def fetch_expert_marketplace() -> dict | None:
    global _expert_cache
    if _expert_cache is not None:
        return _expert_cache
    try:
        session = requests.Session()
        session.trust_env = False
        response = session.get(
            EXPERT_MARKETPLACE_URL,
            timeout=15,
            verify=False,
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        if response.status_code == 200:
            _expert_cache = response.json()
            return _expert_cache
    except Exception:
        pass
    return None


def _experts(kind: str, count: int) -> list[dict]:
    data = fetch_expert_marketplace()
    if not data:
        return []
    rows = []
    for expert in data.get("experts", []):
        meta = expert.get("_meta", {}) or {}
        expert_type = meta.get("expertType") or expert.get("expertType")
        if expert_type != kind:
            continue
        rows.append(
            {
                "id": expert["id"],
                "name": extract_name(expert.get("displayName") or expert.get("name") or {}),
                "industryId": meta.get("industryId") or expert.get("industryId", ""),
                "profession": extract_name(expert.get("profession", "")),
                "defaultInitPrompt": extract_name(expert.get("defaultInitPrompt", "")),
            }
        )
    return rows[:count]


def get_team_experts(count: int = 5) -> list[dict]:
    return _experts("team", count)


def get_normal_experts(count: int = 10) -> list[dict]:
    return _experts("agent", count)


def get_template_scenes(count: int = 5) -> list[dict]:
    fallback = [
        {"id": "01-ProductDesign", "name": "产品设计"},
        {"id": "02-Marketing", "name": "营销文案"},
        {"id": "03-DataAnalysis", "name": "数据分析"},
        {"id": "04-CodeReview", "name": "代码审查"},
        {"id": "05-Report", "name": "报告撰写"},
    ]
    data = fetch_expert_marketplace()
    if not data:
        return fallback[:count]
    scenes = [
        {"id": category["id"], "name": extract_name(category.get("name", {}))}
        for category in data.get("categories", [])[:count]
    ]
    return scenes or fallback[:count]


def _jwt(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        payload += "=" * (4 - len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception:
        return {}


class Api:
    def __init__(self, token: str):
        self.token = token
        self.uid = jwt_uid(token)
        self.nick = jwt_nick(token)
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.headers.update(
            {
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept": "application/json, text/plain, */*",
                "Origin": BASE,
                "Referer": BASE + "/profile/growth-center",
                "User-Agent": UA,
            }
        )
        # 最近一次请求的 HTTP 状态码：登录失效时上层据此区分「接口无数据」和「401」。
        self.last_status: int | None = None

    # ---------- 基础请求 ----------
    def get_json(self, path: str, **kwargs) -> dict:
        kwargs.setdefault("timeout", 25)
        kwargs.setdefault("verify", False)
        self.last_status = None
        try:
            response = self.session.get(BASE + path, **kwargs)
            self.last_status = response.status_code
            if response.status_code not in BUSINESS_STATUS:
                response.raise_for_status()
            payload = response.json()
            return payload if isinstance(payload, dict) else {}
        except Exception:
            return {}

    def post_json(self, path: str, **kwargs) -> dict:
        kwargs.setdefault("timeout", 25)
        kwargs.setdefault("verify", False)
        self.last_status = None
        try:
            response = self.session.post(BASE + path, **kwargs)
            self.last_status = response.status_code
            if response.status_code not in BUSINESS_STATUS:
                response.raise_for_status()
            payload = response.json()
            return payload if isinstance(payload, dict) else {}
        except Exception:
            return {}

    def tasks(self) -> list[dict]:
        payload = self.get_json("/v2/activity/growth/tasks")
        return [task for task in (payload.get("data") or {}).get("tasks", []) if isinstance(task, dict)]

    def prog(self, code: str) -> tuple[str | None, int | None, int | None]:
        for task in self.tasks():
            if task.get("task_code") == code:
                progress = task.get("progress") or {}
                return task.get("accept_status", ""), progress.get("current"), progress.get("target")
        return None, None, None

    def claim(self, code: str) -> None:
        payload = self.post_json("/v2/activity/growth/tasks/%s/claim" % code, json={}, timeout=20)
        if payload.get("code") not in (0, 200):
            message = str(payload.get("msg", "")).strip()
            print("   领奖[%s]: %s" % (code, message[:30] or "领取失败"), flush=True)
            return
        data = payload.get("data") or {}
        try:
            print(
                "  领奖[%s]: %s"
                % (
                    code,
                    "已领过" if data.get("already_claimed") else "+%s积分+%s能量" % (data.get("credit"), data.get("energy")),
                ),
                flush=True,
            )
        except Exception:
            print("   领奖[%s]: 请求失败" % code, flush=True)

    # ---------- 遥测 ----------
    def report(self, events: list[dict]) -> int:
        short_ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 WorkBuddy/5.5.4"
        payload = []
        for event in events:
            envelope = {
                "timestamp": int(time.time() * 1000),
                "reportDelay": 0,
                "userId": self.uid,
                "userNickname": self.nick,
                "ideName": "web-Agents",
                "ideType": "web-Agents",
                "machineId": str(uuid.uuid4()),
                "mode": "CLOUD",
                "userAgent": short_ua,
                "os": "Win32",
                "timezone": "Asia/Shanghai",
            }
            envelope.update(event)
            payload.append(envelope)
        try:
            response = self.session.post(BASE + "/v2/report", json=payload, timeout=15, verify=False)
            return response.status_code
        except Exception:
            return 0

    def chat_events(self, conversation_id: str, prompt: str, text: str) -> tuple[list[dict], str]:
        now = int(time.time() * 1000)
        request_id = "cmb-" + str(uuid.uuid4())
        common = {
            "userId": self.uid,
            "userNickname": self.nick,
            "ideName": "web-Agents",
            "ideType": "web-Agents",
            "machineId": str(uuid.uuid4()),
            "mode": "CLOUD",
            "userAgent": UA,
            "os": "Win32",
            "timezone": "Asia/Shanghai",
        }
        events = [
            {
                "eventCode": "chat_request_send",
                "timestamp": now,
                "reportDelay": 0,
                **common,
                "conversationId": conversation_id,
                "requestId": request_id,
                "requestModelId": "glm-5.2",
                "requestModelName": "GLM-5.2",
                "inputLength": len(prompt),
                "customAgentName": "",
            },
            {
                "eventCode": "chat_request_response",
                "timestamp": now + 100,
                "reportDelay": 0,
                **common,
                "conversationId": conversation_id,
                "requestId": request_id,
                "requestModelId": "glm-5.2",
                "requestModelName": "GLM-5.2",
                "toolCallCount": 0,
                "inputToken": max(1, len(prompt) // 4),
                "outputToken": max(1, len(text) // 4),
                "totalToken": max(2, (len(prompt) + len(text)) // 4),
            },
            {
                "eventCode": "chat_message_send",
                "timestamp": now + 50,
                "reportDelay": 0,
                **common,
                "conversationId": conversation_id,
                "requestId": request_id,
                "messageId": "cmb-" + str(uuid.uuid4()),
                "requestModelId": "glm-5.2",
                "requestModelName": "GLM-5.2",
                "historyCount": 1,
                "isContextTruncated": False,
                "currentStepCount": 1,
                "traceId": request_id,
                "rootRequestId": request_id,
                "parentConversationId": conversation_id,
                "agentName": "cli",
                "agentType": "main",
            },
        ]
        return events, request_id

    def webchat(self, name: str, prompt: str, meta: dict | None = None, model: str = "glm-5.2") -> tuple[str, str]:
        created = self.post_json(
            "/console/webchat/conversations",
            json={"name": name + "-" + str(uuid.uuid4())[:8]},
            timeout=20,
        )
        conversation_id = (created.get("data") or {}).get("conversationId", "")
        payload = {
            "messages": [{"role": "user", "content": prompt}],
            "model": model,
            "stream": True,
            "conversationId": conversation_id,
        }
        if meta:
            payload["_meta"] = meta
        headers = dict(self.session.headers)
        headers["Accept"] = "text/event-stream"
        text = ""
        try:
            with self.session.post(
                BASE + "/console/chat/completions",
                json=payload,
                timeout=90,
                verify=False,
                stream=True,
                headers=headers,
            ) as response:
                for line in response.iter_lines(decode_unicode=True):
                    if not line or not line.startswith("data: "):
                        continue
                    chunk = line[6:]
                    if chunk.strip() in ("[DONE]", "[完成]", "[✅完成]"):
                        break
                    try:
                        data = json.loads(chunk)
                    except Exception:
                        continue
                    for choice in data.get("choices", []):
                        delta = (choice.get("delta") or {}).get("content", "")
                        if delta:
                            text += delta
        except Exception:
            pass
        return conversation_id, text
