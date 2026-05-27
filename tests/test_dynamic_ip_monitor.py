import tempfile
import unittest
from pathlib import Path

import dynamic_ip_monitor as monitor


class DynamicIpMonitorTests(unittest.TestCase):
    def test_build_dingtalk_webhook_with_secret(self):
        webhook = "https://oapi.dingtalk.com/robot/send?access_token=test"
        signed = monitor.build_dingtalk_webhook(
            webhook,
            "SECtest",
            timestamp_ms=1700000000000,
        )

        self.assertIn("timestamp=1700000000000", signed)
        self.assertIn("&sign=", signed)

    def test_build_feishu_payload_with_secret(self):
        payload = monitor.build_feishu_payload(
            "hello",
            "secret-demo",
            timestamp=1700000000,
        )

        self.assertEqual("text", payload["msg_type"])
        self.assertEqual("1700000000", payload["timestamp"])
        self.assertIn("sign", payload)

    def test_load_config_with_wecom(self):
        config = monitor.AppConfig.from_dict(
            {
                "interval_seconds": 30,
                "request_timeout_seconds": 6,
                "state_file": ".ip_state.json",
                "wecom": {
                    "enabled": True,
                    "webhook": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=test",
                },
            },
            Path.cwd(),
        )

        self.assertTrue(config.wecom.enabled)
        self.assertIn("qyapi.weixin.qq.com", config.wecom.webhook)

    def test_check_once_marks_change_and_sends_notification(self):
        sent_messages = []

        def fake_fetcher(providers, timeout_seconds):
            self.assertTrue(providers)
            self.assertEqual(5, timeout_seconds)
            return "2.2.2.2", "https://example.com/ip"

        def fake_sender(message, config):
            sent_messages.append(message)

        with tempfile.TemporaryDirectory() as tmp_dir:
            state_file = Path(tmp_dir) / ".ip_state.json"
            monitor.save_state(state_file, "1.1.1.1", "https://old-provider.test")
            config = monitor.AppConfig(
                interval_seconds=60,
                request_timeout_seconds=5,
                state_file=state_file,
                notify_on_bootstrap=False,
                notify_on_error=False,
                ip_providers=["https://example.com/ip"],
                dingtalk=monitor.DingTalkConfig(),
                feishu=monitor.FeishuConfig(),
                wecom=monitor.WeComConfig(),
            )

            result = monitor.check_once(
                config,
                fetcher=fake_fetcher,
                sender=fake_sender,
            )

            self.assertEqual("changed", result)
            self.assertEqual(1, len(sent_messages))
            state = monitor.load_state(state_file)
            self.assertEqual("2.2.2.2", state["public_ip"])

    def test_check_once_bootstrap_without_notification(self):
        sent_messages = []

        def fake_fetcher(_providers, _timeout_seconds):
            return "3.3.3.3", "https://example.com/ip"

        def fake_sender(message, config):
            sent_messages.append(message)

        with tempfile.TemporaryDirectory() as tmp_dir:
            state_file = Path(tmp_dir) / ".ip_state.json"
            config = monitor.AppConfig(
                interval_seconds=60,
                request_timeout_seconds=5,
                state_file=state_file,
                notify_on_bootstrap=False,
                notify_on_error=False,
                ip_providers=["https://example.com/ip"],
                dingtalk=monitor.DingTalkConfig(),
                feishu=monitor.FeishuConfig(),
                wecom=monitor.WeComConfig(),
            )

            result = monitor.check_once(
                config,
                fetcher=fake_fetcher,
                sender=fake_sender,
            )

            self.assertEqual("bootstrap", result)
            self.assertEqual([], sent_messages)
            state = monitor.load_state(state_file)
            self.assertEqual("3.3.3.3", state["public_ip"])

    def test_send_notifications_logs_when_no_notifier_enabled(self):
        config = monitor.AppConfig(
            interval_seconds=60,
            request_timeout_seconds=5,
            state_file=Path.cwd() / ".ip_state.json",
            notify_on_bootstrap=False,
            notify_on_error=False,
            ip_providers=["https://example.com/ip"],
            dingtalk=monitor.DingTalkConfig(),
            feishu=monitor.FeishuConfig(),
            wecom=monitor.WeComConfig(),
        )

        with self.assertLogs(level="WARNING") as logs:
            monitor.send_notifications("sample", config)

        self.assertTrue(any("No notifier is enabled" in line for line in logs.output))


if __name__ == "__main__":
    unittest.main()
