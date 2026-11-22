"""Load the CS "Chat Monitoring" workbook once, on a database that has no chats yet.

Runs inside `migrate`, so a new server gets the locals, concerns, CS agents and chats without a manual step.
It is skipped when the file is missing, when chats already exist, or when CHAT_MONITORING_AUTO_IMPORT is off.
A problem with the file never stops the migration: the warning says so and the Import page can be used instead.
"""

import sys
import types
from pathlib import Path

from django.conf import settings
from django.db import migrations

from chat_monitoring.services.importer import import_workbook


def import_initial_workbook(apps, schema_editor):
    if not getattr(settings, "CHAT_MONITORING_AUTO_IMPORT", False):
        return
    path = Path(settings.CHAT_MONITORING_IMPORT_FILE)
    out = sys.stderr
    if not path.is_file():
        out.write(f"\n  chat_monitoring: no workbook at {path}, skipping the first import.\n")
        return
    ChatReport = apps.get_model("chat_monitoring", "ChatReport")
    if ChatReport.objects.using(schema_editor.connection.alias).exists():
        return
    models = types.SimpleNamespace(
        ChatReport=ChatReport,
        ConcernType=apps.get_model("chat_monitoring", "ConcernType"),
        CSProfile=apps.get_model("chat_monitoring", "CSProfile"),
        Local=apps.get_model("chat_monitoring", "Local"),
        User=apps.get_model(*settings.AUTH_USER_MODEL.split(".")),
        Group=apps.get_model("auth", "Group"),
    )
    try:
        result = import_workbook(path, models=models)
    except Exception as exc:  # noqa: BLE001 - never block a deployment on a bad spreadsheet
        out.write(f"\n  chat_monitoring: first import failed ({exc}). Nothing was imported; use Chat Monitoring > Import.\n")
        return
    out.write(
        f"\n  chat_monitoring: imported {result['created']} chats, {len(result['new_agents'])} CS agents, "
        f"{len(result['new_locals'])} new locals, {len(result['new_concerns'])} new concerns "
        f"({result['skipped']} rows skipped).\n"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("auth", "0001_initial"),
        ("chat_monitoring", "0002_seed_lookups"),
    ]
    operations = [migrations.RunPython(import_initial_workbook, migrations.RunPython.noop)]
