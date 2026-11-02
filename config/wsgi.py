"""
WSGI config for config project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

application = get_wsgi_application()

# Settings (and .env) are loaded by now, so WSGI_ACCESS_LOG can come from .env.
if os.getenv("WSGI_ACCESS_LOG", "").strip().lower() in {"1", "true", "yes", "on"}:
    from config.access_log import AccessLogMiddleware

    application = AccessLogMiddleware(application)
