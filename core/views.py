"""Authentication, system selection, saved themes, and protected uploads."""

import mimetypes
from pathlib import Path
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, SuspiciousFileOperation
from django.core.files.storage import default_storage  # <-- Import this
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils._os import safe_join
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .forms import AccountPasswordChangeForm
from .navigation import settings_return


login_view = auth_views.LoginView.as_view(template_name="core/login.html")
logout_view = auth_views.LogoutView.as_view()


@login_required
def landing_page(request):
    return render(request, "landing.html")


@login_required
@sensitive_post_parameters("old_password", "new_password1", "new_password2")
@never_cache
@require_http_methods(["GET", "POST"])
def account_settings(request):
    """Personal settings belong to the signed-in user, independent of module access."""
    can_view_users = request.user.has_perm("auth.view_user")
    return_target = settings_return(
        request, request.POST.get("return_to") or request.GET.get("return_to", "")
    )
    can_view_groups = request.user.has_perm("auth.view_group")
    section = request.GET.get("section", "appearance")
    if section not in {"appearance", "password", "access"}:
        section = "appearance"
    if section == "access" and not (can_view_users or can_view_groups):
        raise PermissionDenied

    # Django checks the current password and configured password validators.
    # The form always edits request.user, never a user ID from the browser.
    password_form = AccountPasswordChangeForm(
        request.user, request.POST if request.method == "POST" else None
    )
    if request.method == "POST":
        section = "password"
        if password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been updated.")
            return redirect(reverse("settings") + "?" + urlencode({
                "section": "password", "return_to": return_target["url"],
            }))

    users = groups = None
    if section == "access":
        if can_view_users:
            users = get_user_model().objects.prefetch_related("groups").order_by("username")
        if can_view_groups:
            from .modules import BUSINESS_ROLE_NAMES
            groups = Group.objects.filter(name__in=BUSINESS_ROLE_NAMES).prefetch_related("user_set").order_by("name")

    # Keep the user inside their current module's sidebar while they visit settings.
    origin_app = None
    origin_label = None
    resolver = getattr(request, "resolver_match", None)
    if resolver:
        # Use attributes available on ResolverMatch object
        origin_app = getattr(resolver, "app_namespace", None) or getattr(resolver, "app_name", None)
        if not origin_app:
            path = request.path.lstrip("/").split("/")[0]
            origin_app = path or None
    if origin_app:
        origin_label = origin_app.replace("_", " ").title()
    return render(request, "core/settings.html", {
        "section": section,
        "password_form": password_form,
        "users": users,
        "groups": groups,
        "can_view_access": can_view_users or can_view_groups,
        "settings_return": return_target,
        "origin_app": origin_app,
        "origin_label": origin_label,
    })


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
    """Serve uploads from the database first, then fallback to the filesystem."""
    from .media import require_media_access

    # Validate paths before either the database storage or filesystem is touched.
    root = Path(settings.MEDIA_ROOT).resolve()
    try:
        target = Path(safe_join(root, path)).resolve()
        relative = target.relative_to(root)
    except (SuspiciousFileOperation, ValueError, OSError):
        raise Http404("File not found.")
    if any(part.startswith(".") for part in relative.parts):
        raise Http404("File not found.")
    require_media_access(request.user, path)

    # 1. Try to serve the file from the default storage (Database)
    try:
        if default_storage.exists(path):
            file = default_storage.open(path)
            content_type, _encoding = mimetypes.guess_type(path)
            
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
            
            response = FileResponse(
                file,
                as_attachment=not inline,
                filename=Path(path).name,
                content_type=content_type if inline else "application/octet-stream",
            )
            response["Cache-Control"] = "private, no-store"
            response["X-Content-Type-Options"] = "nosniff"
            response["Content-Security-Policy"] = "sandbox"
            return response
    except Exception:
        # If the database check fails for any reason, move to filesystem fallback
        pass

    # 2. Fallback to the local filesystem (for old files or other apps)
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
