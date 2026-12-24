"""Checks against Telegram and DeepSeek during the setup, so a wrong key shows up there and not later in a log.

Nothing here prints or raises an address or a key: Telegram's addresses carry the token inside.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

TELEGRAM = os.environ.get("YACA_TELEGRAM_API", "https://api.telegram.org")


def get(url: str, headers: dict | None = None, timeout: float = 15) -> tuple[int, dict]:
    """Status and body. Status 0 = no answer."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=timeout) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, {}
    except (OSError, ValueError):
        return 0, {}


def telegram(token: str) -> tuple[str, str]:
    status, body = get(f"{TELEGRAM}/bot{token}/getMe")
    if status == 200:
        return "ok", body["result"]["username"]
    return ("bad" if status in (401, 404) else "unknown"), ""


def model(key: str, option: dict) -> tuple[str, str]:
    """Whether the key works for that service, and whether its models include the one the agent will ask for."""
    base = os.environ.get("YACA_MODEL_API", option["base_url"]).rstrip("/")
    native = "api.anthropic.com" in option["base_url"]
    url, headers = (f"{base}/v1/models", {"x-api-key": key, "anthropic-version": "2023-06-01"}) if native else (f"{base}/models", {"Authorization": f"Bearer {key}"})
    status, body = get(url, headers)
    if status in (401, 403):
        return "bad", ""
    if status != 200 or not isinstance(body.get("data"), list):
        return "unknown", ""   # not every service lists its models: that says nothing about the key
    if option["model"].lower() not in (str(m.get("id", "")).lower().removeprefix("models/") for m in body["data"] if isinstance(m, dict)):
        return "missing", option["model"]
    if option["value"] == "deepseek":
        state, balance = get(f"{base}/user/balance", headers)
        if state == 200 and balance.get("is_available") is False:
            return "empty", ""
    return "ok", ""


VERIFY = {"telegram": lambda value, option: telegram(value), "model": model}


def pairing_link(username: str) -> tuple[str, str]:
    code = secrets.token_hex(4)
    return f"https://t.me/{username}?start={code}", code


def wait_for_owner(token: str, code: str, seconds: int = 300) -> tuple[str, str] | None:
    """Who sent the code to the bot in a private chat: their number and name. None = nobody did, or Telegram did not let us look."""
    end, offset = time.monotonic() + seconds, 0

    def updates(wait: int) -> tuple[int, dict]:
        query = urllib.parse.urlencode({"timeout": wait, "offset": offset, "allowed_updates": '["message"]'})
        return get(f"{TELEGRAM}/bot{token}/getUpdates?{query}", timeout=wait + 10)

    while time.monotonic() < end:
        status, body = updates(20)
        if status in (401, 404, 409):  # 409: another program is using this bot
            return None
        if status != 200:
            time.sleep(3)
            continue
        for update in body["result"]:
            offset = update["update_id"] + 1
            message = update.get("message") or {}
            if message.get("text") in (code, f"/start {code}") and message["chat"]["type"] == "private":
                updates(0)  # marks it as read, or the agent would answer it when it starts
                # The name is chosen by whoever wrote: no control characters on the terminal
                return str(message["from"]["id"]), re.sub(r"[^\w .'-]", "", message["from"].get("first_name", ""))[:40]
    return None
