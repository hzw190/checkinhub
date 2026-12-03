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


if __name__ == "__main__":
    unittest.main()
