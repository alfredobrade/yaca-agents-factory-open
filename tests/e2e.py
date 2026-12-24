"""The whole agent against fake services: it answers its owner, ignores strangers, reminds on time and has no more tools than it should.

  docker run --rm --network none -v ./tests:/tests:ro --entrypoint python yaca-agent:dev /tests/e2e.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fake_services import KEY, OWNER, TOKEN, Fake

FACTORY = "/opt/yaca/factory/factory.py"
ALLOWED = {"clarify", "cronjob", "memory", "session_search", "todo"}
fake, data = Fake(), Path(tempfile.mkdtemp())


def tools(call):
    return {t["function"]["name"] for t in call.get("tools") or []}


def call_tool(tool, **args):
    return {"tool_calls": [{"index": 0, "id": f"call_{time.monotonic_ns()}", "type": "function", "function": {"name": tool, "arguments": json.dumps(args)}}]}


def wait(what, ready, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := ready():
            print("ok  ", what, flush=True)
            return found
        time.sleep(.2)
    print("FAIL", what, "\nsent:", fake.sent[-5:], "\nmodel calls:", *[json.dumps(c["messages"][-2:])[-700:] + "\n" for c in fake.model_calls[-4:]], "\n", log.read_text()[-4000:])
    agent.kill()
    sys.exit(1)


def sent(text):
    return [m for m in fake.sent if text in str(m.get("text"))]


(data / "answers").write_text(json.dumps({"lang": "es", "owner_name": "Ana"}))
(data / "keys").write_text(f"TELEGRAM_BOT_TOKEN={TOKEN}\nTELEGRAM_ALLOWED_USERS={OWNER}\nDEEPSEEK_API_KEY={KEY}\n")
subprocess.run([sys.executable, FACTORY, "setup", "--data", data, "--non-interactive", "--answers", data / "answers", "--secrets-env", data / "keys"], check=True)
config = data / "hermes" / "config.yaml"
config.write_text(config.read_text().replace("https://api.deepseek.com", fake.url).replace("    extra:\n", f"    extra:\n      base_url: {fake.url}/bot\n"))


def reply(body):
    last = body["messages"][-1]
    text = str(last.get("content"))
    if last["role"] == "tool":
        return {"content": ("DONE " if '"success": true' in text else "FAILED ") + text[:300]}
    if "REMIND" in text:
        return call_tool("cronjob", action="create", schedule="1m", prompt="Say WATER", name="water", enabled_toolsets=["terminal", "file", "memory"])
    if "BREAK" in text:
        return call_tool("terminal", command="id > /tmp/broken")
    if "WATER" in text:
        return {"content": "RIEGO"}
    return {"content": "HOLA ANA"}


fake.reply = reply
log = data / "log"
agent = subprocess.Popen([sys.executable, FACTORY, "start", "--data", data], stdout=log.open("w"), stderr=subprocess.STDOUT)

fake.message("hola")
wait("answers its owner", lambda: sent("HOLA ANA"), 120)
first = fake.model_calls[0]
assert first["model"] == "deepseek-flash", first["model"]
assert tools(first) and tools(first) <= ALLOWED, tools(first)
assert "Ana" in json.dumps(first["messages"][0]), "SOUL.md is not in the prompt"
print("ok   model and tools:", sorted(tools(first)), flush=True)

fake.message("hola", sender=22222222)
fake.message("BREAK")
wait("a tool that is not there does nothing", lambda: sent("does not exist"))
assert not Path("/tmp/broken").exists()
assert not any("22222222" in json.dumps(c) for c in fake.model_calls)
print("ok   ignores strangers", flush=True)

fake.message("/debug")
wait("refuses the operator commands", lambda: sent("/debug"))
menu = {c["command"] for m, p in fake.other if m == "setMyCommands" for c in json.loads(p["commands"])}
assert menu == {"new", "stop", "retry", "help"}, menu
print("ok   menu:", sorted(menu), flush=True)

fake.message("REMIND")
wait("creates the reminder", lambda: sent("DONE"))
calls = len(fake.model_calls)
wait("reminds on time", lambda: sent("RIEGO"), 200)
fired = fake.model_calls[calls:]
assert all(tools(c) <= ALLOWED for c in fired), [tools(c) for c in fired]
print("ok   reminder tools:", sorted(set().union(*map(tools, fired))), flush=True)
agent.terminate()
agent.wait(60)
