import os
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.http import FileResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods, require_safe
from django.db.models import Q

from core.permissions import require_model_permission
from .forms import OfficeTemplateForm
from .models import OfficeTemplate


@login_required
def landing(request):
    return render(request, 'office_templates/landing.html')


@login_required
def template_list(request):
    query = request.GET.get('q')
    if query:
        templates = OfficeTemplate.objects.filter(
            Q(title__icontains=query) | 
            Q(file__icontains=query)
        )
    else:
        templates = OfficeTemplate.objects.all()

    context = {
        'templates': templates,
        'query': query 
    }
    return render(request, 'office_templates/template_list.html', context)


@login_required
@require_http_methods(["GET", "POST"])
def template_create(request):
    require_model_permission(request, "add", OfficeTemplate)
    if request.method == 'POST':
        form = OfficeTemplateForm(request.POST, request.FILES)
        if form.is_valid():
            instance = form.save()
            messages.success(request, f"File '{instance.title or instance.file.name}' uploaded successfully!")
            return redirect('office_templates:template_list')
    else:
        form = OfficeTemplateForm()

    return render(request, 'office_templates/template_form.html', {'form': form})


# --- NEW VIEW FUNCTION ADDED HERE ---
@login_required
@require_safe
def view_template(request, pk):
    obj = get_object_or_404(OfficeTemplate, pk=pk)
    
    # as_attachment=False tells the browser to try and open it in a new tab 
    # instead of forcing a download.
    return FileResponse(
        obj.file.open('rb'), 
        as_attachment=False, 
        filename=os.path.basename(obj.file.name)
    )


@login_required
@require_safe
def download_template(request, pk):
    obj = get_object_or_404(OfficeTemplate, pk=pk)
    
    # as_attachment=True forces the file to download
    return FileResponse(
        obj.file.open('rb'), 
        as_attachment=True, 
        filename=os.path.basename(obj.file.name)
    )


@login_required
@require_http_methods(["GET", "POST"])
def delete_template(request, pk):
    require_model_permission(request, "delete", OfficeTemplate)
    obj = get_object_or_404(OfficeTemplate, pk=pk)
    if request.method == 'POST':
        obj.file.delete(save=False)
        obj.delete()
        messages.success(request, "Template deleted successfully.")
        return redirect('office_templates:template_list')
    
    return render(request, 'office_templates/template_confirm_delete.html', {'object': obj})