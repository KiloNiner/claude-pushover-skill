#!/usr/bin/env python3
"""Send Pushover notifications.

Credentials live in the desktop keyring, or in a private file if secret-tool is missing.
"""
import argparse
import getpass
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.pushover.net/1/"
CRED_FILE = os.path.expanduser("~/.config/claude-pushover/credentials.json")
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


def has_keyring():
    return shutil.which("secret-tool") is not None


def file_load(key):
    try:
        with open(CRED_FILE) as f:
            mode = stat.S_IMODE(os.fstat(f.fileno()).st_mode)
            if mode & 0o077:
                die(f"{CRED_FILE} is accessible to other users (mode {mode:o}); run: chmod 600 {CRED_FILE}")
            value = json.load(f).get(key)
    except FileNotFoundError:
        die(f"no credentials saved; {SETUP_HINT}")
    except (OSError, ValueError, AttributeError) as e:
        die(f"cannot read {CRED_FILE}: {e}")
    if not value:
        die(f"no {key} key in {CRED_FILE}; {SETUP_HINT}")
    return value


def file_store(creds):
    folder = os.path.dirname(CRED_FILE)
    tmp = None
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        # Explicit chmods: they also drop permissive ACLs inherited on Synology.
        os.chmod(folder, 0o700)
        fd, tmp = tempfile.mkstemp(dir=folder)
        with os.fdopen(fd, "w") as f:
            os.chmod(tmp, 0o600)
            json.dump(creds, f)
        os.replace(tmp, CRED_FILE)
    except OSError as e:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
        die(f"could not save {CRED_FILE}: {e}")


def load(key):
    if not has_keyring():
        return file_load(key)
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
    if has_keyring():
        for key, value in (("token", token), ("user", user)):
            r = keyring("store", key, value)
            if r.returncode:
                die(f"could not save {key}: {r.stderr.strip()}")
        where = "keyring"
    else:
        file_store({"token": token, "user": user})
        where = f"{CRED_FILE} (unencrypted, readable only by you)"
    print(f"Valid, saved to {where}. Devices:", ", ".join(info.get("devices", [])) or "none")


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
