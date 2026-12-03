#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新增任务的单元测试：B站分享、网易云云贝任务与响应格式兼容。"""

import io
import unittest
from unittest import mock

from checkin import bilibili, netease


class BilibiliShareTest(unittest.TestCase):
    def _account(self):
        account = bilibili.BiliAccount.__new__(bilibili.BiliAccount)
        account.index = 1
        account.jct = "jct"
        account.dry_run = False
        account.notes = []
        account.recommendations = lambda: [{"id": 123, "title": "测试视频"}]
        return account

    def test_forbidden_is_skipped_once(self):
        account = self._account()
        calls = []

        def fake_api(method, url, **kwargs):
            calls.append((method, url, kwargs))
            return {"code": -403, "message": "账号异常"}

        account.api = fake_api
        with mock.patch.object(bilibili, "SHARE_ENABLED", True):
            account.share_video()

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][2].get("retry"), 0)
        self.assertIn("分享视频：风控拒绝，已跳过（+0 经验）", account.notes)

    def test_disabled_does_not_call_api(self):
        account = self._account()
        calls = []
        account.api = lambda *a, **k: calls.append(a) or {"code": 0}
        with mock.patch.object(bilibili, "SHARE_ENABLED", False):
            account.share_video()
        self.assertEqual(calls, [])

    def test_success_note(self):
        account = self._account()
        account.api = lambda *a, **k: {"code": 0}
        with mock.patch.object(bilibili, "SHARE_ENABLED", True):
            account.share_video()
        self.assertIn("分享视频：成功（+5 经验）", account.notes)


class NeteaseYunbeiTaskTest(unittest.TestCase):
    def _account(self):
        account = netease.NeteaseAccount.__new__(netease.NeteaseAccount)
        account.index = 1
        account.notes = []
        return account

    def test_claims_remaining_slots(self):
        account = self._account()
        calls = []

        def fake_call(method, path, **kwargs):
            calls.append(path)
            if path.endswith("/list/v1"):
                return {"data": {"times": 8, "singleAmount": 150}}
            return True

        account.call = fake_call
        with mock.patch.object(netease, "YUNBEI_AD_MAX", 10), mock.patch.object(netease.time, "sleep"):
            account.yunbei_ad_tasks()

        self.assertEqual(sum(1 for path in calls if path.endswith("/finish/v1")), 2)
        self.assertIn("云贝广告任务：提交 2 次分配申请（待解锁，未到账）", account.notes)

    def test_stops_on_limit_code(self):
        account = self._account()
        calls = []

        def fake_call(method, path, **kwargs):
            calls.append(path)
            if path.endswith("/list/v1"):
                return {"data": {"times": 0, "singleAmount": 150}}
            return {"code": 400, "message": "单日完成任务数已达上限"}

        account.call = fake_call
        with mock.patch.object(netease, "YUNBEI_AD_MAX", 10), mock.patch.object(netease.time, "sleep"):
            account.yunbei_ad_tasks()

        self.assertEqual(sum(1 for path in calls if path.endswith("/finish/v1")), 1)
        self.assertFalse(any("领取" in note for note in account.notes))

    def test_skips_when_already_at_limit(self):
        account = self._account()
        calls = []

        def fake_call(method, path, **kwargs):
            calls.append(path)
            return {"data": {"times": 10, "singleAmount": 150}}

        account.call = fake_call
        with mock.patch.object(netease, "YUNBEI_AD_MAX", 10):
            account.yunbei_ad_tasks()

        self.assertEqual(sum(1 for path in calls if path.endswith("/finish/v1")), 0)
        self.assertIn("云贝广告任务：今日已达上限（10/10，未提交）", account.notes)


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _FakeSession:
    def __init__(self, payload):
        self._payload = payload

    def request(self, *args, **kwargs):
        return _FakeResponse(self._payload)


class NeteaseCallTest(unittest.TestCase):
    def _account(self, payload):
        account = netease.NeteaseAccount.__new__(netease.NeteaseAccount)
        account.base = "http://127.0.0.1:3000"
        account.cookie = "MUSIC_U=x"
        account.index = 1
        account.ok = 0
        account.failed = 0
        account.session = _FakeSession(payload)
        return account

    def test_non_dict_success_payload(self):
        account = self._account(True)
        payload = account.call("POST", "/yunbei/task/finish/v1", json={"yunbeiAmount": 150})
        self.assertIs(payload, True)
        self.assertEqual((account.ok, account.failed), (1, 0))

    def test_soft_failure_does_not_count(self):
        account = self._account({"code": 400, "message": "单日完成任务数已达上限"})
        account.call("POST", "/yunbei/task/finish/v1", soft=True)
        self.assertEqual((account.ok, account.failed), (0, 0))


class NeteaseScrobbleTest(unittest.TestCase):
    def _account(self):
        account = netease.NeteaseAccount.__new__(netease.NeteaseAccount)
        account.index = 1
        account.notes = []
        account.failed = 0
        account.playlist_id = "100"
        return account

    def test_retries_once_and_counts_success(self):
        account = self._account()
        track = {"id": 1, "name": "song", "dt": 60000}
        responses = iter(
            [
                {"playlist": {"tracks": [track]}},
                {},
                {"code": 200},
            ]
        )
        calls = []

        def fake_call(method, path, **kwargs):
            calls.append((path, kwargs.get("params")))
            return next(responses)

        account.call = fake_call
        with mock.patch.object(netease.time, "sleep"):
            account.scrobble()

        self.assertIn("听歌打卡：1/1 首", account.notes)
        self.assertEqual(account.failed, 0)
        params = calls[1][1]
        self.assertEqual(params.get("name"), "song")
        self.assertEqual(params.get("total"), 60)

    def test_failure_is_aggregated_into_one_note(self):
        account = self._account()
        responses = iter(
            [
                {"playlist": {"tracks": [{"id": 1}, {"id": 2}]}},
                {},
                {},
                {},
                {},
            ]
        )
        account.call = lambda method, path, **kwargs: next(responses)
        with mock.patch.object(netease.time, "sleep"):
            account.scrobble()

        self.assertIn("听歌打卡：2 首上报失败", account.notes)
        self.assertEqual(account.failed, 1)


class _BoomSession:
    def request(self, *args, **kwargs):
        raise RuntimeError(
            "502 for url: http://127.0.0.1:3000/scrobble/v1?cookie=MUSIC_U%3Dsecret-value"
        )


class NeteaseLogSafetyTest(unittest.TestCase):
    def test_error_log_does_not_leak_cookie(self):
        account = netease.NeteaseAccount.__new__(netease.NeteaseAccount)
        account.base = "http://127.0.0.1:3000"
        account.cookie = "MUSIC_U=secret-value; __csrf=csrf-value"
        account.index = 1
        account.ok = 0
        account.failed = 0
        account.session = _BoomSession()

        buf = io.StringIO()
        with mock.patch("sys.stdout", buf):
            payload = account.call("GET", "/scrobble/v1", query_cookie=True)

        self.assertEqual(payload, {})
        output = buf.getvalue()
        self.assertNotIn("MUSIC_U", output)
        self.assertNotIn("secret-value", output)
        self.assertNotIn("csrf-value", output)


if __name__ == "__main__":
    unittest.main()
