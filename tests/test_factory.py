"""docker run --rm --network none -v ./tests:/tests:ro --entrypoint python yaca-agent:dev -m unittest discover -s /tests -v"""
import json
import os
import pty
import re
import select
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import yaml

from fake_services import KEY, OWNER, TOKEN, Fake

FACTORY = os.environ.get("FACTORY", "/opt/yaca/factory/factory.py")
HOME = Path(FACTORY).parent.parent
SECRETS = f"TELEGRAM_BOT_TOKEN={TOKEN}\nTELEGRAM_ALLOWED_USERS={OWNER}\nDEEPSEEK_API_KEY={KEY}\n"


class FactoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.data = self.dir / "data"
        (self.dir / "keys").write_text(SECRETS)

    def run_factory(self, *args, template=None):
        env = {**os.environ, **({"YACA_TEMPLATE": str(template)} if template else {})}
        return subprocess.run([sys.executable, FACTORY, *map(str, args)], capture_output=True, text=True, env=env)

    def setup_agent(self, template=None, **answers):
        (self.dir / "answers").write_text(json.dumps({"owner_name": "Ana", **answers}))
        return self.run_factory("setup", "--data", self.data, "--non-interactive", "--answers", self.dir / "answers",
                                "--secrets-env", self.dir / "keys", template=template)

    def read(self, name):
        return (self.data / "hermes" / name).read_text()

    def talk(self, answers, fake=None):
        """Answer the questions on a real terminal. An answer can be a function that gets what is on the screen."""
        url = fake.url if fake else "http://127.0.0.1:9"
        env = {**os.environ, "YACA_TELEGRAM_API": url, "YACA_DEEPSEEK_API": url}
        pid, fd = pty.fork()
        if not pid:
            os.execvpe(sys.executable, [sys.executable, FACTORY, "setup", "--data", str(self.data)], env)
        screen, left, new, end = "", list(answers), "", time.monotonic() + 60
        while time.monotonic() < end:
            if select.select([fd], [], [], .25)[0]:
                try:
                    piece = os.read(fd, 4096).decode("utf-8", "replace")
                except OSError:
                    break
                screen, new = screen + piece, new + piece
            elif left and (callable(left[0]) or re.search(r"  > [^\n]*$", new)):
                answer, new = left.pop(0), ""
                if callable(answer):
                    answer(screen)
                else:
                    os.write(fd, (answer + "\n").encode())
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), screen

    def test_everything_in_the_chosen_language(self):
        for lang, word, tone in (("en", "The person", "Warm"), ("es", "La persona", "Tono cercano"), ("pt", "A pessoa", "Tom próximo")):
            with self.subTest(lang):
                self.assertEqual(self.setup_agent(lang=lang).returncode, 0)
                soul = self.read("SOUL.md")
                self.assertIn(word, soul)
                self.assertIn(tone, soul)
                self.assertEqual(yaml.safe_load(self.read("config.yaml"))["display"]["language"], lang)

    def test_agent_can_speak_another_language_than_the_setup(self):
        self.setup_agent(lang="es", language="pt")
        self.assertIn("A pessoa", self.read("SOUL.md"))
        self.assertEqual(yaml.safe_load(self.read("config.yaml"))["display"]["language"], "pt")

    def test_empty_optional_answer_leaves_no_trace(self):
        self.setup_agent(lang="es")
        self.assertNotIn("Conviene saber", self.read("SOUL.md"))
        self.setup_agent(lang="es", about_you="Odio madrugar")
        self.assertIn("Conviene saber: Odio madrugar", self.read("SOUL.md"))

    def test_keys_stay_in_one_private_file(self):
        out = self.setup_agent(lang="en")
        self.assertEqual((self.data / "hermes" / ".env").stat().st_mode & 0o777, 0o600)
        for secret in (TOKEN, KEY, str(OWNER)):
            self.assertNotIn(secret, out.stdout + out.stderr)
            having = [p.name for p in self.data.rglob("*") if p.is_file() and secret in p.read_text()]
            self.assertEqual(having, [".env"])

    def test_never_touches_what_the_agent_learned(self):
        self.setup_agent(lang="es")
        memory = self.data / "hermes" / "memories" / "USER.md"
        memory.parent.mkdir()
        memory.write_text("likes mate")
        self.setup_agent(lang="es", owner_name="Bea")
        self.assertEqual(memory.read_text(), "likes mate")
        self.assertIn("Bea", self.read("SOUL.md"))

    def test_keeps_manual_changes_until_it_has_something_new(self):
        self.setup_agent(lang="es")
        config = self.data / "hermes" / "config.yaml"
        config.write_text("mine: true\n")
        self.setup_agent(lang="es")
        self.assertEqual(config.read_text(), "mine: true\n")
        self.setup_agent(lang="en")
        self.assertIn("deepseek-flash", config.read_text())
        self.assertEqual([p.read_text() for p in (self.data / "backups").rglob("config.yaml")], ["mine: true\n"])

    def test_rejects_bad_answers_and_saves_nothing(self):
        for bad in ({"lang": "fr"}, {"timezone": "Mars/Base"}, {"tone": "x"}, {"owner_name": ""}, {"owner_name": "a\nb"}, {"owner_name": "{{tone}}"}):
            with self.subTest(bad):
                self.assertNotEqual(self.setup_agent(**{"lang": "en", **bad}).returncode, 0)
                self.assertFalse((self.data / "answers.json").exists())

    def test_start_without_setup_explains_itself(self):
        out = self.run_factory("start", "--data", self.data)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("Corré primero el setup", out.stderr)

    def test_no_terminal_explains_itself(self):
        out = subprocess.run([sys.executable, FACTORY, "setup", "--data", str(self.data)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertIn("docker run -it", out.stderr)

    def test_the_whole_conversation(self):
        fake = Fake()

        def press_start(screen):
            code = re.search(r"start=(\w+)", screen)[1]
            fake.message("/start wrong", sender=666666)
            fake.message(f"/start {code}")

        # wrong option first, a zone typed by hand, a bad token, then the good one
        status, screen = self.talk(["2", "9", "", "Yaca", "Ana", "Europe/Rome", "4", "", "", "", "123456789:" + "B" * 35, TOKEN, press_start, KEY], fake)
        self.assertEqual(status, 0, screen)
        for text in ("elegí uno de los números", "no reconoce ese token", "@test_bot", "Hola, Ana", "La clave funciona"):
            self.assertIn(text, screen)
        self.assertNotIn(TOKEN, screen)
        self.assertNotIn(KEY, screen)
        env = self.read(".env")
        for line in (f"TELEGRAM_ALLOWED_USERS={OWNER}\n", f"TELEGRAM_HOME_CHANNEL={OWNER}\n", "TZ=Europe/Rome\n"):
            self.assertIn(line, env)
        self.assertIn("Tono directo", self.read("SOUL.md"))

        # Again, now without services: Enter keeps everything, and only the name changes.
        status, screen = self.talk(["", "", "", "Bea", "", "", "", "", "", "", "", ""])
        self.assertEqual(status, 0, screen)
        self.assertEqual(self.read(".env"), env)
        self.assertIn("Bea", self.read("SOUL.md"))
        self.assertIn("Tono directo", self.read("SOUL.md"))

    def test_without_internet_the_number_is_typed_by_hand(self):
        status, screen = self.talk(["1", "", "", "Ana", "", "", "", "", "", TOKEN, "abc", str(OWNER), KEY])
        self.assertEqual(status, 0, screen)
        self.assertIn("could not be checked", screen)
        self.assertIn(f"TELEGRAM_ALLOWED_USERS={OWNER}\n", self.read(".env"))

    def test_check_finds_template_mistakes(self):
        broken = self.dir / "broken"
        for lang, name in (("en", "SOUL.md.tmpl"), ("es", "OTHER.md")):
            (broken / "data" / lang).mkdir(parents=True)
            (broken / "data" / lang / name).write_text("{{model_key}} {{nobody}}")
        (broken / "template.yaml").write_text(yaml.safe_dump({
            "name": "broken", "languages": ["en", "es"], "include": ["common:telegram.yaml"],
            "questions": [{"id": "color", "type": "text", "prompt": {"en": "Color?"}}]}))
        out = self.run_factory("check", template=broken).stderr
        for text in ("color.prompt: no translation for es", "'model_key' is a secret", "'nobody' has no question", "data/es/SOUL.md.tmpl: missing"):
            self.assertIn(text, out)

    def test_messages_are_translated(self):
        messages = yaml.safe_load((HOME / "factory" / "messages.yaml").read_text())
        for key, text in messages.items():
            self.assertEqual(set(text), {"en", "es", "pt"}, key)
            self.assertEqual(len({frozenset(re.findall(r"{\w+}", t)) for t in text.values()}), 1, key)


if __name__ == "__main__":
    unittest.main()
