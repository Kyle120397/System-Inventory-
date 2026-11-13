import atexit
import sys

from django.core.management import BaseCommand, call_command

from it_ticketing.local_mail import (
    SMTP_HOST,
    SMTP_PORT,
    UI_HOST,
    UI_PORT,
    install_hint,
    port_open,
    start_mailpit,
    stop_mailpit_if_started,
)


class Command(BaseCommand):
    help = "Start Mailpit if needed, then run the Django development server."

    def run_from_argv(self, argv):
        started = False
        already = port_open(SMTP_HOST, SMTP_PORT)
        try:
            started = start_mailpit()
        except FileNotFoundError as exc:
            from django.conf import settings
            settings.EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
            self.stderr.write(self.style.WARNING(str(exc)))
            self.stderr.write(self.style.WARNING(
                "Falling back to console email. Messages will print in this terminal."
            ))
        except RuntimeError as exc:
            self.stderr.write(self.style.ERROR(str(exc)))
            self.stderr.write(install_hint())
        else:
            if started:
                self.stdout.write(self.style.SUCCESS(
                    f"Mailpit started. Inbox: http://{UI_HOST}:{UI_PORT}  SMTP: {SMTP_HOST}:{SMTP_PORT}"
                ))
            elif already:
                self.stdout.write(
                    f"Mailpit already running. Inbox: http://{UI_HOST}:{UI_PORT}"
                )
        if started:
            atexit.register(stop_mailpit_if_started)
        call_command("runserver", *argv[2:], stdout=self.stdout, stderr=self.stderr)
        if started:
            stop_mailpit_if_started()
            atexit.unregister(stop_mailpit_if_started)

    def handle(self, *args, **options):
        self.run_from_argv([sys.argv[0], "runlocal", *args])
