from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Local, Client, ActivationRecord, RequestRecord

admin.site.register(Local)
admin.site.register(Client)
admin.site.register(ActivationRecord)
admin.site.register(RequestRecord)