"""Authentication, system selection, saved themes, and protected uploads."""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.utils._os import safe_join
from django.views.decorators.http import require_POST, require_safe


login_view = auth_views.LoginView.as_view(template_name="core/login.html")
logout_view = auth_views.LogoutView.as_view()


@login_required
def landing_page(request):
    return render(request, "landing.html")


@login_required
@require_POST
def save_theme(request):
    from records.models import UserPreference

    theme = request.POST.get("theme", "")
    valid_themes = {value for value, _label in UserPreference.Theme.choices}
    if theme not in valid_themes:
        return JsonResponse({"ok": False, "error": "Invalid theme."}, status=400)
    preference, _created = UserPreference.objects.get_or_create(user=request.user)
    if preference.theme != theme:
        preference.theme = theme
        preference.save(update_fields=["theme"])
    return JsonResponse({"ok": True, "theme": theme})


@login_required
@require_safe
def protected_media(request, path):
    """Serve uploads through Django in both DEBUG modes and under Waitress."""
    root = Path(settings.MEDIA_ROOT).resolve()
    try:
        target = Path(safe_join(root, path)).resolve()
        target.relative_to(root)  # Resolve symlinks before checking containment.
    except (SuspiciousFileOperation, ValueError, OSError):
        raise Http404("File not found.")
    if not target.is_file() or any(
        p.startswith(".") for p in target.relative_to(root).parts
    ):
        raise Http404("File not found.")
    content_type, _encoding = mimetypes.guess_type(target.name)
    inline_types = {
        "image/png",
        "image/jpeg",
        "image/gif",
        "image/webp",
        "image/avif",
        "image/bmp",
        "application/pdf",
    }
    inline = content_type in inline_types
    try:
        handle = target.open("rb")
    except OSError:
        raise Http404("File not found.")
    response = FileResponse(
        handle,
        as_attachment=not inline,
        filename=target.name,
        content_type=content_type if inline else "application/octet-stream",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox"
    return response
