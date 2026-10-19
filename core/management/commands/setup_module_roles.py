"""Create standard groups without changing accounts or existing custom groups."""

from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from core.modules import business_roles, standard_roles


class Command(BaseCommand):
    help = "Create Corporate view only, TSR and TSR view. Existing memberships and group permissions are preserved unless --sync is specified."

    def add_arguments(self, parser):
        parser.add_argument("--sync", action="store_true", help="Set the three business roles to their documented permissions. Memberships and other groups are unchanged.")
        parser.add_argument("--legacy", action="store_true", help="Compatibility: create the previous twelve module groups instead.")

    @transaction.atomic
    def handle(self, *args, **options):
        if options["sync"] and options["legacy"]:
            raise CommandError("--sync applies only to the three business roles.")
        available = {
            f"{permission.content_type.app_label}.{permission.codename}": permission
            for permission in Permission.objects.select_related("content_type")
        }
        roles = standard_roles() if options["legacy"] else business_roles()
        for name, required in roles:
            missing = required - available.keys()
            if missing:
                raise CommandError("Run migrations first. Missing permissions: " + ", ".join(sorted(missing)))
            group, created = Group.objects.get_or_create(name=name)
            if created or options["sync"]:
                group.permissions.set([available[permission] for permission in sorted(required)])
                self.stdout.write(f"{'Created' if created else 'Updated'} {name}: {len(required)} permissions")
            else:
                self.stdout.write(f"Kept existing group: {name}")
                current = {f"{permission.content_type.app_label}.{permission.codename}" for permission in group.permissions.select_related("content_type")}
                if required - current:
                    self.stderr.write(self.style.WARNING(f"  Review {name}: {len(required - current)} standard permissions are missing; existing permissions were preserved."))
                if current - required and not options["legacy"]:
                    self.stderr.write(self.style.WARNING(f"  Review {name}: {len(current - required)} extra permissions remain. Use --sync only if this role should match the documented definition."))
        self.stdout.write(self.style.SUCCESS("Groups ready. Assign them to users in Django admin. No user memberships were changed."))
