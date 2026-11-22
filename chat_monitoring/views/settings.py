from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from ..forms import ConcernTypeForm, CSAccountForm, LocalForm
from ..models import ConcernType, CSProfile, Local
from ..services import accounts


def _lookup_page(request, *, model, form_class, template, url_name):
    """List plus an add/edit form on one page. Rows are deactivated, never deleted."""
    instance = None
    edit = request.GET.get("edit", "")
    if request.method == "POST":
        pk = request.POST.get("id", "")
        instance = get_object_or_404(model, pk=pk) if pk.isdigit() else None
        form = form_class(request.POST, instance=instance)
        if form.is_valid():
            form.save()
            messages.success(request, "Saved.")
            return redirect(url_name)
    else:
        instance = get_object_or_404(model, pk=edit) if edit.isdigit() else None
        form = form_class(instance=instance)
    return render(request, template, {"items": model.objects.all(), "form": form, "editing": instance})


@login_required
@permission_required("chat_monitoring.change_local", raise_exception=True)
@require_http_methods(["GET", "POST"])
def settings_locals(request):
    return _lookup_page(
        request, model=Local, form_class=LocalForm,
        template="chat_monitoring/settings_locals.html", url_name="chat_monitoring:settings_locals",
    )


@login_required
@permission_required("chat_monitoring.change_concerntype", raise_exception=True)
@require_http_methods(["GET", "POST"])
def settings_concerns(request):
    return _lookup_page(
        request, model=ConcernType, form_class=ConcernTypeForm,
        template="chat_monitoring/settings_concerns.html", url_name="chat_monitoring:settings_concerns",
    )


@login_required
@permission_required("chat_monitoring.change_csprofile", raise_exception=True)
@require_http_methods(["GET", "POST"])
def settings_agents(request):
    profile = None
    edit = request.GET.get("edit", "")
    if request.method == "POST":
        pk = request.POST.get("id", "")
        profile = get_object_or_404(CSProfile, pk=pk) if pk.isdigit() else None
        form = CSAccountForm(request.POST, profile=profile)
        if profile is None:
            if not request.user.has_perm("auth.add_user"):
                form.add_error(None, "You need permission to create user accounts.")
            elif not form.data.get("password"):
                form.add_error("password", "A password is required for a new account.")
        if form.is_valid():
            data = form.cleaned_data
            if profile is None:
                accounts.create_agent(
                    username=data["username"], password=data["password"], display_name=data["display_name"],
                    cs_number=data["cs_number"], email=data["email"],
                )
            else:
                accounts.update_agent(
                    profile, display_name=data["display_name"], cs_number=data["cs_number"],
                    email=data["email"], password=data["password"],
                )
            messages.success(request, "CS account saved.")
            return redirect("chat_monitoring:settings_agents")
    else:
        profile = get_object_or_404(CSProfile, pk=edit) if edit.isdigit() else None
        initial = None
        if profile:
            initial = {
                "display_name": profile.display_name, "cs_number": profile.cs_number,
                "username": profile.user.username, "email": profile.user.email,
            }
        form = CSAccountForm(profile=profile, initial=initial)
    return render(request, "chat_monitoring/settings_agents.html", {
        "profiles": CSProfile.objects.select_related("user"), "form": form, "editing": profile,
    })
