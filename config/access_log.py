"""Print one line per request (user, method, path, status, time) to the console.

Enabled from config/wsgi.py when WSGI_ACCESS_LOG=True is set in .env.
Query strings are left out on purpose so search terms and tokens don't land in the log.

AccessLogUserMiddleware (a Django middleware, listed in settings.MIDDLEWARE after
AuthenticationMiddleware) records who made the request; Django's request.META is the
same dict as the WSGI environ, so the WSGI-level logger can read it back.
"""

import sys
import time
from datetime import datetime

USER_ENVIRON_KEY = "activationrecords.username"


class AccessLogUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            request.META[USER_ENVIRON_KEY] = user.get_username()
        return response


class AccessLogMiddleware:
    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        started = time.perf_counter()
        status_holder = {}

        def logging_start_response(status, headers, exc_info=None):
            status_holder["status"] = status.split(" ", 1)[0]
            return start_response(status, headers, exc_info)

        try:
            return self.app(environ, logging_start_response)
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000
            client = environ.get("HTTP_X_FORWARDED_FOR") or environ.get("REMOTE_ADDR", "-")
            line = "{time} {client} {user} {method} {path} {status} {ms:.0f}ms".format(
                time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                client=client.split(",")[0].strip(),
                user=environ.get(USER_ENVIRON_KEY, "-"),
                method=environ.get("REQUEST_METHOD", "-"),
                path=environ.get("PATH_INFO", "-"),
                status=status_holder.get("status", "500"),
                ms=elapsed_ms,
            )
            print(line, file=sys.stdout, flush=True)
