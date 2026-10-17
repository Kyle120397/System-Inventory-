"""Named helpers for existing access rules; no permission grants are changed."""

from django.contrib.auth.decorators import permission_required
from django.core.exceptions import PermissionDenied


request_view_required = permission_required(
    "records.view_requestrecord", raise_exception=True
)


def require_model_permission(request, action, model):
    permission = f"{model._meta.app_label}.{action}_{model._meta.model_name}"
    if not request.user.has_perm(permission):
        raise PermissionDenied


def can_edit_schedule(user):
    return user.is_superuser or user.has_perm(
        "technical_schedule.change_shiftassignment"
    )
