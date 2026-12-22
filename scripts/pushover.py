#!/usr/bin/env python3
"""Send Pushover notifications. Credentials live in the desktop keyring."""
import argparse
import getpass
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.pushover.net/1/"
SETUP_HINT = "run this in a terminal: ~/.claude/skills/pushover/scripts/pushover.py setup"


def die(msg):
    sys.exit(f"pushover: {msg}")


def keyring(action, key, value=None):
    cmd = ["secret-tool", action]
    if action == "store":
        cmd.append(f"--label=Pushover {key}")
    cmd += ["service", "claude-pushover", "key", key]
    try:
        return subprocess.run(cmd, input=value or "", capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        die("secret-tool is not installed (package: libsecret)")
    except subprocess.TimeoutExpired:
        die("keyring did not answer in 60s; it may be locked")


def load(key):
    r = keyring("lookup", key)
    value = r.stdout.strip()
    if not value:
        detail = f" ({r.stderr.strip()})" if r.stderr.strip() else ""
        die(f"no {key} key in the keyring{detail}; {SETUP_HINT}")
    return value


def post(endpoint, fields):
    req = urllib.request.Request(API + endpoint, data=urllib.parse.urlencode(fields).encode())
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.load(resp)
    except urllib.error.HTTPError as e:
        try:
            errors = "; ".join(json.load(e)["errors"])
        except (ValueError, KeyError, TypeError):
            errors = e.reason
        die(f"HTTP {e.code}: {errors}")
    except (OSError, ValueError) as e:
        die(f"request failed: {e}")
    if body.get("status") != 1:
        die(f"rejected: {body.get('errors', body)}")
    return body


def setup(_args):
    if not sys.stdin.isatty():
        die("setup needs a real terminal for hidden input")
    print("Application token: create an app at https://pushover.net/apps/build")
    print("User key: shown at https://pushover.net after login\n")
    token = getpass.getpass("Application API token (hidden): ").strip()
    user = getpass.getpass("User key (hidden): ").strip()
    if not token or not user:
        die("both keys are required; nothing saved")
    info = post("users/validate.json", {"token": token, "user": user})
    for key, value in (("token", token), ("user", user)):
        r = keyring("store", key, value)
        if r.returncode:
            die(f"could not save {key}: {r.stderr.strip()}")
    print("Valid, saved to keyring. Devices:", ", ".join(info.get("devices", [])) or "none")


def send(args):
    message = args.message
    if message is None:
        if sys.stdin.isatty():
            die("give a message as an argument or on stdin")
        message = sys.stdin.read()
    message = message.strip()
    if not message:
        die("message is empty")
    for name, value, limit in (("message", message, 1024), ("title", args.title, 250),
                               ("url", args.url, 512), ("url-title", args.url_title, 100)):
        if value and len(value) > limit:
            die(f"{name} is {len(value)} characters; the limit is {limit}")
    fields = {"message": message, "title": args.title, "priority": args.priority,
              "url": args.url, "url_title": args.url_title,
              "sound": args.sound, "device": args.device}
    fields = {k: v for k, v in fields.items() if v is not None}
    if args.dry_run:
        print(json.dumps(fields, indent=2, ensure_ascii=False))
        return
    body = post("messages.json", {**fields, "token": load("token"), "user": load("user")})
    print(f"accepted by Pushover (request {body.get('request')})")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    sub.add_parser("setup", help="validate and store credentials").set_defaults(func=setup)
    s = sub.add_parser("send", help="send a message (argument or stdin)")
    s.add_argument("message", nargs="?")
    s.add_argument("--title", default="Claude Code")
    s.add_argument("--priority", type=int, choices=[-2, -1, 0, 1], default=0)
    for opt in ("--url", "--url-title", "--sound", "--device"):
        s.add_argument(opt)
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=send)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
