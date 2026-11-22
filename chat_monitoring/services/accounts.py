"""CS agent accounts: a login plus the CS number used on the floor."""

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db import transaction

from ..models import CSProfile

AGENT_GROUP = "Chat Monitoring Agent"
_AGENT_PERMS = (
    "view_chatreport", "add_chatreport", "change_chatreport",
    "view_local", "view_concerntype", "view_csprofile",
)


def agent_group():
    group, _ = Group.objects.get_or_create(name=AGENT_GROUP)
    perms = Permission.objects.filter(content_type__app_label="chat_monitoring", codename__in=_AGENT_PERMS)
    group.permissions.set(perms)
    return group


@transaction.atomic
def create_agent(*, username, password, display_name, cs_number, email=""):
    user = get_user_model().objects.create_user(
        username=username, password=password, email=email, first_name=display_name[:150]
    )
    user.groups.add(agent_group())
    return CSProfile.objects.create(user=user, cs_number=cs_number, display_name=display_name)


@transaction.atomic
def update_agent(profile, *, display_name, cs_number, email="", password=""):
    old_label = profile.label
    profile.display_name, profile.cs_number = display_name, cs_number
    profile.save()
    user = profile.user
    user.first_name, user.email = display_name[:150], email
    if password:
        user.set_password(password)
    user.save()
    user.groups.add(agent_group())
    if profile.label != old_label:
        profile.user.chat_reports.update(agent_label=profile.label)
    return profile
