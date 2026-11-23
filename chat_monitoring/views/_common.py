from django.http import QueryDict
from django.utils import timezone

from ..models import ChatReport, ConcernType, Local


def agent_label_for(user):
    profile = getattr(user, "cs_profile", None) if user.is_authenticated else None
    if profile is not None:
        return profile.label
    return user.get_full_name() or user.get_username()


FILTER_KEYS = ("date_from", "date_to", "local", "group", "concern", "agent", "search", "name", "hour", "outage")


def remembered_params(request, key):
    """Filters the person last applied on this page, kept in their session until they press Reset.

    Opening the page with no filters in the URL (for example from the sidebar) restores them.
    """
    if "reset" in request.GET:
        request.session.pop(key, None)
        return QueryDict(mutable=True)
    params = request.GET.copy()
    if any(name in params for name in FILTER_KEYS):
        request.session[key] = {name: params[name] for name in FILTER_KEYS if name in params}
    else:
        for name, value in request.session.get(key, {}).items():
            params[name] = value
    return params


def filter_context(filters):
    from ..queries import agent_choices

    return {
        "filters": filters,
        "locals": Local.objects.all(),
        "concern_options": ConcernType.objects.all(),
        "group_choices": ConcernType.Group.choices,
        "agents": agent_choices(),
    }


def concern_groups(active_only=True):
    qs = ConcernType.objects.filter(is_active=True) if active_only else ConcernType.objects.all()
    groups = []
    for value, label in ConcernType.Group.choices:
        items = [c for c in qs if c.group == value]
        if items:
            groups.append({"label": label, "items": items})
    return groups


def row_dict(report):
    at = timezone.localtime(report.reported_at)
    return {
        "id": report.pk, "local_id": report.local_id, "concern_id": report.concern_id,
        "facebook_name": report.facebook_name, "date": at.date().isoformat(),
        "time": at.strftime("%H:%M") if report.time_known else "", "remarks": report.remarks,
    }


def editable_by(user, report):
    from ..queries import can_manage

    return can_manage(user) or (report.agent_id is not None and report.agent_id == user.pk)


__all__ = ["ChatReport"]
