from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from ..forms import ImportForm
from ..queries import can_manage
from ..services.importer import import_workbook
from ..services.paste import paste_reports
from ._common import agent_label_for


@login_required
@permission_required("chat_monitoring.add_chatreport", raise_exception=True)
@permission_required("chat_monitoring.change_csprofile", raise_exception=True)
@require_http_methods(["GET", "POST"])
def import_workbook_view(request):
    result = paste_result = None
    paste_text = ""
    if request.method == "POST" and "paste_text" in request.POST:
        form = ImportForm()
        paste_text = request.POST.get("paste_text", "")
        paste_result = paste_reports(
            paste_text, request.user, agent_label_for(request.user), dry_run="dry_run" in request.POST
        )
        if paste_result["dry_run"]:
            messages.info(request, "Preview only: nothing was saved.")
        elif paste_result["created"]:
            messages.success(request, f"Added {paste_result['created']} new chats.")
            paste_text = ""
        else:
            messages.info(request, "No new chats were added.")
    elif request.method == "POST":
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
    return render(request, "chat_monitoring/import.html", {"form": form, "result": result, "paste_result": paste_result, "paste_text": paste_text, "can_manage": can_manage(request.user)})
