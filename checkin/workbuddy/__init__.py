#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WorkBuddy 平台入口。"""

from __future__ import annotations

from ..common import ConfigError, Result
from .auth import load_access_tokens, refresh_all
from .tasks import run_account


def run(logger=print, dry_run: bool = False, query_only: bool = False) -> Result:
    result = Result("workbuddy")
    tokens = load_access_tokens(logger)
    if not tokens:
        raise ConfigError("未配置 WORKBUDDY_REFRESH_TOKEN")

    result.ran = True
    for index, token in enumerate(tokens, 1):
        try:
            summary = run_account(index, token, query_only=query_only)
        except Exception as exc:
            result.failed += 1
            logger("  [账号%d] 异常：%s" % (index, exc))
            continue
        result.ok += 1
        logger(
            "  [账号%d] 任务 %s/%s，等级 %s"
            % (index, summary.get("done", 0), summary.get("total", 0), summary.get("level", "?"))
        )
    return result


def refresh(logger=print) -> int:
    return refresh_all(logger)
