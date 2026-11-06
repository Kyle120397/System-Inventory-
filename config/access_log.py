"""Request access log: one line per request (time, IP, user, method, path, status, duration).

Enabled from config/wsgi.py when WSGI_ACCESS_LOG=True is set in .env. Each line is
printed to the console (when Waitress runs in a window) and appended to a daily file,
logs/access-YYYY-MM-DD.log, so the log can be watched while Waitress runs as a
background service: scripts/windows/watch_access_log.ps1 follows it live.

Optional .env settings:
    WSGI_ACCESS_LOG_DIR        folder for the daily files (default: <project>/logs)
    WSGI_ACCESS_LOG_KEEP_DAYS  days of files to keep (default: 30)

Query strings are left out on purpose so search terms and tokens don't land in the log.

AccessLogUserMiddleware (a Django middleware, listed in settings.MIDDLEWARE after
AuthenticationMiddleware) records who made the request; Django's request.META is the
same dict as the WSGI environ, so the WSGI-level logger can read it back.
"""

import os
import sys
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

USER_ENVIRON_KEY = "activationrecords.username"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class AccessLogUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            request.META[USER_ENVIRON_KEY] = user.get_username()
        return response


class DailyLogFile:
    """Appends lines to <dir>/access-YYYY-MM-DD.log; thread-safe, no file renaming.

    Each write opens, appends and closes the file, so a viewer holding the file open
    never blocks the server, and a new file simply starts at midnight.
    """

    def __init__(self, directory, keep_days):
        self.directory = Path(directory)
        self.keep_days = keep_days
        self._lock = threading.Lock()
        self._current_day = None

    def path_for(self, day):
        return self.directory / f"access-{day:%Y-%m-%d}.log"

    def write(self, line, now=None):
        day = (now or datetime.now()).date()
        with self._lock:
            if day != self._current_day:
                self.directory.mkdir(parents=True, exist_ok=True)
                self._current_day = day
                self._delete_old_files(day)
            with open(self.path_for(day), "a", encoding="utf-8") as handle:
                handle.write(line + "\n")

    def _delete_old_files(self, today):
        if self.keep_days <= 0:
            return
        cutoff = today - timedelta(days=self.keep_days)
        for old in self.directory.glob("access-*.log"):
            try:
                file_day = date.fromisoformat(old.stem[len("access-"):])
            except ValueError:
                continue
            if file_day < cutoff:
                try:
                    old.unlink()
                except OSError:
                    pass


def _default_log_file():
    directory = os.getenv("WSGI_ACCESS_LOG_DIR", "").strip() or "logs"
    path = Path(directory).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    try:
        keep_days = int(os.getenv("WSGI_ACCESS_LOG_KEEP_DAYS", "30"))
    except ValueError:
        keep_days = 30
    return DailyLogFile(path, keep_days)


class AccessLogMiddleware:
    def __init__(self, app, log_file=None):
        self.app = app
        self.log_file = log_file if log_file is not None else _default_log_file()

    def __call__(self, environ, start_response):
        started = time.perf_counter()
        status_holder = {}

        def logging_start_response(status, headers, exc_info=None):
            status_holder["status"] = status.split(" ", 1)[0]
            return start_response(status, headers, exc_info)

        try:
            return self.app(environ, logging_start_response)
        finally:
            self._log(environ, status_holder.get("status", "500"), started)

    def _log(self, environ, status, started):
        # Logging must never break a request, so every failure here is swallowed.
        try:
            now = datetime.now()
            client = environ.get("HTTP_X_FORWARDED_FOR") or environ.get("REMOTE_ADDR", "-")
            line = "{time} {client} {user} {method} {path} {status} {ms:.0f}ms".format(
                time=now.strftime("%Y-%m-%d %H:%M:%S"),
                client=client.split(",")[0].strip(),
                user=environ.get(USER_ENVIRON_KEY, "-"),
                method=environ.get("REQUEST_METHOD", "-"),
                path=environ.get("PATH_INFO", "-"),
                status=status,
                ms=(time.perf_counter() - started) * 1000,
            )
        except Exception:
            return
        try:
            if sys.stdout is not None:
                print(line, file=sys.stdout, flush=True)
        except Exception:
            pass
        try:
            self.log_file.write(line, now)
        except Exception:
            pass
