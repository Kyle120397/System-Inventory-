"""Create standard groups without changing accounts or existing custom groups."""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.modules import standard_roles


class Command(BaseCommand):
    help = "Create Viewer, Editor and Manager groups for each module. Existing groups and user memberships are preserved."

    @transaction.atomic
    def handle(self, *args, **options):
        available = {
            f"{permission.content_type.app_label}.{permission.codename}": permission
            for permission in Permission.objects.select_related("content_type")
        }
        for name, required in standard_roles():
            missing = required - available.keys()
            if missing:
                raise CommandError("Run migrations first. Missing permissions: " + ", ".join(sorted(missing)))
            group, created = Group.objects.get_or_create(name=name)
            if created:
                group.permissions.set([available[permission] for permission in sorted(required)])
                self.stdout.write(f"Created {name}: {len(required)} permissions")
            else:
                self.stdout.write(f"Kept existing group: {name}")
                current = {f"{permission.content_type.app_label}.{permission.codename}" for permission in group.permissions.select_related("content_type")}
                if required - current:
                    self.stderr.write(self.style.WARNING(f"  Review {name}: {len(required - current)} standard permissions are missing; existing permissions were preserved."))
        self.stdout.write(self.style.SUCCESS("Groups ready. Assign them to users in Django admin. No user memberships were changed."))
