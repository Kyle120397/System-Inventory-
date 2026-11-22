from django.core.management.base import BaseCommand, CommandError

from chat_monitoring.services.importer import import_workbook


class Command(BaseCommand):
    help = "Import the 'Chat Monitoring' xlsx (one sheet per month). Re-running skips rows already imported."

    def add_arguments(self, parser):
        parser.add_argument("path")
        parser.add_argument("--dry-run", action="store_true", help="Parse and report without saving.")

    def handle(self, *args, **options):
        try:
            result = import_workbook(options["path"], dry_run=options["dry_run"])
        except (OSError, ValueError) as exc:
            raise CommandError(str(exc))
        for name in ("sheets", "created", "duplicates", "blank", "skipped", "time_missing"):
            self.stdout.write(f"{name}: {result.get(name, 0)}")
        self.stdout.write("new locals: " + (", ".join(result["new_locals"]) or "none"))
        self.stdout.write("new agents: " + (", ".join(result["new_agents"]) or "none"))
        self.stdout.write("new concerns: " + (", ".join(result["new_concerns"]) or "none"))
        for line in result["errors"]:
            self.stdout.write(line)
        if result["dry_run"]:
            self.stdout.write("Dry run: nothing was saved.")
