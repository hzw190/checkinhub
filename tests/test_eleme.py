#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""饿了么幸运星：账号解析、设备指纹、dry-run 入口的单测（不联网）。"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checkin import eleme  # noqa: E402


class CookieParseTest(unittest.TestCase):
    def test_remark_before_cookie(self):
        remark, cookie = eleme.parse_cookie_line("小号A#cookie2=abc; _m_h5_tk=tk")
        self.assertEqual(remark, "小号A")
        self.assertEqual(cookie, "cookie2=abc; _m_h5_tk=tk")

    def test_remark_after_cookie(self):
        remark, cookie = eleme.parse_cookie_line("cookie2=abc; _m_h5_tk=tk#小号B")
        self.assertEqual(remark, "小号B")
        self.assertEqual(cookie, "cookie2=abc; _m_h5_tk=tk")

    def test_bare_cookie_masks_phone(self):
        remark, cookie = eleme.parse_cookie_line(
            "cookie2=abc; munb=13800138000; userId=42; _m_h5_tk=tk"
        )
        self.assertEqual(remark, "1380013****")
        self.assertIn("cookie2=abc", cookie)

    def test_empty(self):
        self.assertEqual(eleme.parse_cookie_line("   "), ("", ""))


class AccountLoadTest(unittest.TestCase):
    def test_eleme_cookies_has_priority(self):
        env = {
            "ELEME_COOKIES": "a#cookie2=1; _m_h5_tk=t1\nb#cookie2=2; _m_h5_tk=t2",
            "ELM_COOKIE": "c#cookie2=3; _m_h5_tk=t3",
        }
        with mock.patch.dict(os.environ, env, clear=True):
            rows = eleme.load_accounts()
        self.assertEqual([remark for remark, _ in rows], ["a", "b"])

    def test_dedup(self):
        env = {
            "ELEME_COOKIES": (
                "a#cookie2=1; _m_h5_tk=t1\n"
                "a2#cookie2=1; _m_h5_tk=t1"
            )
        }
        with mock.patch.dict(os.environ, env, clear=True):
            rows = eleme.load_accounts()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "a")

    def test_legacy_alias(self):
        with mock.patch.dict(os.environ, {"ELM_COOKIE": "x#cookie2=1; _m_h5_tk=t"}, clear=True):
            rows = eleme.load_accounts()
        self.assertEqual(rows[0][0], "x")


class DeviceAllocTest(unittest.TestCase):
    def test_stable_per_account_and_unique(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lucky_devices.json"
            with mock.patch.object(eleme, "DEVICE_FILE", path), \
                    mock.patch.object(eleme, "cfg", side_effect=lambda key, default="": default):
                first = eleme.alloc_device("acct-a")
                second = eleme.alloc_device("acct-a")
                other = eleme.alloc_device("acct-b")
                saved = path.read_text(encoding="utf-8")
        self.assertEqual(first["androidIdRaw"], second["androidIdRaw"])
        self.assertNotEqual(first["androidIdRaw"], other["androidIdRaw"])
        self.assertTrue(first["utdid"].startswith("WX"))
        self.assertTrue(saved)


class DryRunTest(unittest.TestCase):
    def test_dry_run_does_not_request(self):
        with mock.patch.dict(
            os.environ, {"ELEME_COOKIES": "a#cookie2=1; _m_h5_tk=t"}, clear=True
        ), mock.patch.object(eleme, "ElmAccount") as account:
            result = eleme.run(logger=lambda *args: None, dry_run=True)
        account.assert_not_called()
        self.assertTrue(result.ran)
        self.assertEqual((result.ok, result.failed), (0, 0))
        self.assertTrue(result.details)

    def test_missing_config_raises(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(eleme.ConfigError):
                eleme.run(logger=lambda *args: None, dry_run=True)


class TaskReplayTest(unittest.TestCase):
    """首轮查询被风控拦下（空列表）时，应重试并在第二轮补埋点、再重查。"""

    def _account(self):
        with mock.patch.object(eleme.ElmAccount, "__init__", lambda self, *a, **k: None):
            acct = eleme.ElmAccount()
        acct.cookie = "cookie2=1; _m_h5_tk=abcd_1234567890"
        acct.dev = {"model": "x", "androidVersion": "14", "channel": "60"}
        acct.result = {}
        acct.risk_flagged = False
        acct.task_times = 3
        acct.star_start = 100
        acct.star_end = 100
        acct._log = lambda *a, **k: None
        acct.refresh_star = lambda: 100
        acct.homepage = lambda: {"missionCollectionId": "3112"}
        acct.signin = lambda *a, **k: None
        acct.draw_lottery = lambda *a, **k: None
        acct.orderfree_draw = lambda *a, **k: None
        acct.quiz = lambda *a, **k: None
        acct.finish = lambda brief=False: acct.result
        acct.report_progress = mock.Mock()
        acct.receive_prize = lambda task: {"ok": False, "skip": True}
        return acct

    def test_empty_first_query_replays_pageviews(self):
        acct = self._account()
        task = {"missionDefId": "m1"}
        acct.query_tasks = mock.Mock(side_effect=[[], [], [task], [task]])
        with mock.patch.object(eleme.time, "sleep"), \
                mock.patch.object(eleme, "nap_human"), \
                mock.patch.object(eleme, "cfg", side_effect=lambda key, default="": default):
            acct.run()
        self.assertEqual(acct.report_progress.call_count, 2)
        self.assertEqual(acct.report_progress.call_args_list[1].args[0], [task])
        self.assertEqual(acct.query_tasks.call_count, 4)

    def test_healthy_first_query_reports_once(self):
        acct = self._account()
        task = {"missionDefId": "m1"}
        acct.query_tasks = mock.Mock(side_effect=[[task], [task]])
        with mock.patch.object(eleme, "nap_human"), \
                mock.patch.object(eleme, "cfg", side_effect=lambda key, default="": default):
            acct.run()
        self.assertEqual(acct.report_progress.call_count, 1)
        self.assertEqual(acct.query_tasks.call_count, 2)

    def _prize_task(self):
        return {
            "missionDefId": "m1",
            "missionStageDTOS": [{"status": "FINISH", "rewardStatus": "", "sourceAction": {}}],
        }

    def test_prize_user_validate_is_retried(self):
        acct = self._account()
        task = self._prize_task()
        acct.query_tasks = mock.Mock(side_effect=[[task], [task], [task]])
        acct.receive_prize = mock.Mock(side_effect=[
            {"ok": False, "msg": "FAIL_SYS_USER_VALIDATE::上滑验证"},
            {"ok": True, "data": {"rlist": [
                {"materialInfo": {"title": "幸运星"}, "prizeValue": "80"}]}},
        ])
        with mock.patch.object(eleme.time, "sleep"), \
                mock.patch.object(eleme, "nap_human"), \
                mock.patch.object(eleme, "cfg", side_effect=lambda key, default="": default):
            acct.run()
        self.assertEqual(acct.receive_prize.call_count, 2)
        self.assertIn("领到 1 份", acct.result["任务"])
        self.assertNotIn("未领取奖励", acct.result["任务"])

    def test_prize_retry_still_blocked_is_reported(self):
        acct = self._account()
        task = self._prize_task()
        acct.query_tasks = mock.Mock(side_effect=[[task], [task], [task], [task]])
        acct.receive_prize = mock.Mock(return_value={
            "ok": False, "msg": "FAIL_SYS_USER_VALIDATE::上滑验证"})
        with mock.patch.object(eleme.time, "sleep"), \
                mock.patch.object(eleme, "nap_human"), \
                mock.patch.object(eleme, "cfg", side_effect=lambda key, default="": default):
            acct.run()
        self.assertIn("仍有 1 个任务未领取奖励，请手动领取", acct.result["任务"])

    def test_consecutive_blocks_stop_round(self):
        acct = self._account()
        tasks = []
        for index in range(4):
            task = self._prize_task()
            task["missionDefId"] = "m%d" % (index + 1)
            tasks.append(task)
        acct.query_tasks = mock.Mock(side_effect=[tasks] * 4)
        acct.receive_prize = mock.Mock(return_value={
            "ok": False, "msg": "FAIL_SYS_USER_VALIDATE::上滑验证"})
        with mock.patch.object(eleme.time, "sleep"), \
                mock.patch.object(eleme, "nap_human"), \
                mock.patch.object(eleme, "cfg", side_effect=lambda key, default="": default):
            acct.run()
        # 主循环连续 3 次被拦即熔断（3 次），补领两轮各领一遍（4 + 4）
        self.assertEqual(acct.receive_prize.call_count, 11)


if __name__ == "__main__":
    unittest.main()
