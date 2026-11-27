"""Import the 2026 inventory workbook (monthly sheets) into releases and F.E. collections.

    python manage.py import_inventory_workbook "INVENTORY ... 2026.xlsx" --user carl --dry-run
    python manage.py import_inventory_workbook "INVENTORY ... 2026.xlsx" --user carl \
        --map "MERCUSYS MR30G=Mercusys 30G AC 1200"

Always run with --dry-run first and read the summary. Rows already imported are
skipped, so running it again is safe. Stock counts are never changed.

--update-collections corrects F.E. collection days imported before (status,
amounts, names, dates) from the sheet. Edits made in the portal to those days are
replaced by the sheet's values.
"""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from inventory.workbook_import import MONTH_SHEETS, import_workbook


class Command(BaseCommand):
    help = "Import releases and F.E. collections from the 2026 Excel workbook (history only)."

    def add_arguments(self, parser):
        parser.add_argument("path", help="The .xlsx workbook")
        parser.add_argument("--user", required=True, help="Username recorded as who imported the rows")
        parser.add_argument("--map", action="append", default=[], metavar='"EXCEL NAME=Product name"',
                            help="Match an Excel equipment name to a product (repeat for each name)")
        parser.add_argument("--sheets", nargs="+", choices=MONTH_SHEETS, help="Only these month sheets")
        parser.add_argument("--dry-run", action="store_true", help="Show what would be imported; save nothing")
        parser.add_argument("--update-collections", action="store_true",
                            help="Correct collection days imported before from the sheet instead of skipping them")

    def handle(self, *args, path, user, map, sheets, dry_run, update_collections, **options):
        account = get_user_model().objects.filter(username=user).first()
        if account is None:
            raise CommandError(f'No user "{user}".')
        name_map = {}
        for item in map:
            if "=" not in item:
                raise CommandError(f'--map needs "EXCEL NAME=Product name", got "{item}".')
            excel, product = item.split("=", 1)
            name_map[excel.strip()] = product.strip()

        report = import_workbook(path, user=account, name_map=name_map, sheets=sheets, dry_run=dry_run,
                                 update_collections=update_collections)

        out = self.stdout
        out.write(self.style.MIGRATE_HEADING("DRY RUN, nothing saved" if dry_run else "Imported"))
        extra = f" {'Corrected':>10}" if update_collections else ""
        out.write(f"{'Month':<6} {'Releases':>9} {'Collections':>12}{extra}")
        for sheet in report.releases:
            fixed = f" {report.collections_updated.get(sheet, 0):>10}" if update_collections else ""
            out.write(f"{sheet:<6} {report.releases[sheet]:>9} {report.collections[sheet]:>12}{fixed}")
        fixed = f" {sum(report.collections_updated.values()):>10}" if update_collections else ""
        out.write(f"{'Total':<6} {sum(report.releases.values()):>9} {sum(report.collections.values()):>12}{fixed}")
        if report.skipped_existing:
            out.write(f"Already imported before (skipped): {report.skipped_existing}")
        out.write(self.style.MIGRATE_HEADING("Equipment names"))
        for excel, product in sorted(report.products_matched.items()):
            note = "  (new product)" if product in report.products_created else ""
            out.write(f"  {excel}  ->  {product}{note}")
        if report.unknown_values:
            out.write(self.style.WARNING("Values the portal does not know (imported with a fallback):"))
            for key, count in sorted(report.unknown_values.items()):
                out.write(f"  {key}  x{count}")
        for warning in report.warnings:
            out.write(self.style.WARNING(warning))
        if dry_run:
            out.write("Check the names above. Add --map for any that should match an existing product, then run again without --dry-run.")
