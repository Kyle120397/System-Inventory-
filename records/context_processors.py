from .models import UserPreference


def user_theme(request):
    if not request.user.is_authenticated:
        return {"user_theme": UserPreference.Theme.STANDARD_LIGHT}

    theme = (
        UserPreference.objects
        .filter(user=request.user)
        .values_list("theme", flat=True)
        .first()
    )

    return {
        "user_theme": theme or UserPreference.Theme.STANDARD_LIGHT
    }
