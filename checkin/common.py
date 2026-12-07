#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台公共工具：环境变量、日志、HTTP 会话、结果统计。"""

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass, field

import requests
import urllib3

# 部分平台接口证书链不完整，脚本统一 verify=False；关闭对应告警避免刷屏。
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 仓库根目录（checkin 包的上一级）
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_DIR = os.environ.get("CHECKIN_STATE_DIR") or os.path.join(ROOT, "state")

UA_PC = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

# 全平台统一的请求超时（秒）
TIMEOUT = 20


@dataclass
class Result:
    """单个平台的执行结果。skipped 为 True 表示未配置或主动跳过。"""

    platform: str
    ran: bool = False
    skipped: bool = False
    ok: int = 0
    failed: int = 0
    messages: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)

    def add(self, text: str) -> None:
        self.messages.append(text)
        print(text, flush=True)

    def warn(self, text: str) -> None:
        """记录需要用户处理的问题（如凭证失效），会进入每日汇总。"""
        self.warnings.append(text)
        print("  [!] %s" % text, flush=True)

    def detail(self, text: str) -> None:
        """每日汇总里展示的一行摘要。"""
        self.details.append(text)


class ConfigError(Exception):
    """缺少必要配置（应被当作跳过，而不是失败）。"""


def log(text: str = "") -> None:
    print(text, flush=True)


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def parse_lines(raw: str) -> list[str]:
    """按行切分，忽略空行；兼容 CRLF 与中文空白。"""
    return [line.strip() for line in (raw or "").splitlines() if line.strip()]


def split_accounts(raw: str, fields: int) -> list[list[str]]:
    """把多账号配置按行拆成固定字段数的列表，字段用 | 分隔。

    字段不足时补空字符串；超出部分合并回最后一个字段，避免 cookie 中的 | 被误切。
    """
    rows: list[list[str]] = []
    for line in parse_lines(raw):
        parts = line.split("|")
        if len(parts) < fields:
            parts += [""] * (fields - len(parts))
        elif len(parts) > fields:
            parts = parts[: fields - 1] + ["|".join(parts[fields - 1 :])]
        rows.append([p.strip() for p in parts])
    return rows


def make_session(headers: dict | None = None) -> requests.Session:
    """统一的 Session：忽略系统代理、带默认 UA。"""
    session = requests.Session()
    session.trust_env = False
    session.headers.update({"User-Agent": UA_PC, "Accept": "application/json, text/plain, */*"})
    if headers:
        session.headers.update(headers)
    return session


def get_json(session: requests.Session, url: str, **kwargs) -> dict:
    """GET 并解析 JSON；失败返回空 dict，不抛异常。"""
    kwargs.setdefault("timeout", TIMEOUT)
    try:
        response = session.get(url, **kwargs)
        response.raise_for_status()
        return response.json()
    except Exception:
        return {}


def post_json(session: requests.Session, url: str, **kwargs) -> dict:
    kwargs.setdefault("timeout", TIMEOUT)
    try:
        response = session.post(url, **kwargs)
        response.raise_for_status()
        return response.json()
    except Exception:
        return {}


def sleep(seconds: float) -> None:
    time.sleep(seconds)


def setup_stdout() -> None:
    """Windows 控制台/Actions 日志统一 UTF-8，避免中文乱码。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def banner(title: str) -> None:
    print("\n" + "=" * 60, flush=True)
    print(title, flush=True)
    print("=" * 60, flush=True)
