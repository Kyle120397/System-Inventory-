from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import get_object_or_404, redirect, render

from ..forms import CategoryForm, DepartmentForm
from ..models import Category, Department

settings_required = permission_required("it_ticketing.change_department", raise_exception=True)


@login_required
@settings_required
def settings_departments(request):
    return render(
        request,
        "it_ticketing/settings_departments.html",
        {"departments": Department.objects.prefetch_related("members"), "form": DepartmentForm()},
    )


@login_required
@settings_required
def department_create(request):
    form = DepartmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Department saved.")
        return redirect("it_ticketing:settings_departments")
    return render(
        request,
        "it_ticketing/settings_form.html",
        {"form": form, "title": "Add department", "cancel_url": "it_ticketing:settings_departments"},
    )


@login_required
@settings_required
def department_update(request, pk):
    department = get_object_or_404(Department, pk=pk)
    form = DepartmentForm(request.POST or None, instance=department)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Department updated.")
        return redirect("it_ticketing:settings_departments")
    return render(
        request,
        "it_ticketing/settings_form.html",
        {"form": form, "title": f"Edit {department.name}", "cancel_url": "it_ticketing:settings_departments"},
    )


@login_required
@permission_required("it_ticketing.delete_department", raise_exception=True)
def department_delete(request, pk):
    department = get_object_or_404(Department, pk=pk)
    if request.method == "POST":
        department.delete()
        messages.success(request, "Department removed.")
        return redirect("it_ticketing:settings_departments")
    return render(
        request,
        "it_ticketing/settings_confirm_delete.html",
        {"object": department, "kind": "department", "cancel_url": "it_ticketing:settings_departments"},
    )


@login_required
@settings_required
def settings_categories(request):
    return render(
        request,
        "it_ticketing/settings_categories.html",
        {"categories": Category.objects.select_related("department"), "form": CategoryForm()},
    )


@login_required
@settings_required
def category_create(request):
    form = CategoryForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category saved.")
        return redirect("it_ticketing:settings_categories")
    return render(
        request,
        "it_ticketing/settings_form.html",
        {"form": form, "title": "Add category", "cancel_url": "it_ticketing:settings_categories"},
    )


@login_required
@settings_required
def category_update(request, pk):
    category = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category updated.")
        return redirect("it_ticketing:settings_categories")
    return render(
        request,
        "it_ticketing/settings_form.html",
        {"form": form, "title": f"Edit {category.name}", "cancel_url": "it_ticketing:settings_categories"},
    )


@login_required
@permission_required("it_ticketing.delete_category", raise_exception=True)
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    if request.method == "POST":
        category.delete()
        messages.success(request, "Category removed.")
        return redirect("it_ticketing:settings_categories")
    return render(
        request,
        "it_ticketing/settings_confirm_delete.html",
        {"object": category, "kind": "category", "cancel_url": "it_ticketing:settings_categories"},
    )
