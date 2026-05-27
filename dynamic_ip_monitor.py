#!/usr/bin/env python3
"""Monitor public IP changes and send alerts to DingTalk / Feishu / WeCom."""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


DEFAULT_IP_PROVIDERS = [
    "https://ipv4.icanhazip.com",
    "https://api.ipify.org",
    "https://myip.ipip.net",
    "http://4.ipw.cn",
]


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def now_local_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def now_local_text() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")


def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def dump_json(path: Path, payload: Dict[str, object]) -> None:
    ensure_parent(path)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_path, path)


def load_json(path: Path) -> Dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def validate_ip(ip_text: str) -> str:
    ipaddress.ip_address(ip_text)
    return ip_text


def resolve_path(raw_path: str, base_dir: Path) -> Path:
    candidate = Path(raw_path).expanduser()
    if candidate.is_absolute():
        return candidate
    return (base_dir / candidate).resolve()


@dataclass
class DingTalkConfig:
    enabled: bool = False
    webhook: str = ""
    secret: str = ""


@dataclass
class FeishuConfig:
    enabled: bool = False
    webhook: str = ""
    secret: str = ""


@dataclass
class WeComConfig:
    enabled: bool = False
    webhook: str = ""


def clean_text(value: object) -> str:
    return str(value).strip()


@dataclass
class AppConfig:
    interval_seconds: int
    request_timeout_seconds: int
    state_file: Path
    notify_on_bootstrap: bool
    notify_on_error: bool
    ip_providers: List[str]
    dingtalk: DingTalkConfig
    feishu: FeishuConfig
    wecom: WeComConfig

    @classmethod
    def from_dict(cls, data: Dict[str, object], base_dir: Path) -> "AppConfig":
        interval_seconds = int(data.get("interval_seconds", 60))
        request_timeout_seconds = int(data.get("request_timeout_seconds", 8))
        state_file = resolve_path(str(data.get("state_file", ".ip_state.json")), base_dir)
        notify_on_bootstrap = bool(data.get("notify_on_bootstrap", False))
        notify_on_error = bool(data.get("notify_on_error", False))

        providers = data.get("ip_providers", DEFAULT_IP_PROVIDERS)
        if not isinstance(providers, list) or not providers:
            raise ValueError("ip_providers must be a non-empty list")

        dingtalk_data = data.get("dingtalk", {})
        if not isinstance(dingtalk_data, dict):
            raise ValueError("dingtalk must be an object")

        feishu_data = data.get("feishu", {})
        if not isinstance(feishu_data, dict):
            raise ValueError("feishu must be an object")

        wecom_data = data.get("wecom", {})
        if not isinstance(wecom_data, dict):
            raise ValueError("wecom must be an object")

        return cls(
            interval_seconds=max(5, interval_seconds),
            request_timeout_seconds=max(1, request_timeout_seconds),
            state_file=state_file,
            notify_on_bootstrap=notify_on_bootstrap,
            notify_on_error=notify_on_error,
            ip_providers=[str(item) for item in providers],
            dingtalk=DingTalkConfig(
                enabled=bool(dingtalk_data.get("enabled", False)),
                webhook=clean_text(dingtalk_data.get("webhook", "")),
                secret=clean_text(dingtalk_data.get("secret", "")),
            ),
            feishu=FeishuConfig(
                enabled=bool(feishu_data.get("enabled", False)),
                webhook=clean_text(feishu_data.get("webhook", "")),
                secret=clean_text(feishu_data.get("secret", "")),
            ),
            wecom=WeComConfig(
                enabled=bool(wecom_data.get("enabled", False)),
                webhook=clean_text(wecom_data.get("webhook", "")),
            ),
        )


def load_config(config_path: Path) -> AppConfig:
    data = load_json(config_path)
    if not isinstance(data, dict):
        raise ValueError("config root must be an object")
    return AppConfig.from_dict(data, config_path.parent.resolve())


def load_state(state_file: Path) -> Dict[str, object]:
    if not state_file.exists():
        return {}
    data = load_json(state_file)
    if not isinstance(data, dict):
        raise ValueError("state file must contain a JSON object")
    return data


def save_state(state_file: Path, public_ip: str, source: str) -> None:
    dump_json(
        state_file,
        {
            "public_ip": public_ip,
            "source": source,
            "updated_at": now_local_iso(),
        },
    )


def http_get_text(url: str, timeout_seconds: int) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "dynamic-ip-monitor/1.0",
            "Accept": "text/plain, application/json;q=0.9, */*;q=0.8",
        },
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        body = response.read().decode("utf-8", errors="replace").strip()
        if not body:
            raise ValueError(f"empty response from {url}")
        return body


def extract_ip(raw_text: str) -> str:
    candidate = raw_text.strip()
    if candidate.startswith("{"):
        maybe_json = json.loads(candidate)
        if isinstance(maybe_json, dict):
            for key in ("ip", "origin", "query"):
                value = maybe_json.get(key)
                if isinstance(value, str) and value.strip():
                    candidate = value.strip().split(",")[0].strip()
                    break
    return validate_ip(candidate)


def fetch_public_ip(
    providers: Sequence[str],
    timeout_seconds: int,
) -> Tuple[str, str]:
    errors: List[str] = []
    for provider in providers:
        try:
            public_ip = extract_ip(http_get_text(provider, timeout_seconds))
            return public_ip, provider
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{provider}: {exc}")
            logging.debug("Failed to fetch IP from %s: %s", provider, exc)
    raise RuntimeError("all providers failed: " + " | ".join(errors))


def post_json(url: str, payload: Dict[str, object], timeout_seconds: int) -> Dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "dynamic-ip-monitor/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        text = response.read().decode("utf-8", errors="replace").strip()
        if not text:
            return {}
        try:
            decoded = json.loads(text)
        except json.JSONDecodeError:
            return {"raw_response": text}
        if isinstance(decoded, dict):
            return decoded
        return {"raw_response": decoded}


def build_dingtalk_webhook(webhook: str, secret: str, timestamp_ms: Optional[int] = None) -> str:
    if not secret:
        return webhook

    current_timestamp_ms = timestamp_ms or int(time.time() * 1000)
    string_to_sign = f"{current_timestamp_ms}\n{secret}"
    digest = hmac.new(
        secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(digest))
    delimiter = "&" if "?" in webhook else "?"
    return f"{webhook}{delimiter}timestamp={current_timestamp_ms}&sign={sign}"


def build_feishu_payload(message: str, secret: str, timestamp: Optional[int] = None) -> Dict[str, object]:
    payload: Dict[str, object] = {
        "msg_type": "text",
        "content": {"text": message},
    }
    if not secret:
        return payload

    current_timestamp = timestamp or int(time.time())
    string_to_sign = f"{current_timestamp}\n{secret}"
    digest = hmac.new(
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    payload["timestamp"] = str(current_timestamp)
    payload["sign"] = base64.b64encode(digest).decode("utf-8")
    return payload


def build_change_message(old_ip: str, new_ip: str, source: str) -> str:
    hostname = socket.gethostname()
    lines = [
        "[Dynamic IP Alert]",
        f"Host: {hostname}",
        f"Time: {now_local_text()}",
        f"Old Public IP: {old_ip}",
        f"New Public IP: {new_ip}",
        f"Provider: {source}",
    ]
    return "\n".join(lines)


def build_test_message(current_ip: str, source: str) -> str:
    hostname = socket.gethostname()
    lines = [
        "[Dynamic IP Test Notification]",
        f"Host: {hostname}",
        f"Time: {now_local_text()}",
        f"Current Public IP: {current_ip}",
        f"Provider: {source}",
    ]
    return "\n".join(lines)


def build_error_message(error_text: str) -> str:
    hostname = socket.gethostname()
    lines = [
        "[Dynamic IP Monitor Error]",
        f"Host: {hostname}",
        f"Time: {now_local_text()}",
        f"Error: {error_text}",
    ]
    return "\n".join(lines)


def send_dingtalk(message: str, config: DingTalkConfig, timeout_seconds: int) -> None:
    if not config.enabled:
        return
    if not config.webhook:
        raise ValueError("DingTalk is enabled but webhook is empty")

    payload = {"msgtype": "text", "text": {"content": message}}
    response = post_json(
        build_dingtalk_webhook(config.webhook, config.secret),
        payload,
        timeout_seconds,
    )
    errcode = response.get("errcode")
    if errcode not in (None, 0):
        raise RuntimeError(f"DingTalk webhook failed: {response}")


def send_feishu(message: str, config: FeishuConfig, timeout_seconds: int) -> None:
    if not config.enabled:
        return
    if not config.webhook:
        raise ValueError("Feishu is enabled but webhook is empty")

    response = post_json(
        config.webhook,
        build_feishu_payload(message, config.secret),
        timeout_seconds,
    )
    code = response.get("code")
    status_code = response.get("StatusCode")
    if code not in (None, 0) or status_code not in (None, 0):
        if code == 19021:
            raise RuntimeError(
                "Feishu webhook failed: sign mismatch or local system time is more "
                f"than one hour away from Feishu server time: {response}"
            )
        raise RuntimeError(f"Feishu webhook failed: {response}")


def send_wecom(message: str, config: WeComConfig, timeout_seconds: int) -> None:
    if not config.enabled:
        return
    if not config.webhook:
        raise ValueError("WeCom is enabled but webhook is empty")

    payload = {"msgtype": "text", "text": {"content": message}}
    response = post_json(config.webhook, payload, timeout_seconds)
    errcode = response.get("errcode")
    if errcode not in (None, 0):
        raise RuntimeError(f"WeCom webhook failed: {response}")


def send_notifications(message: str, config: AppConfig) -> None:
    errors: List[str] = []
    senders = [
        ("DingTalk", lambda: send_dingtalk(message, config.dingtalk, config.request_timeout_seconds)),
        ("Feishu", lambda: send_feishu(message, config.feishu, config.request_timeout_seconds)),
        ("WeCom", lambda: send_wecom(message, config.wecom, config.request_timeout_seconds)),
    ]

    any_enabled = config.dingtalk.enabled or config.feishu.enabled or config.wecom.enabled
    if not any_enabled:
        logging.warning("No notifier is enabled; message will only be logged")
        logging.info("Alert message:\n%s", message)
        return

    for name, sender in senders:
        try:
            sender()
            logging.info("%s notification sent", name)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{name}: {exc}")
            logging.exception("%s notification failed", name)

    if errors:
        raise RuntimeError("; ".join(errors))


def check_once(
    config: AppConfig,
    fetcher=fetch_public_ip,
    sender=send_notifications,
) -> str:
    state = load_state(config.state_file)
    previous_ip = state.get("public_ip")
    if previous_ip is not None and not isinstance(previous_ip, str):
        raise ValueError("state file public_ip must be a string")

    current_ip, source = fetcher(config.ip_providers, config.request_timeout_seconds)
    logging.info("Fetched public IP %s from %s", current_ip, source)

    if not previous_ip:
        save_state(config.state_file, current_ip, source)
        logging.info("Initialized state file at %s", config.state_file)
        if config.notify_on_bootstrap:
            sender(build_change_message("N/A", current_ip, source), config)
            return "bootstrap_notified"
        return "bootstrap"

    if previous_ip == current_ip:
        logging.info("Public IP unchanged")
        return "unchanged"

    sender(build_change_message(previous_ip, current_ip, source), config)
    save_state(config.state_file, current_ip, source)
    logging.info("Public IP changed from %s to %s", previous_ip, current_ip)
    return "changed"


def run_loop(config: AppConfig) -> None:
    while True:
        try:
            check_once(config)
        except Exception as exc:  # noqa: BLE001
            logging.exception("Monitor cycle failed")
            if config.notify_on_error:
                try:
                    send_notifications(build_error_message(str(exc)), config)
                except Exception:  # noqa: BLE001
                    logging.exception("Failed to send error notification")
        time.sleep(config.interval_seconds)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Monitor public IP changes and notify DingTalk / Feishu / WeCom.",
    )
    parser.add_argument(
        "--config",
        default="config.json",
        help="Path to config JSON file (default: config.json)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run one check and exit",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logs",
    )
    parser.add_argument(
        "--test-notify",
        action="store_true",
        help="Send a test notification and exit",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    configure_logging(args.verbose)

    config_path = Path(args.config).expanduser().resolve()
    if not config_path.exists():
        logging.error("Config file not found: %s", config_path)
        return 1

    try:
        config = load_config(config_path)
        if args.test_notify:
            current_ip, source = fetch_public_ip(
                config.ip_providers,
                config.request_timeout_seconds,
            )
            send_notifications(
                build_test_message(current_ip, source),
                config,
            )
            logging.info("Test notification completed")
            return 0
        if args.once:
            check_once(config)
            return 0
        run_loop(config)
        return 0
    except KeyboardInterrupt:
        logging.info("Interrupted by user")
        return 130
    except urllib.error.URLError as exc:
        logging.error("Network request failed: %s", exc)
        return 2
    except Exception as exc:  # noqa: BLE001
        logging.exception("Fatal error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
