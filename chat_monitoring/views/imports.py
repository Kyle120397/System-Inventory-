from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from ..forms import ImportForm
from ..queries import can_manage
from ..services.importer import import_workbook


@login_required
@permission_required("chat_monitoring.add_chatreport", raise_exception=True)
@permission_required("chat_monitoring.change_csprofile", raise_exception=True)
@require_http_methods(["GET", "POST"])
def import_workbook_view(request):
    result = None
    if request.method == "POST":
        form = ImportForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                result = import_workbook(form.cleaned_data["workbook"], dry_run="dry_run" in request.POST)
            except Exception:
                messages.error(request, "That file could not be read as a Chat Monitoring workbook.")
            else:
                if result["dry_run"]:
                    messages.info(request, "Preview only: nothing was saved.")
                else:
                    messages.success(request, f"Imported {result['created']} chats.")
    else:
        form = ImportForm()
    return render(request, "chat_monitoring/import.html", {"form": form, "result": result, "can_manage": can_manage(request.user)})
