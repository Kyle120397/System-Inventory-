"""Authentication, system selection, saved themes, and protected uploads."""

import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, SuspiciousFileOperation
from django.core.files.storage import default_storage 
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import resolve, reverse
from django.utils._os import safe_join
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from .forms import AccountPasswordChangeForm, ProfileForm, StaffUserForm
from .navigation import settings_return
from .modules import MODULES, module_for_view
from .permissions import can_edit_schedule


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
    if section not in {"appearance", "profile", "password", "access"}:
        section = "appearance"
    if section == "access" and not (can_view_users or can_view_groups):
        raise PermissionDenied

    posted_form = request.POST.get("form_name") if request.method == "POST" else ""
    if request.method == "POST" and not posted_form:
        posted_form = "password"
    password_form = AccountPasswordChangeForm(
        request.user, request.POST if posted_form == "password" else None
    )
    profile_form = ProfileForm(
        request.POST if posted_form == "profile" else None,
        instance=request.user,
    )
    if posted_form == "password":
        section = "password"
        if password_form.is_valid():
            user = password_form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Your password has been updated.")
            return redirect(reverse("settings") + "?" + urlencode({
                "section": "password", "return_to": return_target["url"],
            }))
    elif posted_form == "profile":
        section = "profile"
        if profile_form.is_valid():
            profile_form.save()
            messages.success(request, "Your personal information has been updated.")
            return redirect(reverse("settings") + "?" + urlencode({
                "section": "profile", "return_to": return_target["url"],
            }))

    users = groups = None
    if section == "access":
        if can_view_users:
            users = get_user_model().objects.prefetch_related("groups").order_by("username")
        if can_view_groups:
            from .modules import BUSINESS_ROLE_NAMES
            groups = Group.objects.filter(name__in=BUSINESS_ROLE_NAMES).prefetch_related("user_set").order_by("name")

    # The settings URL resolves to core; derive origin only from the validated return URL.
    origin_key = module_for_view(resolve(urlsplit(return_target["url"]).path).func)
    origin_app = MODULES[origin_key]["app"] if origin_key else None
    month_value = parse_qs(urlsplit(return_target["url"]).query).get("month", [""])[0]
    return render(request, "core/settings.html", {
        "section": section,
        "password_form": password_form,
        "profile_form": profile_form,
        "can_add_user": request.user.has_perm("auth.add_user"),
        "can_change_user": request.user.has_perm("auth.change_user"),
        "users": users,
        "groups": groups,
        "can_view_access": can_view_users or can_view_groups,
        "settings_return": return_target,
        "origin_app": origin_app,
        "origin_label": return_target["label"],
        "can_edit": can_edit_schedule(request.user),
        "month_value": month_value,
    })


def _access_return(request):
    return settings_return(
        request, request.POST.get("return_to") or request.GET.get("return_to", "")
    )


@login_required
@require_http_methods(["GET", "POST"])
def user_create(request):
    if not request.user.has_perm("auth.add_user"):
        raise PermissionDenied
    return_target = _access_return(request)
    form = StaffUserForm(request.POST or None, creating=True)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"Account {user.username} was created.")
        return redirect(reverse("settings") + "?" + urlencode({
            "section": "access", "return_to": return_target["url"],
        }))
    return render(request, "core/user_form.html", {
        "form": form,
        "creating": True,
        "settings_return": return_target,
        "title": "Add user",
    })


@login_required
@require_http_methods(["GET", "POST"])
def user_update(request, pk):
    if not request.user.has_perm("auth.change_user"):
        raise PermissionDenied
    user = get_object_or_404(get_user_model(), pk=pk)
    return_target = _access_return(request)
    form = StaffUserForm(request.POST or None, instance=user, creating=False)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Account {user.username} was updated.")
        return redirect(reverse("settings") + "?" + urlencode({
            "section": "access", "return_to": return_target["url"],
        }))
    return render(request, "core/user_form.html", {
        "form": form,
        "creating": False,
        "settings_return": return_target,
        "title": f"Edit {user.username}",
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


INLINE_MEDIA_TYPES = {
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "image/avif",
    "image/bmp",
    "application/pdf",
}


def _protected_file_response(handle, filename, content_type):
    inline = content_type in INLINE_MEDIA_TYPES
    response = FileResponse(
        handle,
        as_attachment=not inline,
        filename=filename,
        content_type=content_type if inline else "application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    if content_type == "application/pdf":
        # Chrome's PDF viewer cannot load a sandboxed response and often fails
        # with "refused to connect" when the file is also marked no-store.
        response["Cache-Control"] = "private, max-age=0, must-revalidate"
        response["X-Frame-Options"] = "SAMEORIGIN"
    else:
        response["Cache-Control"] = "private, no-store"
        response["Content-Security-Policy"] = "sandbox"
    return response


@login_required
@require_safe
def protected_media(request, path):
    """Serve uploads from the database first, then fallback to the filesystem."""
    from .media import require_media_access

    root = Path(settings.MEDIA_ROOT).resolve()
    try:
        target = Path(safe_join(root, path)).resolve()
        relative = target.relative_to(root)
    except (SuspiciousFileOperation, ValueError, OSError):
        raise Http404("File not found.")
    if any(part.startswith(".") for part in relative.parts):
        raise Http404("File not found.")
    require_media_access(request.user, path)

    try:
        if default_storage.exists(path):
            file = default_storage.open(path)
            content_type, _encoding = mimetypes.guess_type(path)
            return _protected_file_response(file, Path(path).name, content_type)
    except Exception:
        pass

    root = Path(settings.MEDIA_ROOT).resolve()
    try:
        target = Path(safe_join(root, path)).resolve()
        target.relative_to(root)
    except (SuspiciousFileOperation, ValueError, OSError):
        raise Http404("File not found.")

    if not target.is_file() or any(
        p.startswith(".") for p in target.relative_to(root).parts
    ):
        raise Http404("File not found.")

    content_type, _encoding = mimetypes.guess_type(target.name)
    try:
        handle = target.open("rb")
    except OSError:
        raise Http404("File not found.")
    return _protected_file_response(handle, target.name, content_type)
