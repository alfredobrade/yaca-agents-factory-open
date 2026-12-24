#!/usr/bin/env python3
"""Yaca Agents Factory: asks a few questions and turns a template into a working Hermes agent.

  factory.py setup  [--answers FILE] [--secrets-env FILE] [--non-interactive]   ask, save and write the agent's files
  factory.py start                                                              refresh the files and run the agent
  factory.py check                                                              validate the template

The template is the folder in YACA_TEMPLATE (or --template). Everything about one agent lives in YACA_DATA (or --data):
  answers.json        answers that are not secret
  hermes/             the agent's home (HERMES_HOME): SOUL.md, config.yaml, memories, sessions
  hermes/.env         keys, mode 600. Never printed, never in answers.json or in a rendered file. They have to be here:
                      Hermes's reminders read them from this file and not from the container's environment
  backups/            what a file had before the factory replaced it
  rendered.json       what the factory last wrote, to replace a file only when the factory has something new to say
"""
from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import os
import re
import shutil
import sys
import time
import zoneinfo
from pathlib import Path

import yaml

import checks

ROOT = Path(__file__).resolve().parent
COMMON = ROOT.parent / "templates" / "_common"
MESSAGES = yaml.safe_load((ROOT / "messages.yaml").read_text(encoding="utf-8"))
LANGUAGES = {"en": "English", "es": "Español", "pt": "Português"}
TYPES = {"text", "select", "bool", "timezone", "secret"}
PLACEHOLDER = re.compile(r"\{\{\s*([a-z0-9_]+)(?::([a-z_]+))?\s*\}\}")
TRANSLATED = ("prompt", "help", "pattern_help", "default", "text_true", "text_false")


class Problem(SystemExit):
    """Something the person can fix. Shown as a plain message."""


def tr(value, lang: str):
    """A text is either the same for everybody or a map by language."""
    return value[lang] if isinstance(value, dict) else value


def say(lang: str, key: str, **values) -> str:
    return tr(MESSAGES[key], lang).format(**values)


# ------------------------------------------------------------------ template
def load_template(tdir: Path) -> dict:
    try:
        spec = yaml.safe_load((tdir / "template.yaml").read_text(encoding="utf-8"))
        # Shared blocks go first; a template replaces one of their questions by using the same id.
        questions: dict[str, dict] = {}
        for name in spec.get("include", []):
            path = COMMON / name.removeprefix("common:") if name.startswith("common:") else tdir / name
            block = yaml.safe_load(path.read_text(encoding="utf-8"))
            questions.update({q["id"]: q for q in block.get("questions", [])})
            spec["answer_env"] = {**block.get("answer_env", {}), **spec.get("answer_env", {})}
    except FileNotFoundError as e:
        raise Problem(f"Template file not found: {e.filename}")
    except yaml.YAMLError as e:
        raise Problem(f"Invalid YAML in the template: {e}")
    own = [q["id"] for q in spec.get("questions") or []]
    problems = [f"duplicate question id '{i}'" for i in sorted({i for i in own if own.count(i) > 1})]
    questions.update({q["id"]: q for q in spec.get("questions") or []})
    spec["questions"] = list(questions.values())
    spec.setdefault("languages", list(LANGUAGES))
    for q in spec["questions"]:
        if q.get("type") == "select":
            q["options"] = [o for o in q.get("options") or [] if o.get("lang", spec["languages"][0]) in spec["languages"]]
    problems += validate_template(spec, tdir)
    if problems:
        raise Problem("The template has problems:\n  - " + "\n  - ".join(problems))
    return spec


def validate_template(spec: dict, tdir: Path) -> list[str]:
    langs, errs = spec["languages"], []

    def translated(value, where: str) -> None:
        if isinstance(value, dict) and (missing := [x for x in langs if x not in value]):
            errs.append(f"{where}: no translation for {', '.join(missing)}")

    if unknown := set(langs) - set(LANGUAGES):
        errs.append(f"unknown languages {sorted(unknown)}")
    translated(spec.get("title", spec.get("name")), "title")
    envs: list[str] = []
    for q in spec["questions"]:
        qid, kind = q["id"], q.get("type")
        if not re.fullmatch(r"[a-z0-9_]+", qid) or qid == "lang":
            errs.append(f"question id '{qid}' must be lowercase letters, digits or _, and not 'lang'")
        if kind not in TYPES:
            errs.append(f"{qid}: type '{kind}' not in {sorted(TYPES)}")
        if "prompt" not in q:
            errs.append(f"{qid}: missing prompt")
        for key in TRANSLATED:
            translated(q.get(key), f"{qid}.{key}")
        if kind in ("select", "timezone"):
            options = q.get("options") or []
            if not options or any("value" not in o or "label" not in o for o in options):
                errs.append(f"{qid}: options need value and label")
                continue
            for o in options:
                translated(o["label"], f"{qid}.{o['value']}.label")
                translated(o.get("text"), f"{qid}.{o['value']}.text")
            for lang in langs if not errs else []:
                default = tr(q.get("default"), lang)
                if default is not None and default not in [o["value"] for o in options]:
                    errs.append(f"{qid}: default '{default}' is not one of the options")
        if kind == "secret":
            if not q.get("env"):
                errs.append(f"{qid}: a secret needs 'env', the variable or variables that receive it")
            envs += env_names(q)
        try:
            re.compile(q.get("pattern", ""))
        except re.error as e:
            errs.append(f"{qid}: bad pattern ({e})")
    errs += [f"env '{e}' used twice" for e in sorted({e for e in envs if envs.count(e) > 1})]

    # Every language has the same files, and every placeholder is a question that is not secret.
    kinds = {q["id"]: q.get("type") for q in spec["questions"]}
    names = {lang: {p.relative_to(tdir / "data" / lang) for p in files_in(tdir / "data" / lang)} for lang in langs}
    for lang in langs:
        for name in sorted(set().union(*names.values()) - names[lang]):
            errs.append(f"data/{lang}/{name}: missing, other languages have it")
    for f in [p for part in ("all", *langs) for p in files_in(tdir / "data" / part) if p.suffix == ".tmpl"]:
        for m in PLACEHOLDER.finditer(f.read_text(encoding="utf-8")):
            options = next((q.get("options", []) for q in spec["questions"] if q["id"] == m[1]), [])
            if m[2] not in (None, "value", "label") and not (options and all(m[2] in o for o in options)):
                errs.append(f"{f.relative_to(tdir)}: '{m[1]}:{m[2]}' is not a field of every option of that question")
            if m[1] != "lang" and kinds.get(m[1], "secret") == "secret":
                errs.append(f"{f.relative_to(tdir)}: '{m[1]}' " + ("is a secret and cannot go in a file" if m[1] in kinds else "has no question"))
    return errs


def files_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.is_file()) if folder.exists() else []


def env_names(q: dict) -> list[str]:
    env = q.get("env") or []
    return env if isinstance(env, list) else [env]


# ------------------------------------------------------------------ questions
def error_in(q: dict, value, lang: str) -> str | None:
    kind = q["type"]
    if kind == "select":
        return None if value in [o["value"] for o in q["options"]] else say(lang, "pick_one")
    if kind == "timezone":
        return None if value in zoneinfo.available_timezones() else say(lang, "bad_timezone")
    if kind == "bool":
        return None if isinstance(value, bool) else say(lang, "yes_or_no")
    if not isinstance(value, str) or "\n" in value:
        return say(lang, "bad_format")
    if not value:
        return say(lang, "required") if q.get("required", True) else None
    if q.get("pattern") and not re.fullmatch(q["pattern"], value):
        return tr(q.get("pattern_help"), lang) or say(lang, "bad_format")
    return None


def ask(q: dict, lang: str, current):
    """Ask until the answer is valid. Enter keeps `current`, the earlier answer or the default."""
    kind, options = q["type"], q.get("options", [])
    print(f"\n{tr(q['prompt'], lang)}")
    if q.get("help"):
        print("  " + tr(q["help"], lang).strip().replace("\n", "\n  "))
    for i, o in enumerate(options, 1):
        print(f"  {i}) {tr(o['label'], lang)}{'  *' if o['value'] == current else ''}")
    known = current in [o["value"] for o in options]
    if kind == "bool":
        hint = say(lang, "yes_no") + (f" [{say(lang, 'yes' if current else 'no')}]" if current is not None else "")
    elif options:
        hint = say(lang, "number") + (f" [{'*' if known else current}]" if current else "")
    else:
        hint = f"[{current}]" if current else ""
        if current and not q.get("required", True):
            hint += " " + say(lang, "dash_clears")
    while True:
        raw = input(f"  > {hint}{' ' if hint else ''}").strip()
        if not raw:
            value = current if current is not None else ""
        elif options:
            value = options[int(raw) - 1]["value"] if re.fullmatch(r"[1-9][0-9]?", raw) and int(raw) <= len(options) else raw
        elif kind == "bool":
            value = {"y": True, "s": True, "n": False}.get(raw[0].lower())
        else:
            value = "" if raw == "-" and not q.get("required", True) else raw
        if not (error := error_in(q, value, lang)):
            return value
        print(f"  x {error}")


def ask_secret(q: dict, lang: str, current: str | None, secrets: dict, option: dict | None) -> str:
    print(f"\n{tr(q['prompt'], lang)}")
    if q.get("help"):
        print("  " + tr(q["help"], lang).strip().replace("\n", "\n  "))
    if option:
        print("  " + say(lang, "key_at", url=option["key_url"]))
    if current:
        print("  " + say(lang, "keep_secret"))
    elif q.get("pair") == "telegram" and (found := pair(lang, secrets.get("TELEGRAM_BOT_TOKEN", ""))):
        return found
    while True:
        value = getpass.getpass("  > " + say(lang, "hidden") + " ").strip() or current or ""
        if error := error_in(q, value, lang):
            print(f"  x {error}")
            continue
        if q.get("verify") and value != current:
            print("  " + say(lang, "checking"))
            state, detail = checks.VERIFY[q["verify"]](value, option)
            print("  " + say(lang, f"{q['verify']}_{state}", detail=detail))
            if state == "bad":
                continue
        return value


def pair(lang: str, token: str) -> str | None:
    """The person opens a link to their bot and presses Start: that tells who they are. None = type the number by hand."""
    state, username = checks.telegram(token)
    if state != "ok":
        return None
    link, code = checks.pairing_link(username)
    print("  " + say(lang, "pair", link=link, code=code).strip().replace("\n", "\n  "))
    try:
        found = checks.wait_for_owner(token, code)
    except KeyboardInterrupt:
        found = None
    if not found:
        print("\n  " + say(lang, "pair_failed").strip().replace("\n", "\n  "))
        return None
    print("  " + say(lang, "pair_ok", name=found[1]))
    return found[0]


def read_env(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    pairs = (line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines() if "=" in line and not line.startswith("#"))
    return {k.strip(): v.strip() for k, v in pairs}


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    tmp = path.with_name(path.name + ".tmp")
    tmp.unlink(missing_ok=True)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fh:
        fh.write(text)
    tmp.replace(path)


def cmd_setup(args) -> int:
    spec, out = load_template(args.template), args.data
    out.mkdir(parents=True, exist_ok=True)
    if not os.access(out, os.W_OK):
        raise Problem(f"Cannot write in {out}")
    before = read_json(out / "answers.json")
    given = read_json(Path(args.answers)) if args.answers else {}
    old_secrets = read_env(out / "hermes" / ".env")
    new_secrets = read_env(Path(args.secrets_env)) if args.secrets_env else {}
    interactive = not args.non_interactive

    lang = given.get("lang") or before.get("lang")
    if interactive and "lang" not in given and len(spec["languages"]) > 1:
        lang = ask_language(spec["languages"], lang)
    lang = lang or spec["languages"][0]
    if lang not in spec["languages"]:
        raise Problem(f"lang: '{lang}' is not one of {spec['languages']}")

    if interactive:
        print("\n" + say(lang, "welcome", title=tr(spec.get("title", spec["name"]), lang)).strip())
    if before.get("lang") != lang:  # another language for the setup: the agent follows, unless told otherwise
        before = {k: v for k, v in before.items() if k not in [q["id"] for q in spec["questions"] if speaks(q)]}
    answers, secrets = {"lang": lang}, {}
    for q in spec["questions"]:
        qid = q["id"]
        if q["type"] == "secret":
            name = env_names(q)[0]
            option = None
            if q.get("key_for"):  # a key belongs to the service it was made for
                other = next(x for x in spec["questions"] if x["id"] == q["key_for"])
                option = next(o for o in other["options"] if o["value"] == answers[q["key_for"]])
            stale = bool(option) and before.get(q["key_for"]) not in (None, answers[q["key_for"]])
            value = new_secrets.get(name) or (None if stale else old_secrets.get(name))
            if interactive and name not in new_secrets:
                value = ask_secret(q, lang, value, secrets, option)
            elif error := error_in(q, value or "", lang):
                raise Problem(f"{name}: {error}")
            secrets.update(dict.fromkeys(env_names(q), value))
            continue
        value = given.get(qid, before.get(qid, tr(q.get("default"), lang)))
        if interactive and qid not in given:
            value = ask(q, lang, None if value is not None and error_in(q, value, lang) else value)
        elif value is None:
            value = False if q["type"] == "bool" else ""
        if error := error_in(q, value, lang):
            raise Problem(f"{qid}: {error}")
        answers[qid] = value

    env = {**secrets, **{name: answers[qid] for name, qid in spec.get("answer_env", {}).items()}}
    write_private(out / "hermes" / ".env", "".join(f"{k}={v}\n" for k, v in env.items()))
    (out / "answers.json").write_text(json.dumps(answers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    render(spec, args.template, out)
    hint = os.environ.get("YACA_START_HINT") or say(lang, "run_command", image=os.environ.get("YACA_IMAGE", "yaca-agent"))
    print("\n" + say(lang, "updated" if before else "done", command=hint).strip())
    return 0


def ask_language(languages: list[str], current: str | None) -> str:
    print("Language / Idioma")
    for i, x in enumerate(languages, 1):
        print(f"  {i}) {LANGUAGES[x]}{'  *' if x == current else ''}")
    while True:
        raw = input("  > ").strip()
        if not raw and current:
            return current
        if raw in map(str, range(1, len(languages) + 1)):
            return languages[int(raw) - 1]


# ------------------------------------------------------------------ files
def agent_language(spec: dict, answers: dict) -> str:
    """The language the agent speaks, which can differ from the one the questions were asked in."""
    for q in filter(speaks, spec["questions"]):
        return next(o["lang"] for o in q["options"] if o["value"] == answers[q["id"]])
    return answers["lang"]


def speaks(q: dict) -> bool:
    """Whether this is the question that decides the agent's language."""
    return any("lang" in o for o in q.get("options", []))


def text_for(q: dict, value, mode: str | None, lang: str) -> str:
    if mode == "value":
        return str(value)
    if q["type"] in ("select", "timezone"):
        o = next((o for o in q["options"] if o["value"] == value), {"label": value})
        return tr(o["label"] if mode == "label" else o[mode] if mode else o.get("text", o["label"]), lang)
    if q["type"] == "bool":
        return tr(q.get("text_true" if value else "text_false", ""), lang)
    return str(value).strip()


def render_text(text: str, spec: dict, answers: dict, lang: str) -> str:
    questions = {q["id"]: q for q in spec["questions"]}
    out = []
    for line in text.splitlines():
        parts = [lang if m[1] == "lang" else text_for(questions[m[1]], answers[m[1]], m[2], lang) for m in PLACEHOLDER.finditer(line)]
        if parts and not any(parts):
            continue  # nothing to say: an optional answer left empty takes its line with it
        values = iter(parts)
        out.append(PLACEHOLDER.sub(lambda _: next(values), line))
    return "\n".join(out) + "\n"


def render(spec: dict, tdir: Path, out: Path) -> list[str]:
    """Write the agent's files. `once` files belong to the agent from the start. The others are replaced only if the
    factory's version changed since last time, and what they had goes to backups/."""
    answers = read_json(out / "answers.json")
    lang = agent_language(spec, answers)
    seen, written = read_json(out / "rendered.json"), []
    for part in ("all", lang):
        for f in files_in(tdir / "data" / part):
            name = str(f.relative_to(tdir / "data" / part)).removesuffix(".tmpl")
            body = f.read_text(encoding="utf-8")
            if f.suffix == ".tmpl":
                body = render_text(body, spec, answers, lang)
            target, digest = out / "hermes" / name, hashlib.sha256(body.encode()).hexdigest()
            if target.exists():
                if spec.get("files", {}).get(name, {}).get("mode") == "once" or seen.get(name) == digest:
                    continue
                if target.read_text(encoding="utf-8") != body:
                    backup = out / "backups" / time.strftime("%Y%m%d-%H%M%S") / name
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(target, backup)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
            seen[name] = digest
            written.append(name)
    (out / "rendered.json").write_text(json.dumps(seen, indent=2) + "\n", encoding="utf-8")
    return written


def cmd_start(args) -> int:
    env = read_env(args.data / "hermes" / ".env")
    if not env or not (args.data / "answers.json").exists():
        time.sleep(5)  # Docker restarts the container at once: this keeps the log readable
        raise Problem("This agent is not set up yet. Run the setup first.\n"
                      "Este agente todavía no está configurado. Corré primero el setup.\n"
                      "Este agente ainda não está configurado. Rode primeiro o setup.")
    render(load_template(args.template), args.template, args.data)
    os.environ.update(env, HERMES_HOME=str(args.data / "hermes"))
    os.chdir(args.data / "hermes")
    os.execvp("hermes", ["hermes", "gateway", "run"])


def cmd_check(args) -> int:
    spec = load_template(args.template)
    print(f"OK: {spec['name']} ({len(spec['questions'])} questions, languages: {', '.join(spec['languages'])})")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("setup", cmd_setup), ("start", cmd_start), ("check", cmd_check)):
        c = commands.add_parser(name)
        c.add_argument("--template", type=Path, default=Path(os.environ.get("YACA_TEMPLATE", COMMON.parent / "personal")))
        c.add_argument("--data", type=Path, default=Path(os.environ.get("YACA_DATA", "/data")))
        c.set_defaults(fn=fn)
        if name == "setup":
            c.add_argument("--answers", help="JSON file with answers, not asked again")
            c.add_argument("--secrets-env", help="file with NAME=value lines, not asked again")
            c.add_argument("--non-interactive", action="store_true", help="ask nothing: use the files, earlier answers and defaults")
    args = p.parse_args()
    try:
        return args.fn(args)
    except (KeyboardInterrupt, EOFError) as e:
        hint = "\nThe questions need a terminal: run it with `docker run -it`." if isinstance(e, EOFError) else ""
        print(f"\nNothing was saved.{hint}", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
