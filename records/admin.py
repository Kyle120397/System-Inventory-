from django.contrib import admin

from .models import (
    Local,
    Client,
    ActivationRecord,
    RequestRecord,
    UserPreference,
    RequestActivity,
)

admin.site.register(Local)
admin.site.register(Client)
admin.site.register(ActivationRecord)
admin.site.register(RequestRecord)
admin.site.register(UserPreference)
admin.site.register(RequestActivity)
