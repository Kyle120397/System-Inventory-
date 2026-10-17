from django.conf import settings


def platform(request):
    """Read the existing preference table without moving models or user data."""
    # Model ownership deliberately remains in records until a separately tested
    # state-only migration is needed. Keep that dependency in this one adapter.
    from records.models import UserPreference

    theme = UserPreference.Theme.STANDARD_LIGHT
    if request.user.is_authenticated:
        theme = (
            UserPreference.objects.filter(user=request.user)
            .values_list("theme", flat=True)
            .first()
        ) or theme
    return {"user_theme": theme, "portal_name": settings.PORTAL_NAME}
