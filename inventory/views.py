from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ProductForm
from .models import LOCAL_CHOICES, Product

ITEMS_PER_PAGE = 10


# ---------------------------------------------------------------------------
# Landing / module selector (dark dashboard)
# ---------------------------------------------------------------------------
@login_required
def landing(request):
    return render(request, "inventory/landing.html")


# ---------------------------------------------------------------------------
# Product list (with search, filter, stats, pagination)
# ---------------------------------------------------------------------------
@login_required
def product_list(request):
    query = request.GET.get("search", "").strip()
    selected_category = request.GET.get("category", "").strip()
    selected_local = request.GET.get("local", "").strip()

    products = Product.objects.all()

    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(sku__icontains=query)
        )
    if selected_category:
        products = products.filter(category=selected_category)
    if selected_local:
        products = products.filter(local=selected_local)

    products = products.order_by("-created_at", "-pk")

    # Stats (computed on the unfiltered set)
    total_products = Product.objects.count()
    total_quantity = (
        Product.objects.aggregate(total=Sum("quantity"))["total"] or 0
    )
    total_value = sum(p.total_value for p in Product.objects.all())
    low_stock = Product.objects.filter(quantity__lt=10, quantity__gt=0).count()
    out_of_stock = Product.objects.filter(quantity=0).count()

    paginator = Paginator(products, ITEMS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )

    context = {
        "page_obj": page_obj,
        "page_range": page_range,
        "search_query": query,
        "selected_category": selected_category,
        "selected_local": selected_local,
        "categories": Product.CATEGORY_CHOICES,
        "locals": LOCAL_CHOICES,
        "total_products": total_products,
        "total_quantity": total_quantity,
        "total_value": total_value,
        "low_stock": low_stock,
        "out_of_stock": out_of_stock,
    }
    return render(request, "inventory/product_list.html", context)


# ---------------------------------------------------------------------------
# Create / Update (shared implementation)
# ---------------------------------------------------------------------------
def _product_form_view(request, instance=None):
    is_edit = instance is not None

    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            form.save()
            if is_edit:
                messages.success(request, "Product updated successfully.")
            else:
                messages.success(request, "Product added successfully.")
            return redirect("inventory:product_list")
    else:
        form = ProductForm(instance=instance)

    title = "Edit Product" if is_edit else "Add Product"
    return render(
        request,
        "inventory/product_form.html",
        {"form": form, "title": title},
    )


@login_required
def product_create(request):
    return _product_form_view(request)


@login_required
def product_update(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return _product_form_view(request, instance=product)


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------
@login_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)

    if request.method == "POST":
        product.delete()
        messages.success(request, "Product deleted successfully.")
        return redirect("inventory:product_list")

    return render(
        request,
        "inventory/product_confirm_delete.html",
        {"product": product},
    )