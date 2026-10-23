"""Remove the reviewed legacy files and rebuild generated assets.

Run with --apply after stopping Waitress. Without --apply, print a preview.
This script uses the Python environment already used by the Django application.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True

ALLOWED_FILES = (
    "static/core/css/layout.css", "static/core/css/workspace.css",
    "records/templates/records/activation_form.html",
    "records/templates/records/activation_list.html",
    "records/templates/records/reactivation_list.html",
    "records/templates/records/reconnection_list.html",
    "records/templates/records/change_plan_list.html",
    "records/templates/records/disconnection_list.html",
    "records/templates/records/settings.html",
    "inventory/templates/inventory/landing.html",
    "inventory/templates/inventory/css/landing.css",
    "office_templates/templates/static/landing.css",
    "cookies.txt", "templates/core/base_app.html",
)
PROTECTED_DIRS = {".git", "venv", ".venv", "node_modules", "media", "staticfiles", "cleanup_backups", "backups"}
IGNORE_RULES = ("/staticfiles/", "/cleanup_backups/", "/cookies.txt")
EMPTY_DIRS = ("System-Inventory-", "static/core/css", "static/core", "static",
              "inventory/templates/inventory/css", "office_templates/templates/static", "templates/core")


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def safe_path(root, path):
    """Reject linked files and directories before reading or removing anything."""
    try:
        path.resolve().relative_to(root)
        relative = path.relative_to(root)
    except ValueError:
        return False
    current = root
    for part in relative.parts:
        current = current / part
        if linked(current):
            return False
    return True


def cache_directories(root):
    result = []
    for directory, dirs, _files in os.walk(root, followlinks=False):
        base = Path(directory)
        dirs[:] = [name for name in dirs if name not in PROTECTED_DIRS and not linked(base / name)]
        if "__pycache__" in dirs:
            target = base / "__pycache__"
            # rmtree must not encounter a link hidden inside a cache tree.
            if safe_path(root, target) and not any(linked(p) for p in target.rglob("*")):
                result.append(target)
            dirs.remove("__pycache__")
    return result


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True)


def git_available(root):
    if not shutil.which("git"):
        return False
    try:
        return git(root, "rev-parse", "--is-inside-work-tree").stdout.strip() == "true"
    except subprocess.CalledProcessError:
        return False


def prepare_static_rebuild(root):
    sys.path.insert(0, str(root))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django
    from django.conf import settings
    from django.core.management import call_command

    django.setup()
    if Path(settings.BASE_DIR).resolve() != root:
        raise RuntimeError("Django loaded a different project. Use this project's virtual environment.")
    target = Path(settings.STATIC_ROOT).resolve()
    media = Path(settings.MEDIA_ROOT).resolve()
    # Clearing is bounded to this project's dedicated generated output folder.
    if target != root / "staticfiles" or not safe_path(root, root / "staticfiles"):
        raise RuntimeError("Automatic rebuilding requires STATIC_ROOT to be this project's staticfiles folder. Rebuild a custom STATIC_ROOT separately and use --skip-static.")
    if target == media or target in media.parents or media in target.parents:
        raise RuntimeError("STATIC_ROOT overlaps uploaded media; refusing to clear it.")
    from django.contrib.staticfiles import finders
    source_directories = list(getattr(settings, "STATICFILES_DIRS", []))
    for finder in finders.get_finders():
        source_directories.extend(getattr(finder, "locations", []))
        source_directories.extend(storage.location for storage in getattr(finder, "storages", {}).values())
    for item in source_directories:
        value = item[1] if isinstance(item, (list, tuple)) else item
        source = Path(value).resolve()
        if source == target or source in target.parents or target in source.parents:
            raise RuntimeError("STATIC_ROOT overlaps a static source directory; refusing to clear it.")
    call_command("check", verbosity=0)
    return lambda: call_command("collectstatic", clear=True, interactive=False, verbosity=0)


def cleanup(root, *, apply=False, skip_static=False):
    root = Path(root).resolve()
    for required in ("manage.py", "config/settings.py", "core/templates/core/base_app.html", "records/views/requests.py"):
        if not (root / required).is_file() or not safe_path(root, root / required):
            raise RuntimeError(f"Missing or linked project file: {required}")
    manifest_path = root / "scripts/windows/cleanup_manifest.json"
    if not safe_path(root, manifest_path):
        raise RuntimeError("The cleanup manifest is linked outside the project.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    hashes = manifest.get("files", {})
    if manifest.get("version") != 1 or set(hashes) != set(ALLOWED_FILES):
        raise RuntimeError("The cleanup manifest does not match the reviewed file list.")

    remove, modified, unsafe = [], [], []
    for relative in ALLOWED_FILES:
        path = root / relative
        if not safe_path(root, path):
            unsafe.append(relative)
        elif not path.exists():
            continue
        elif not path.is_file():
            unsafe.append(relative)
        elif digest(path) != hashes[relative]:
            modified.append(relative)
        else:
            remove.append(relative)
    caches = cache_directories(root)
    result = {"removed": [], "would_remove": remove, "modified": modified, "unsafe": unsafe,
              "cache_directories": len(caches), "backup": None, "untracked_static": 0,
              "static_rebuilt": False, "git_available": git_available(root)}
    if not apply:
        return result

    # Complete all path/environment checks before changing the checkout.
    ignore_path = root / ".gitignore"
    backup_parent = root / "cleanup_backups"
    if not safe_path(root, ignore_path) or not safe_path(root, backup_parent):
        raise RuntimeError("The ignore file or backup folder is linked; refusing cleanup.")
    rebuild = None if skip_static else prepare_static_rebuild(root)
    backup = backup_parent / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True, exist_ok=False)
    result["backup"] = str(backup)
    existing = ignore_path.read_text(encoding="utf-8") if ignore_path.exists() else ""
    missing_rules = [rule for rule in IGNORE_RULES if rule not in existing.splitlines()]
    if missing_rules:
        if ignore_path.exists():
            shutil.copy2(ignore_path, backup / ".gitignore")
        ignore_path.write_text(existing.rstrip() + "\n\n# Generated output and local cleanup backups\n" + "\n".join(missing_rules) + "\n", encoding="utf-8")
    for relative in remove:
        source, destination = root / relative, backup / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        source.unlink()
        result["removed"].append(relative)
    for directory in caches:
        shutil.rmtree(directory)
    for relative in EMPTY_DIRS:
        directory = root / relative
        if safe_path(root, directory) and directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()

    if result["git_available"]:
        generated = git(root, "ls-files", "-z", "--", "staticfiles/").stdout
        result["untracked_static"] = len([name for name in generated.split("\0") if name])
        if result["untracked_static"]:
            # --cached affects the index only. Generated output stays on disk.
            git(root, "rm", "-r", "-f", "-q", "--cached", "--ignore-unmatch", "--", "staticfiles/")
        deleted = [relative for relative in ALLOWED_FILES if relative not in unsafe and not (root / relative).exists()]
        tracked = git(root, "ls-files", "-z", "--", *deleted).stdout if deleted else ""
        tracked_deleted = [name for name in tracked.split("\0") if name]
        if tracked_deleted:
            git(root, "add", "-u", "--", *tracked_deleted)
    if rebuild:
        rebuild()
        result["static_rebuilt"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Back up and remove reviewed files, fix Git tracking and rebuild static output.")
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--skip-static", action="store_true", help="Perform source/Git cleanup only; rebuild static assets separately.")
    args = parser.parse_args()
    try:
        result = cleanup(args.project_root, apply=args.apply, skip_static=args.skip_static)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Cleanup stopped: {error}", file=sys.stderr)
        return 1
    print("Cleanup applied." if args.apply else "Preview only. Add --apply after stopping Waitress.")
    key = "removed" if args.apply else "would_remove"
    print(f"Obsolete source files: {len(result[key])}")
    for path in result[key]:
        print(f"  {path}")
    print(f"Regenerable cache folders: {result['cache_directories']}")
    if args.apply:
        print(f"Backup: {result['backup']}")
        print(f"Generated files removed from Git tracking: {result['untracked_static']}")
        print("Static assets rebuilt." if result["static_rebuilt"] else "Static rebuild skipped; run collectstatic before restarting.")
        print("No Git commit was created. Review the intended changes and commit them using your normal workflow.")
    for kind in ("modified", "unsafe"):
        for path in result[kind]:
            print(f"Skipped {kind} path: {path}")
    if args.apply and not result["git_available"]:
        print("No Git checkout/tool detected here. Apply the same cleanup in the source checkout to stop old files returning.")
    return 2 if result["modified"] or result["unsafe"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
