# Cleanup and request history validation

Validated against the supplied `ActivationRecords(9).zip` in a disposable copy.
No production database, deployed server or remote Git repository was changed.

## Automated checks

- All **161 Django tests passed**, including the existing application tests,
  14 request-history regression tests and 12 cleanup-script tests.
- Django's system check reported no issues.
- Request tests cover full remarks before/after snapshots, adding and clearing
  remarks, initial remarks, unchanged saves, timestamps and editor identity,
  unrelated edits, completion notes, lifecycle transitions, permissions,
  escaped text, invalid forms and transaction rollback.
- Cleanup tests cover preview mode, backups, hash checks, Windows/Linux newline
  differences, modified files, linked paths, protected directories, invalid
  manifests, repeated execution and Git index changes.

## Cleanup rehearsal

The script was applied to a copy with the archive's original Git metadata,
generated static output and obsolete files restored.

- All **14 reviewed obsolete files** were backed up and removed.
- **19 Python cache folders** were removed outside protected directories.
- **731 generated static files** were removed from local Git tracking.
- A clear static rebuild produced **697 files**, comprising the current
  originals, fingerprinted assets, manifest and compressed variants.
- The rebuilt manifest contained **178 asset mappings**. Every one of the
  **340 gzip files** decompressed to its corresponding uncompressed asset.
  No obsolete output outside the current asset set remained.
- Application static source files remained tracked. No commit or push was made.
- Models, migration source files, configuration, the canonical shared shell and
  the teammate's map/logout changes matched the supplied archive byte for byte.

Current `.gz` files are valid generated deployment assets. They are recreated
by `collectstatic`; the cleanup removes stale output and Git tracking instead
of deleting only the compressed copies.

## Browser checks

Chromium checked **320 page layouts**: 20 routes at 1440, 768, 390 and 320 pixels,
in Standard Light, Modern Light, Dark and Cyber themes. A further **12 history
modal layouts** covered 1440, 390 and 320 pixels in all four themes.

Checks covered dotted backgrounds, local image loading, page overflow, sidebar
labels/icons and account controls. The Equipment/Collections export buttons
needed a small wrapping fix at 320 pixels; the final run passed with that fix.

Interactive checks passed for settings return locations and filters, inline
request creation, remarks editing and clearing, retained historical remarks,
unchanged saves, Viber draft preservation during edits, Copy and Complete,
completion notes, standalone history, all five Records CSV exports, print
styles, mobile navigation and the existing logout confirmation. The final
run recorded no browser errors or failed local requests.

## Scope of validation

Tests used isolated SQLite data and a production-mode Django/WhiteNoise browser
preview on Linux. The application's existing PostgreSQL-specific migrations
were not executed; models and migration files are unchanged. Native Windows
service operation was not exercised. Map tiles were substituted during browser
checks, so live tile-provider availability was not tested.

Remarks cleared before their text was recorded cannot be recovered from old
generic history entries. Full remarks are retained for changes made after this
update is installed.
