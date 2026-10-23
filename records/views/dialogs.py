"""Shared dialog responses and validated return locations for Records."""

from urllib.parse import urlsplit

from django.http import JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.cache import patch_cache_control, patch_vary_headers


def is_dialog_request(request):
    return request.headers.get("X-Records-Dialog") == "1"


def return_location(request):
    """Return only to a Records list; preserve its query string exactly."""
    candidate = request.POST.get("return_to") or request.GET.get("return_to", "")
    allowed_paths = {
        reverse(name)
        for name in (
            "dashboard",
            "request_list",
            "activation_list",
            "reactivation_list",
            "reconnection_list",
            "change_plan_list",
            "disconnection_list",
        )
    }
    try:
        parts = urlsplit(candidate)
    except ValueError:
        return reverse("request_list")
    if (
        candidate.startswith("/")
        and not candidate.startswith("//")
        and "\\" not in candidate
        and not any(ord(char) < 32 for char in candidate)
        and not parts.scheme
        and not parts.netloc
        and parts.path in allowed_paths
    ):
        return candidate
    return reverse("request_list")


def _present_activity(activity):
    """Render remarks as comments without changing the stored audit entry."""
    details = (activity.details or "").replace("\r\n", "\n")
    if activity.action == "updated" and details.startswith("Request updated."):
        details = details.removeprefix("Request updated.").strip()
        if details.startswith("Changed: "):
            details = details.rstrip(".")

    heading, separator, body = details.partition("\n")
    activity.history_heading = activity.get_action_display()
    activity.history_is_comment = activity.action == "updated"
    activity.history_change = ""
    activity.history_cleared = False
    activity.history_details = details
    if heading.startswith("Changed: "):
        activity.history_change = heading
        activity.history_details = body if separator else ""
        if body.startswith("Before: "):
            previous, marker, current = body.removeprefix("Before: ").partition("\nAfter: ")
            if marker:
                activity.history_cleared = current == "(cleared)"
                # Keep the deleted comment readable when remarks are cleared.
                activity.history_details = (
                    previous if activity.history_cleared else current
                )
                if activity.history_cleared and previous == "(none)":
                    activity.history_details = ""


def dialog_context(request, kind, record=None, form=None, **extra):
    context = {
        "dialog_kind": kind,
        "request_record": record,
        "form": form,
        "return_to": return_location(request),
        "is_dialog": is_dialog_request(request),
    }
    if record is not None:
        activities = list(record.activities.select_related("user").order_by(
            "-created_at", "-id"
        )[:50])
        for activity in activities:
            _present_activity(activity)
        context["activities"] = activities
    context.update(extra)
    return context


def render_dialog(request, kind, record=None, form=None, status=200, **extra):
    context = dialog_context(request, kind, record, form, **extra)
    context["dialog_template"] = f"records/dialogs/_{kind}.html"
    template = (
        context["dialog_template"]
        if context["is_dialog"]
        else "records/request_form.html"
    )
    response = render(request, template, context, status=status)
    response["X-Records-Dialog"] = "1" if context["is_dialog"] else "0"
    patch_vary_headers(response, ["X-Records-Dialog"])
    patch_cache_control(response, no_store=True, private=True)
    return response


def saved_dialog_response(request, message, repeat_form=None):
    payload = {"saved": True, "message": message, "return_to": return_location(request)}
    if repeat_form is not None:
        payload["dialog_html"] = render_to_string(
            "records/dialogs/_form.html",
            dialog_context(
                request, "form", form=repeat_form, creating=True, saved_notice=message
            ),
            request=request,
        )
    response = JsonResponse(payload)
    response["X-Records-Dialog"] = "1"
    patch_cache_control(response, no_store=True, private=True)
    return response
