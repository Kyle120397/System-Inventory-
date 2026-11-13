"""Start a local Mailpit inbox for captured SMTP during development."""

import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

from django.conf import settings

PID_PATH = Path(os.getenv("MAILPIT_PID_FILE", "/tmp/wni-mailpit.pid"))
SMTP_HOST = os.getenv("EMAIL_HOST", "127.0.0.1")
SMTP_PORT = int(os.getenv("EMAIL_PORT", "1025"))
UI_HOST = os.getenv("MAILPIT_UI_HOST", "127.0.0.1")
UI_PORT = int(os.getenv("MAILPIT_UI_PORT", "8025"))


def mailpit_binary():
    found = shutil.which("mailpit")
    if found:
        return Path(found)
    candidate = Path(settings.BASE_DIR) / "tools" / "mailpit"
    if candidate.exists() and os.access(candidate, os.X_OK):
        return candidate
    return None


def port_open(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((host, port)) == 0


def install_hint():
    return (
        "Mailpit is not installed. Tickets can still be saved, but local mail "
        "will not appear in the inbox.\n"
        "Install a free local inbox (no accounts needed):\n"
        "  curl -sL https://github.com/axllent/mailpit/releases/latest/download/mailpit-linux-amd64.tar.gz | tar xz\n"
        "  mkdir -p tools && mv mailpit tools/mailpit && chmod +x tools/mailpit\n"
        "On Arch Linux you can also install the mailpit package if available.\n"
        "Then run: python manage.py runlocal\n"
        f"Inbox UI: http://{UI_HOST}:{UI_PORT}   SMTP: {SMTP_HOST}:{SMTP_PORT}\n"
        "See docs/ticketing-email.md."
    )


def start_mailpit():
    """Return True if this process started Mailpit."""
    if port_open(SMTP_HOST, SMTP_PORT):
        return False
    binary = mailpit_binary()
    if binary is None:
        raise FileNotFoundError(install_hint())
    process = subprocess.Popen(
        [
            str(binary),
            "--smtp",
            f"{SMTP_HOST}:{SMTP_PORT}",
            "--listen",
            f"{UI_HOST}:{UI_PORT}",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    PID_PATH.write_text(str(process.pid), encoding="utf-8")
    for _ in range(20):
        if port_open(SMTP_HOST, SMTP_PORT):
            return True
        if process.poll() is not None:
            PID_PATH.unlink(missing_ok=True)
            raise RuntimeError("Mailpit exited before the SMTP port opened.")
        time.sleep(0.15)
    return True


def stop_mailpit_if_started():
    if not PID_PATH.exists():
        return
    try:
        pid = int(PID_PATH.read_text(encoding="utf-8").strip())
    except ValueError:
        PID_PATH.unlink(missing_ok=True)
        return
    try:
        os.kill(pid, 15)
    except OSError:
        pass
    PID_PATH.unlink(missing_ok=True)
