import io
import unittest
from unittest.mock import patch

import health_monitor as monitor


class HealthMonitorTest(unittest.TestCase):
    def test_discord_request_has_user_agent(self):
        class Response:
            status = 204
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
        with patch.object(monitor.urllib.request, 'urlopen', return_value=Response()) as urlopen:
            self.assertTrue(monitor.notify('https://example.test/hook', 'test'))
            self.assertEqual(urlopen.call_args.args[0].get_header('User-agent'), 'SWYP-Health-Monitor/1.0')

    def test_healthy_response(self):
        class Response(io.BytesIO):
            status = 200
        with patch.object(monitor.urllib.request, 'urlopen', return_value=Response(b'{"status":"ok","db":"up","redis":"up"}')):
            self.assertTrue(monitor.check_health())

    def test_invalid_http_response_is_unhealthy(self):
        with patch.object(monitor.urllib.request, 'urlopen', side_effect=monitor.http.client.BadStatusLine('invalid')):
            self.assertFalse(monitor.check_health())

    @patch.object(monitor.time, 'sleep')
    @patch.object(monitor, 'notify', return_value=True)
    @patch.object(monitor, 'check_health', return_value=False)
    @patch.dict(monitor.os.environ, {'DISCORD_HEALTH_WEBHOOK': 'https://example.test/hook'}, clear=True)
    def test_three_failures_alert_and_fail(self, check, notify, sleep):
        self.assertEqual(monitor.main(), 1)
        self.assertEqual(check.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        notify.assert_called_once()

    @patch.object(monitor, 'notify')
    @patch.object(monitor, 'check_health', return_value=True)
    @patch.dict(monitor.os.environ, {}, clear=True)
    def test_normal_health_does_not_notify(self, check, notify):
        self.assertEqual(monitor.main(), 0)
        notify.assert_not_called()

    @patch.object(monitor, 'notify', return_value=True)
    @patch.object(monitor, 'check_health', return_value=True)
    @patch.dict(monitor.os.environ, {'DISCORD_HEALTH_WEBHOOK': 'https://example.test/hook', 'TEST_NOTIFICATION': 'true'}, clear=True)
    def test_test_notification_is_clearly_marked(self, check, notify):
        self.assertEqual(monitor.main(), 0)
        self.assertIn('실제 장애가 아닙니다', notify.call_args.args[1])


if __name__ == '__main__':
    unittest.main()
