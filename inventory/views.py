from core.utils import csv_safe
import calendar
import csv
from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Case, Count, DecimalField, ExpressionWrapper, F, IntegerField, Max, Min, Q, Sum, Value, When
from django.db.models.functions import Coalesce, TruncMonth
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.urls import reverse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .forms import (
    CollectionRecordForm, EquipmentReleaseForm, ProductForm, ReleaseReturnForm, StockAddForm,
    StockUnitBulkForm, StockUnitForm,
)
from .models import LOCAL_CHOICES, LOW_STOCK_AT, CollectionRecord, EquipmentRelease, Product, StockDelivery, StockUnit
from .releases import UnitUnavailable, record_return, save_release, unit_label
from .units import create_units, normalize_mac

PRODUCTS_PER_PAGE = 10
UNITS_PER_PAGE = 25

# Stockroom list: "stock" filter values and sort orders.
STOCK_FILTERS = {"ok": "OK", "low": "Low", "out": "Out of stock", "count": "Count pending"}
PRODUCT_SORTS = {
    "name": ("Name (A–Z)", ("name", "serial")),
    "low": ("On hand (lowest first)", ("quantity", "name")),
    "high": ("On hand (highest first)", ("-quantity", "name")),
    "recent": ("Recently received", ("-date", "name")),
}
CHECK_UNIT_STATUSES = ("for_checking", "defective")
# Units table on a product page: what is on the shelf first, disposed last.
UNIT_STATUS_ORDER = ["in_stock", "released", "pulled_out", "for_checking", "defective", "disposed"]
# Equipment still out with the team: confirmed neither installed nor returned.
OPEN_RELEASE_STATUSES = (EquipmentRelease.Status.PENDING, EquipmentRelease.Status.RESCHEDULE)
# Money the team holds that has not been remitted yet.
UNREMITTED_COLLECTION_STATUSES = (CollectionRecord.Status.RECEIVED, CollectionRecord.Status.NOT_YET_REMITTED)
DUPLICATE_RACE_MESSAGE = (
    "Another user saved one of these serial numbers or MAC addresses just now. "
    "Nothing was added; check the list and try again."
)
RELEASES_PER_PAGE = 25
COLLECTIONS_PER_PAGE = 31  # a whole month on one page

# ?sort= keys for the collection table: label, order field, numeric column, first-click direction.
COLLECTION_COLUMNS = (
    ("date", "Date", "collection_date", False),
    ("cash", "Cash", "cash_amount", True),
    ("online", "Online", "online_payment", True),
    ("total", "Total", "total", True),
    ("prepared", "Prep by F.E.", "prepared_by", False),
    ("approver", "Approver", "approved_by", False),
    ("received", "Received", "date_received", False),
    ("remitted", "Remitted", "date_remitted", False),
    ("status", "Status", "status", False),
)


def _month_bounds(raw_month):
    today = timezone.localdate()
    try:
        year, month = [int(part) for part in (raw_month or "").split("-")]
        start = date(year, month, 1)
    except (TypeError, ValueError):
        start = today.replace(day=1)
    last_day = calendar.monthrange(start.year, start.month)[1]
    end = date(start.year, start.month, last_day)
    return start, end, start.strftime("%Y-%m")


def _money_total(queryset, field_name):
    money = DecimalField(max_digits=20, decimal_places=2)
    return queryset.aggregate(
        total=Coalesce(
            Sum(field_name, output_field=money),
            Value(Decimal("0.00"), output_field=money),
            output_field=money,
        )
    )["total"]


def _parse_filter_date(raw):
    """Return ``(date or None, invalid)``; bad input is ignored, never a server error."""
    if not raw:
        return None, False
    try:
        value = parse_date(raw)
    except ValueError:  # well formed but not a real date, e.g. 2026-02-30
        value = None
    return value, value is None


def _list_query(request, drop=(), **overrides):
    """Current filters as a URL-encoded query string, without the page number."""
    query = request.GET.copy()
    for key in ("page", *drop):
        query.pop(key, None)
    for key, value in overrides.items():
        query[key] = value
    return query.urlencode()


def _release_queryset_from_request(request):
    """Filter releases.

    With no date range the list shows the current month, except when searching or
    when ``range=all`` is given: then every date is searched, so a serial or MAC
    can be traced across months.
    """
    qs = EquipmentRelease.objects.select_related(
        "created_by", "updated_by", "unit__product", "pulled_unit__product"
    )

    search = request.GET.get("search", "").strip()
    activity = request.GET.get("activity", "").strip()
    status = request.GET.get("status", "").strip()
    start_date, start_invalid = _parse_filter_date(request.GET.get("start_date", "").strip())
    end_date, end_invalid = _parse_filter_date(request.GET.get("end_date", "").strip())
    if start_invalid or end_invalid:
        messages.warning(request, "An invalid date was ignored. Use a real calendar date.")

    # Dates typed by the user are echoed back to the form; the default month is not,
    # so a later search is not silently limited to that month.
    form_start, form_end = start_date, end_date
    month_label = ""
    if start_date or end_date:
        scope = "range"
    elif search or request.GET.get("range") == "all":
        scope = "all"
    else:
        scope = "month"
        start_date, end_date, _ = _month_bounds(request.GET.get("month"))
        month_label = start_date.strftime("%B %Y")

    if search:
        qs = qs.filter(
            Q(equipment__icontains=search)
            | Q(gpon__icontains=search)
            | Q(serial_number__icontains=search)
            | Q(mac_address__icontains=search)
            | Q(remarks__icontains=search)
            | Q(technical_in_charge__icontains=search)
            | Q(endorsed_to__icontains=search)
            | Q(pulled_unit__serial_number__icontains=search)
            | Q(pulled_unit__mac_address__icontains=search)
        )

    valid_activities = {value for value, _ in EquipmentRelease.Activity.choices}
    valid_statuses = {value for value, _ in EquipmentRelease.Status.choices}

    if activity in valid_activities:
        qs = qs.filter(activity=activity)
    if status == "blank":
        qs = qs.filter(status="")
    elif status == "open":
        qs = qs.filter(status__in=OPEN_RELEASE_STATUSES)
    elif status in valid_statuses:
        qs = qs.filter(status=status)
    if start_date:
        qs = qs.filter(release_date__gte=start_date)
    if end_date:
        qs = qs.filter(release_date__lte=end_date)

    selected_status = status if status in valid_statuses or status in ("blank", "open") else ""
    return qs.order_by("-release_date", "-created_at"), {
        "search_query": search,
        "selected_activity": activity if activity in valid_activities else "",
        "selected_status": selected_status,
        "start_date": form_start,
        "end_date": form_end,
        "date_scope": scope,
        "scope_month_label": month_label,
    }


def _activity_tally(releases):
    """Workbook tally: installation, changed modem, activation, pull-out, other, total."""
    A = EquipmentRelease.Activity
    tally = releases.aggregate(
        installation=Count("id", filter=Q(activity=A.INSTALLATION)),
        changed_modem=Count("id", filter=Q(activity=A.TROUBLESHOOT_CHANGE_MODEM)),
        activation=Count("id", filter=Q(activity=A.ACTIVATION)),
        pull_out=Count("id", filter=Q(activity=A.PULL_OUT)),
        total=Count("id"),
    )
    tally["other"] = tally["total"] - sum(tally[k] for k in ("installation", "changed_modem", "activation", "pull_out"))
    return tally


def _dashboard_period(request):
    """The dashboard's period: one month (?month=2026-11) or a whole year (?period=year&year=2026)."""
    today = timezone.localdate()
    if request.GET.get("period") == "year":
        try:
            year = int(request.GET.get("year") or "")
        except ValueError:
            year = None
        if year is None or not 2000 <= year <= today.year + 1:
            year = _month_bounds(request.GET.get("month"))[0].year
        start, end = date(year, 1, 1), date(year, 12, 31)
        return {
            "is_year": True, "start": start, "end": end, "year": year, "label": str(year),
            # Month to show when switching back to the month view.
            "month_value": f"{year}-{(today.month if year == today.year else 12):02d}",
            "previous": (date(year - 1, 1, 1), date(year - 1, 12, 31)), "previous_label": str(year - 1),
            "release_query": f"start_date={start:%Y-%m-%d}&end_date={end:%Y-%m-%d}",
        }
    start, end, month_value = _month_bounds(request.GET.get("month"))
    previous_start, previous_end, _ = _month_bounds((start - timedelta(days=1)).strftime("%Y-%m"))
    return {
        "is_year": False, "start": start, "end": end, "year": start.year, "label": start.strftime("%B %Y"),
        "month_value": month_value,
        "previous": (previous_start, previous_end), "previous_label": previous_start.strftime("%B"),
        "release_query": f"month={month_value}",
    }


def _dashboard_years():
    """Years that have releases or collections, plus this year, newest first."""
    this_year = timezone.localdate().year
    found = [
        value.year for value in (
            *EquipmentRelease.objects.aggregate(a=Min("release_date"), b=Max("release_date")).values(),
            *CollectionRecord.objects.aggregate(a=Min("collection_date"), b=Max("collection_date")).values(),
        ) if value
    ]
    first, last = min(found + [this_year]), max(found + [this_year])
    return list(range(last, first - 1, -1))


def _period_bars(period, counts, url_for, today):
    """Bars for a dashboard chart: one per day (month view) or per month (year view).

    ``counts`` maps a date (day view) or month number (year view) to a number.
    """
    from calendar import monthrange

    start, end = period["start"], period["end"]
    bars = []
    if period["is_year"]:
        for month in range(1, 13):
            first = date(start.year, month, 1)
            last = first.replace(day=monthrange(start.year, month)[1])
            bars.append({"value": counts.get(month, 0), "tick": f"{first:%b}", "name": f"{first:%B %Y}",
                         "future": first > today, "url": url_for(first, last, f"{first:%Y-%m}")})
    else:
        for day in range(1, end.day + 1):
            when = start.replace(day=day)
            bars.append({"value": counts.get(when, 0),
                         "tick": str(day) if day in (1, 5, 10, 15, 20, 25) or day == end.day else "",
                         "name": f"{when:%a}, {when:%b} {day}", "future": when > today,
                         "url": url_for(when, when, f"{when:%Y-%m}")})
    peak = max([bar["value"] for bar in bars] + [0])
    for bar in bars:
        bar["pct"] = round(bar["value"] * 100 / peak) if peak else 0
    busiest = max(bars, key=lambda bar: bar["value"]) if peak else None
    return {"bars": bars, "columns": len(bars), "peak": peak, "busiest": busiest}


@login_required
def dashboard(request):
    period = _dashboard_period(request)
    month_start, month_end = period["start"], period["end"]
    month_releases = EquipmentRelease.objects.filter(release_date__range=(month_start, month_end))
    month_collections = CollectionRecord.objects.filter(collection_date__range=(month_start, month_end))
    previous_start, previous_end = period["previous"]

    # Activity bars for the month
    tally = _activity_tally(month_releases)
    labels = [("installation", "Installation"), ("changed_modem", "Changed modem"),
              ("activation", "Activation"), ("pull_out", "Pull-out"), ("other", "Other")]
    top = max([tally[key] for key, _ in labels] + [1])
    activity_rows = [{"label": label, "count": tally[key], "pct": round(tally[key] * 100 / top)} for key, label in labels]

    # Needs attention
    unremitted = CollectionRecord.objects.filter(status__in=UNREMITTED_COLLECTION_STATUSES)
    attention = {
        "awaiting_status": month_releases.filter(status="").count(),
        "open_releases": EquipmentRelease.objects.filter(status__in=OPEN_RELEASE_STATUSES).count(),
        "unremitted_count": unremitted.count(),
        "unremitted_total": _money_total(unremitted, "cash_amount") + _money_total(unremitted, "online_payment"),
        "low_products": Product.objects.filter(quantity__lte=LOW_STOCK_AT).count(),
    }

    # Collections for the month
    cash_total = _money_total(month_collections, "cash_amount")
    online_total = _money_total(month_collections, "online_payment")
    collection_total = cash_total + online_total
    remitted = month_collections.filter(status=CollectionRecord.Status.REMITTED)
    remitted_total = _money_total(remitted, "cash_amount") + _money_total(remitted, "online_payment")

    today = timezone.localdate()
    release_list_url = reverse("inventory:release_list")
    collection_list_url = reverse("inventory:collection_list")
    if period["is_year"]:
        release_counts = {
            row["month"].month: row["n"]
            for row in month_releases.annotate(month=TruncMonth("release_date")).values("month").annotate(n=Count("id"))
        }
        collection_counts = {
            row["month"].month: row["amount"]
            for row in month_collections.annotate(month=TruncMonth("collection_date")).values("month").annotate(
                amount=Sum(F("cash_amount") + F("online_payment")))
        }
    else:
        release_counts = dict(month_releases.values_list("release_date").annotate(n=Count("id")))
        collection_counts = dict(month_collections.values_list("collection_date").annotate(
            amount=Sum(F("cash_amount") + F("online_payment"))))
    releases_chart = _period_bars(
        period, release_counts,
        lambda first, last, month: f"{release_list_url}?start_date={first:%Y-%m-%d}&end_date={last:%Y-%m-%d}", today)
    collections_chart = _period_bars(
        period, {key: value or Decimal("0") for key, value in collection_counts.items()},
        lambda first, last, month: f"{collection_list_url}?month={month}", today)
    A = EquipmentRelease.Activity
    activity_links = {
        "installation": A.INSTALLATION, "changed_modem": A.TROUBLESHOOT_CHANGE_MODEM,
        "activation": A.ACTIVATION, "pull_out": A.PULL_OUT,
    }
    for row, (key, _label) in zip(activity_rows, labels):
        row["url"] = (f"{release_list_url}?{period['release_query']}&activity={activity_links[key]}"
                      if key in activity_links else f"{release_list_url}?{period['release_query']}")
    low_stock = Product.objects.filter(quantity__lte=LOW_STOCK_AT).order_by("quantity", "name")

    context = {
        "releases_chart": releases_chart,
        "collections_chart": collections_chart,
        "low_stock": low_stock[:6],
        "low_stock_more": max(low_stock.count() - 6, 0),
        "period": period,
        "years": _dashboard_years(),
        "month_value": period["month_value"],
        "month_label": period["label"],
        "tally": tally,
        "previous_total": EquipmentRelease.objects.filter(release_date__range=(previous_start, previous_end)).count(),
        "previous_label": period["previous_label"],
        "activity_rows": activity_rows,
        "attention": attention,
        "cash_total": cash_total,
        "online_total": online_total,
        "collection_total": collection_total,
        "remitted_pct": round(remitted_total * 100 / collection_total) if collection_total else 0,
        "low_stock_at": LOW_STOCK_AT,
        "recent_releases": EquipmentRelease.objects.select_related("unit", "pulled_unit")[:6],
    }
    return render(request, "inventory/dashboard.html", context)


@login_required
def trace(request):
    """Find a unit by serial, MAC or GPON across products and every release."""
    query = request.GET.get("q", "").strip()
    units, releases = [], []
    if query:
        try:
            mac = normalize_mac(query)
        except ValueError:
            mac = None
        unit_filter = Q(serial_number__icontains=query) | Q(mac_address__icontains=query) | Q(gpon__icontains=query)
        release_filter = (
            Q(serial_number__icontains=query) | Q(mac_address__icontains=query) | Q(gpon__icontains=query)
            | Q(unit__serial_number__icontains=query) | Q(unit__gpon__icontains=query)
            | Q(pulled_unit__serial_number__icontains=query) | Q(pulled_unit__mac_address__icontains=query)
            | Q(pulled_unit__gpon__icontains=query)
        )
        if mac:
            unit_filter |= Q(mac_address=mac)
            release_filter |= Q(mac_address__iexact=mac) | Q(unit__mac_address=mac) | Q(pulled_unit__mac_address=mac)
        units = list(StockUnit.objects.filter(unit_filter).select_related("product").order_by("product__name", "serial_number")[:50])
        releases = list(
            EquipmentRelease.objects.filter(release_filter).select_related("unit", "pulled_unit")
            .order_by("-release_date", "-created_at")[:50]
        )
    return render(request, "inventory/trace.html", {"query": query, "units": units, "releases": releases})


# ---------------------------------------------------------------------------
# Stockroom / products
# ---------------------------------------------------------------------------
@login_required
def product_list(request):
    query = request.GET.get("search", "").strip()
    selected_category = request.GET.get("category", "").strip()
    selected_local = request.GET.get("local", "").strip()
    selected_stock = request.GET.get("stock", "").strip()
    selected_sort = request.GET.get("sort", "").strip()
    if selected_stock not in STOCK_FILTERS:
        selected_stock = ""
    if selected_sort not in PRODUCT_SORTS:
        selected_sort = "name"

    products = Product.objects.annotate(
        out_units=Count("units", filter=Q(units__status=StockUnit.Status.RELEASED)),
        check_units=Count("units", filter=Q(units__status__in=CHECK_UNIT_STATUSES)),
        total_units=Count("units"),
    )
    if query:
        matching = StockUnit.objects.filter(
            Q(serial_number__icontains=query) | Q(mac_address__icontains=query)
        ).values("product_id")
        products = products.filter(
            Q(name__icontains=query) | Q(serial__icontains=query) | Q(pk__in=matching)
        )
    if selected_category:
        products = products.filter(category=selected_category)
    if selected_local:
        products = products.filter(local=selected_local)
    if selected_stock == "ok":
        products = products.filter(quantity__gt=LOW_STOCK_AT)
    elif selected_stock == "low":
        products = products.filter(quantity__gt=0, quantity__lte=LOW_STOCK_AT)
    elif selected_stock == "out":
        products = products.filter(quantity=0)
    elif selected_stock == "count":
        products = products.filter(tracks_units=False)
    products = products.order_by(*PRODUCT_SORTS[selected_sort][1])

    all_products = Product.objects.all()
    total_products = all_products.count()
    total_quantity = all_products.aggregate(total=Sum("quantity"))["total"] or 0
    money = DecimalField(max_digits=20, decimal_places=2)
    total_value = all_products.aggregate(
        total=Coalesce(
            Sum(F("quantity") * F("price"), output_field=money),
            Value(Decimal("0.00"), output_field=money),
            output_field=money,
        )
    )["total"]
    low_stock = all_products.filter(quantity__lte=LOW_STOCK_AT, quantity__gt=0).count()
    out_of_stock = all_products.filter(quantity=0).count()
    out_with_team = StockUnit.objects.filter(status=StockUnit.Status.RELEASED).count()
    count_pending = all_products.filter(tracks_units=False).count()

    paginator = Paginator(products, PRODUCTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(
        page_obj.number, on_each_side=1, on_ends=1
    )
    filtered = bool(query or selected_category or selected_local or selected_stock)

    return render(
        request,
        "inventory/product_list.html",
        {
            "page_obj": page_obj,
            "page_range": page_range,
            "pagination_ellipsis": Paginator.ELLIPSIS,
            "list_query": _list_query(request),
            "search_query": query,
            "selected_category": selected_category,
            "selected_local": selected_local,
            "selected_stock": selected_stock,
            "selected_sort": selected_sort,
            "stock_filters": STOCK_FILTERS.items(),
            "sorts": [(key, label) for key, (label, _) in PRODUCT_SORTS.items()],
            "filtered": filtered,
            "categories": Product.CATEGORY_CHOICES,
            "locals": LOCAL_CHOICES,
            "total_products": total_products,
            "total_quantity": total_quantity,
            "total_value": total_value,
            "low_stock": low_stock,
            "out_of_stock": out_of_stock,
            "out_with_team": out_with_team,
            "count_pending": count_pending,
            "low_stock_at": LOW_STOCK_AT,
        },
    )


def _product_form_view(request, instance=None):
    """Add or edit a product in the Products list (name, kind, picture...)."""
    is_edit = instance is not None
    form = ProductForm(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        product = form.save(commit=False)
        if not is_edit:
            product.created_by = request.user
        product.save()
        messages.success(request, f"{product.name} {'updated' if is_edit else 'added to Products'}.")
        if not is_edit and request.user.has_perm("inventory.add_stockunit") and "add_stock" in request.POST:
            return redirect(f"{reverse('inventory:stock_add')}?product={product.pk}")
        return redirect("inventory:product_catalog")
    return render(
        request,
        "inventory/product_form.html",
        {"form": form, "is_edit": is_edit, "product": instance,
         "title": "Edit product" if is_edit else "Add product"},
    )


@login_required
def product_catalog(request):
    """Products: the list of items the team uses, with who added each."""
    query = request.GET.get("search", "").strip()
    selected_category = request.GET.get("category", "").strip()
    products = Product.objects.select_related("created_by").annotate(total_units=Count("units"))
    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))
    if selected_category:
        products = products.filter(category=selected_category)
    paginator = Paginator(products.order_by("name"), PRODUCTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "inventory/product_catalog.html",
        {
            "page_obj": page_obj,
            "page_range": paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
            "pagination_ellipsis": Paginator.ELLIPSIS,
            "list_query": _list_query(request),
            "search_query": query,
            "selected_category": selected_category,
            "categories": Product.CATEGORY_CHOICES,
            "filtered": bool(query or selected_category),
            "total_products": Product.objects.count(),
        },
    )


@login_required
@permission_required("inventory.add_product", raise_exception=True)
def product_create(request):
    return _product_form_view(request)


@login_required
@permission_required("inventory.change_product", raise_exception=True)
def product_update(request, pk):
    return _product_form_view(request, get_object_or_404(Product, pk=pk))


@login_required
@permission_required("inventory.add_stockunit", raise_exception=True)
def stock_add(request):
    """Add stock: pick a product from Products, paste its units, attach the delivery file."""
    initial_product = Product.objects.filter(pk=request.GET.get("product") or None).first() if (
        request.GET.get("product") or "").isdigit() else None
    stock_form = StockAddForm(request.POST or None, request.FILES or None,
                              initial={"product": initial_product} if initial_product else None)
    units_form = None
    product = None
    if request.method == "POST":
        if stock_form.is_valid():
            product = stock_form.cleaned_data["product"]
        units_form = StockUnitBulkForm(request.POST, product=product or Product(), prefix="units")
        if product is not None and units_form.is_valid():
            try:
                with transaction.atomic():
                    created = create_units(
                        product, units_form.cleaned_data["rows"], user=request.user,
                        date_received=units_form.cleaned_data["date_received"],
                        remarks=units_form.cleaned_data["remarks"],
                        count=units_form.cleaned_data.get("count") or 0,
                        attachment=stock_form.cleaned_data.get("attachment"),
                    )
                    picture = stock_form.cleaned_data.get("thumbnail")
                    if picture and request.user.has_perm("inventory.change_product"):
                        product.thumbnail = picture
                        product.save(update_fields=["thumbnail", "updated_at"])
            except IntegrityError:
                units_form.add_error(None, DUPLICATE_RACE_MESSAGE)
            else:
                messages.success(request, f"{created} units of {product.name} stocked.")
                return redirect("inventory:product_detail", pk=product.pk)
    else:
        units_form = StockUnitBulkForm(product=initial_product or Product(), prefix="units")
    products = Product.objects.order_by("name")
    return render(
        request,
        "inventory/stock_form.html",
        {"stock_form": stock_form, "units_form": units_form, "products": products,
         "selected_product": product or initial_product,
         "can_change_picture": request.user.has_perm("inventory.change_product")},
    )


@login_required
@permission_required("inventory.delete_product", raise_exception=True)
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    if product.units.exists():
        # Units are history (serials, releases); mark them Disposed instead of deleting.
        messages.error(request, "This product has stock units, so it cannot be deleted. Mark its units Disposed instead.")
        return redirect("inventory:product_catalog")
    if request.method == "POST":
        product.delete()
        messages.success(request, "Product deleted successfully.")
        return redirect("inventory:product_catalog")
    return render(request, "inventory/product_confirm_delete.html", {"product": product})


# ---------------------------------------------------------------------------
# Stock units (one physical item of a product)
# ---------------------------------------------------------------------------
@login_required
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    search = request.GET.get("search", "").strip()
    status = request.GET.get("status", "").strip()
    valid_statuses = {value for value, _ in StockUnit.Status.choices}

    units = product.units.all()
    if search:
        units = units.filter(
            Q(serial_number__icontains=search)
            | Q(mac_address__icontains=search)
            | Q(gpon__icontains=search)
            | Q(remarks__icontains=search)
        )
    if status in valid_statuses:
        units = units.filter(status=status)

    counts = dict(product.units.values_list("status").annotate(total=Count("id")))
    status_counts = [
        {"value": value, "label": label, "count": counts.get(value, 0)}
        for value, label in StockUnit.Status.choices
    ]

    status_rank = Case(
        *[When(status=value, then=Value(rank)) for rank, value in enumerate(UNIT_STATUS_ORDER)],
        default=Value(len(UNIT_STATUS_ORDER)),
        output_field=IntegerField(),
    )
    paginator = Paginator(units.order_by(status_rank, "serial_number", "pk"), UNITS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    total_units = sum(counts.values())
    for item in status_counts:
        item["pct"] = round(item["count"] * 100 / total_units, 2) if total_units else 0
    return render(
        request,
        "inventory/product_detail.html",
        {
            "product": product,
            "deliveries": product.deliveries.select_related("created_by")[:12],
            "low_stock_at": LOW_STOCK_AT,
            "can_delete": not total_units,
            "page_obj": page_obj,
            "page_range": paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1),
            "pagination_ellipsis": Paginator.ELLIPSIS,
            "list_query": _list_query(request),
            "search_query": search,
            "selected_status": status if status in valid_statuses else "",
            "statuses": StockUnit.Status.choices,
            "status_counts": status_counts,
            "total_units": total_units,
            "in_stock_units": counts.get(StockUnit.Status.IN_STOCK, 0),
        },
    )


@login_required
def unit_detail(request, pk):
    """One unit and its history: received, released, returned, taken back."""
    unit = get_object_or_404(StockUnit.objects.select_related("product", "created_by", "updated_by"), pk=pk)
    events = [{"date": unit.date_received, "order": 0, "title": "Received into stock", "detail": "", "release": None}]
    for release in unit.releases.all():
        events.append({
            "date": release.release_date, "order": 1, "release": release,
            "title": f"Released · {release.get_activity_display()}",
            "detail": " · ".join(filter(None, [release.remarks, release.technical_in_charge,
                                               release.get_status_display() if release.status else "awaiting status"])),
        })
        if release.returned_on:
            events.append({"date": release.returned_on, "order": 2, "release": release,
                           "title": "Returned to the stockroom", "detail": release.remarks})
    for release in unit.pull_outs.all():
        events.append({
            "date": release.release_date, "order": 3, "release": release,
            "title": f"Taken back from customer · {release.get_activity_display()}",
            "detail": " · ".join(filter(None, [release.remarks, release.technical_in_charge])),
        })
    events.sort(key=lambda event: (event["date"], event["order"]), reverse=True)
    return render(request, "inventory/unit_detail.html", {"unit": unit, "product": unit.product, "events": events})


@login_required
@permission_required("inventory.change_product", raise_exception=True)
@require_POST
def product_finish_count(request, pk):
    """End the physical count: from now on quantity = In Stock units."""
    product = get_object_or_404(Product, pk=pk)
    if not product.tracks_units:
        recorded = product.quantity
        product.tracks_units = True
        product.save(update_fields=["tracks_units", "updated_at"])
        product.refresh_quantity()
        messages.success(
            request,
            f"Count finished. Quantity is now {product.quantity} In Stock units (was {recorded}).",
        )
    return redirect("inventory:product_detail", pk=product.pk)


@login_required
@permission_required("inventory.add_stockunit", raise_exception=True)
def unit_bulk_add(request, pk):
    """Older "Add units" link: now Add stock with this product chosen."""
    product = get_object_or_404(Product, pk=pk)
    return redirect(f"{reverse('inventory:stock_add')}?product={product.pk}")


@login_required
@permission_required("inventory.change_stockunit", raise_exception=True)
def unit_update(request, pk):
    unit = get_object_or_404(StockUnit.objects.select_related("product"), pk=pk)
    if request.method == "POST":
        form = StockUnitForm(request.POST, instance=unit)
        if form.is_valid():
            unit = form.save(commit=False)
            unit.updated_by = request.user
            unit.save()
            unit.product.refresh_quantity()
            messages.success(request, "Unit updated successfully.")
            return redirect("inventory:product_detail", pk=unit.product_id)
    else:
        form = StockUnitForm(instance=unit)
    return render(request, "inventory/unit_form.html", {"form": form, "unit": unit, "product": unit.product})


# ---------------------------------------------------------------------------
# Equipment release records
# ---------------------------------------------------------------------------
@login_required
def release_list(request):
    releases, filters = _release_queryset_from_request(request)
    total = releases.count()
    awaiting_status = releases.filter(status="").count()
    installed = releases.filter(status=EquipmentRelease.Status.INSTALLED).count()
    returned = releases.filter(status=EquipmentRelease.Status.RETURNED).count()

    paginator = Paginator(releases, RELEASES_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)

    context = {
        **filters,
        "page_obj": page_obj,
        "page_range": page_range,
        "pagination_ellipsis": Paginator.ELLIPSIS,
        "list_query": _list_query(request),
        "all_dates_query": _list_query(request, drop=("start_date", "end_date", "month"), range="all"),
        "this_month_query": _list_query(request, drop=("start_date", "end_date", "month", "range", "search")),
        "activities": EquipmentRelease.Activity.choices,
        "statuses": EquipmentRelease.Status.choices,
        "quick_statuses": QUICK_STATUSES,
        "quick_status_values": [value for value, _ in QUICK_STATUSES],
        "current_url": request.get_full_path(),
        "total": total,
        "awaiting_status": awaiting_status,
        "installed": installed,
        "returned": returned,
    }
    return render(request, "inventory/release_list.html", context)


def _release_form_view(request, instance=None):
    is_edit = instance is not None
    if request.method == "POST":
        form = EquipmentReleaseForm(request.POST, instance=instance)
        if form.is_valid():
            try:
                release = save_release(form, request.user)
            except UnitUnavailable as exc:
                form.add_error("unit_lookup", str(exc))
            else:
                note = ""
                if release.unit_id:
                    note = f" Unit {unit_label(release.unit)} is now {release.unit.get_status_display()}."
                if release.pulled_unit_id:
                    note += f" Customer unit {unit_label(release.pulled_unit)} recorded as Pulled Out."
                messages.success(
                    request,
                    ("Release updated." if is_edit else "Equipment release recorded.") + note,
                )
                return redirect("inventory:release_list")
    else:
        initial = {"release_date": timezone.localdate()} if not is_edit else None
        form = EquipmentReleaseForm(instance=instance, initial=initial)

    return render(
        request,
        "inventory/release_form.html",
        {
            "form": form,
            "people": _release_people(),
            "release": instance,
            "title": "Edit release" if is_edit else "Release equipment",
            "is_edit": is_edit,
        },
    )


def _release_people():
    """Names typed before in "Endorsed to", plus active team members, for suggestions."""
    names = set()
    recent = EquipmentRelease.objects.order_by("-pk").values_list("endorsed_to", flat=True)[:500]
    names.update(name.strip() for name in recent if name and name.strip())
    try:
        from technical_schedule.models import StaffMember
        names.update(StaffMember.objects.filter(is_active=True).values_list("name", flat=True))
    except Exception:  # the schedule app is optional for this list
        pass
    return sorted(names, key=str.casefold)


# Statuses that can be set straight from the release list. RETURNED goes through
# Record return, which also brings the unit back.
QUICK_STATUSES = [
    ("", "No status yet"),
    (EquipmentRelease.Status.INSTALLED, "Installed"),
    (EquipmentRelease.Status.PENDING, "Pending"),
    (EquipmentRelease.Status.RESCHEDULE, "Reschedule"),
    (EquipmentRelease.Status.MODEM_REPLACEMENT, "Modem replacement"),
]


@login_required
@permission_required("inventory.change_equipmentrelease", raise_exception=True)
def release_set_status(request, pk):
    """Set a release's status from the list (POST), then go back to the same list."""
    if request.method != "POST":
        return redirect("inventory:release_list")
    release = get_object_or_404(EquipmentRelease, pk=pk)
    status = request.POST.get("status", "")
    allowed = {value for value, _ in QUICK_STATUSES}
    if release.status == EquipmentRelease.Status.RETURNED:
        messages.error(request, "This release is already returned. Open it to change it.")
    elif status not in allowed:
        messages.error(request, "Choose a status from the list.")
    elif status != release.status:
        release.status = status
        release.updated_by = request.user
        release.save(update_fields=["status", "updated_by", "updated_at"])
        label = dict(QUICK_STATUSES)[status]
        messages.success(request, f"{release.equipment} on {release.release_date:%b} {release.release_date.day}: status set to {label}.")
    back = request.POST.get("next", "")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(back)
    return redirect("inventory:release_list")


@login_required
@permission_required("inventory.change_equipmentrelease", raise_exception=True)
def release_return(request, pk):
    """Record return: the unit comes back In Stock (default) or For Checking."""
    release = get_object_or_404(EquipmentRelease.objects.select_related("unit__product"), pk=pk)
    if release.unit_id and not request.user.has_perm("inventory.change_stockunit"):
        raise PermissionDenied
    form = ReleaseReturnForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        record_return(
            release, user=request.user, return_to=form.cleaned_data["return_to"],
            returned_on=form.cleaned_data["returned_on"], note=form.cleaned_data["note"],
        )
        if release.unit_id:
            release.unit.refresh_from_db()
            messages.success(request, f"Return recorded. Unit {unit_label(release.unit)} is now {release.unit.get_status_display()}.")
        else:
            messages.success(request, "Return recorded.")
        return redirect("inventory:release_list")
    return render(request, "inventory/release_return.html", {"form": form, "release": release})


@login_required
def unit_search(request):
    """In Stock units of one product, for the release form's unit picker (JSON)."""
    product_id = request.GET.get("product", "")
    query = request.GET.get("q", "").strip()
    units = StockUnit.objects.none()
    if product_id.isdigit():
        units = StockUnit.objects.filter(product_id=int(product_id), status=StockUnit.Status.IN_STOCK)
        if query:
            units = units.filter(
                Q(serial_number__icontains=query) | Q(mac_address__icontains=query) | Q(gpon__icontains=query)
            )
    results = [
        {"value": unit_label(u), "received": f"{u.date_received:%b} {u.date_received.day}, {u.date_received.year}" if u.date_received else ""}
        for u in units.select_related("product").order_by("date_received", "pk")[:15]
    ]
    return JsonResponse({"results": results})


@login_required
@permission_required("inventory.add_equipmentrelease", raise_exception=True)
def release_create(request):
    return _release_form_view(request)


@login_required
@permission_required("inventory.change_equipmentrelease", raise_exception=True)
def release_update(request, pk):
    return _release_form_view(request, get_object_or_404(EquipmentRelease, pk=pk))


# ---------------------------------------------------------------------------
# Collections
# ---------------------------------------------------------------------------
@login_required
def collection_list(request):
    month_start, month_end, month_value = _month_bounds(request.GET.get("month"))
    records = CollectionRecord.objects.filter(
        collection_date__range=(month_start, month_end)
    ).order_by("-collection_date", "-created_at")
    sort, columns, sorted_records = _sorted_collections(request, records)

    cash_total = _money_total(records, "cash_amount")
    online_total = _money_total(records, "online_payment")
    daily_chart, remit_chart = _collection_charts(records, month_start, month_end)

    paginator = Paginator(sorted_records, COLLECTIONS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))
    page_range = paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)

    return render(
        request,
        "inventory/collection_list.html",
        {
            "columns": columns,
            "sort": sort,
            "return_to": request.get_full_path(),
            "page_obj": page_obj,
            "page_range": page_range,
            "pagination_ellipsis": Paginator.ELLIPSIS,
            "list_query": _list_query(request),
            "month_value": month_value,
            "month_label": month_start.strftime("%B %Y"),
            "cash_total": cash_total,
            "online_total": online_total,
            "grand_total": cash_total + online_total,
            "daily_chart": daily_chart,
            "remit_chart": remit_chart,
        },
    )


def _sorted_collections(request, records):
    """The month's records in the order picked by clicking a column header (?sort=cash, ?sort=-cash)."""
    keys = {key: (label, field, numeric) for key, label, field, numeric in COLLECTION_COLUMNS}
    raw = request.GET.get("sort") or "-date"
    key = raw.lstrip("-")
    if key not in keys:
        raw, key = "-date", "date"
    descending = raw.startswith("-")
    money = DecimalField(max_digits=14, decimal_places=2)
    records = records.annotate(total=ExpressionWrapper(F("cash_amount") + F("online_payment"), output_field=money))
    field = keys[key][1]
    primary = F(field).desc(nulls_last=True) if descending else F(field).asc(nulls_last=True)
    ordered = records.order_by(primary, "-collection_date", "-created_at")

    columns = []
    for column_key, label, _field, numeric in COLLECTION_COLUMNS:
        active = column_key == key
        if active:
            next_sort = column_key if descending else f"-{column_key}"
        else:
            next_sort = f"-{column_key}" if numeric else column_key  # money: biggest first
        columns.append({
            "key": column_key, "label": label, "numeric": numeric, "active": active,
            "descending": active and descending,
            "aria_sort": ("descending" if descending else "ascending") if active else None,
            "query": _list_query(request, sort=next_sort),
        })
    return raw, columns, ordered


def _collection_charts(records, month_start, month_end):
    """Data for the two collection charts: daily cash/online totals, and remitted vs not yet."""
    by_day = {
        row["collection_date"]: row
        for row in records.values("collection_date").annotate(
            cash=Coalesce(Sum("cash_amount"), Value(Decimal("0")), output_field=DecimalField(max_digits=14, decimal_places=2)),
            online=Coalesce(Sum("online_payment"), Value(Decimal("0")), output_field=DecimalField(max_digits=14, decimal_places=2)),
        )
    }
    days = []
    day = month_start
    while day <= month_end:
        row = by_day.get(day, {})
        cash, online = row.get("cash") or Decimal("0"), row.get("online") or Decimal("0")
        days.append({"date": day, "cash": cash, "online": online, "total": cash + online,
                     "recorded": day in by_day, "tick": day.day in (1, 5, 10, 15, 20, 25) or day == month_end})
        day += timedelta(days=1)
    peak = max((d["total"] for d in days), default=Decimal("0"))
    for d in days:
        d["cash_pct"] = float(d["cash"] * 100 / peak) if peak else 0
        d["online_pct"] = float(d["online"] * 100 / peak) if peak else 0
    best = max(days, key=lambda d: d["total"]) if peak else None
    daily = {"days": days, "peak": peak, "best": best,
             "active_days": sum(1 for d in days if d["total"]), "has_data": bool(peak)}

    money = DecimalField(max_digits=14, decimal_places=2)
    def amount(qs):
        return qs.aggregate(total=Coalesce(Sum(F("cash_amount") + F("online_payment"), output_field=money),
                                           Value(Decimal("0")), output_field=money))["total"]
    remitted_qs = records.filter(status=CollectionRecord.Status.REMITTED)
    waiting_qs = records.exclude(
        status__in=(CollectionRecord.Status.REMITTED, CollectionRecord.Status.NO_COLLECTION)
    )
    remitted, waiting = amount(remitted_qs), amount(waiting_qs)
    whole = remitted + waiting
    remit = {
        "remitted": remitted, "waiting": waiting, "total": whole,
        "remitted_count": remitted_qs.count(), "waiting_count": waiting_qs.count(),
        "remitted_pct": float(remitted * 100 / whole) if whole else 0,
        "waiting_pct": float(waiting * 100 / whole) if whole else 0,
    }
    return daily, remit


def _collection_return_to(request, record=None):
    """Where to go after saving or cancelling: the list page it was opened from, else the record's month."""
    target = request.POST.get("return_to") or request.GET.get("return_to") or ""
    list_url = reverse("inventory:collection_list")
    if (
        target.startswith(list_url)
        and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure())
    ):
        return target
    if record is not None and record.collection_date:
        return f"{list_url}?month={record.collection_date:%Y-%m}"
    return list_url


def _collection_form_view(request, instance=None):
    is_edit = instance is not None
    in_dialog = request.GET.get("dialog") == "1" or request.POST.get("dialog") == "1"
    if request.method == "POST":
        form = CollectionRecordForm(request.POST, instance=instance)
        if form.is_valid():
            record = form.save(commit=False)
            if not is_edit:
                record.created_by = request.user
            record.updated_by = request.user
            record.save()
            day = f"{record.collection_date:%b} {record.collection_date.day}"
            messages.success(request, f"Collection for {day} updated." if is_edit else f"Collection for {day} added.")
            target = _collection_return_to(request, record)
            if in_dialog:
                return JsonResponse({"ok": True, "redirect": target})
            return redirect(target)
    else:
        # "Prep by F.E." is the field engineer, not the office user entering the record.
        initial = {"collection_date": timezone.localdate()} if not is_edit else None
        form = CollectionRecordForm(instance=instance, initial=initial)
    context = {
        "form": form,
        "record": instance,
        "title": "Edit collection" if is_edit else "Add collection",
        "return_to": _collection_return_to(request, instance),
        "in_dialog": in_dialog,
        "form_action": request.path,
    }
    template = "inventory/_collection_dialog.html" if in_dialog else "inventory/collection_form.html"
    return render(request, template, context)


@login_required
@permission_required("inventory.add_collectionrecord", raise_exception=True)
def collection_create(request):
    return _collection_form_view(request)


@login_required
@permission_required("inventory.change_collectionrecord", raise_exception=True)
def collection_update(request, pk):
    return _collection_form_view(request, get_object_or_404(CollectionRecord, pk=pk))


# ---------------------------------------------------------------------------
# Reports / exports
# ---------------------------------------------------------------------------
@login_required
def reports(request):
    month_start, month_end, month_value = _month_bounds(request.GET.get("month"))
    releases = EquipmentRelease.objects.filter(
        release_date__range=(month_start, month_end)
    )
    collections = CollectionRecord.objects.filter(
        collection_date__range=(month_start, month_end)
    )

    summary = {
        "installation": releases.filter(activity=EquipmentRelease.Activity.INSTALLATION).count(),
        "pull_out": releases.filter(activity=EquipmentRelease.Activity.PULL_OUT).count(),
        "changed_modem": releases.filter(
            activity=EquipmentRelease.Activity.TROUBLESHOOT_CHANGE_MODEM
        ).count(),
        "activation": releases.filter(activity=EquipmentRelease.Activity.ACTIVATION).count(),
        "total": releases.count(),
    }
    cash_total = _money_total(collections, "cash_amount")
    online_total = _money_total(collections, "online_payment")

    return render(
        request,
        "inventory/reports.html",
        {
            "month_value": month_value,
            "month_label": month_start.strftime("%B %Y"),
            "summary": summary,
            "releases": releases.order_by("release_date", "created_at"),
            "collections": collections.order_by("collection_date", "created_at"),
            "cash_total": cash_total,
            "online_total": online_total,
            "grand_total": cash_total + online_total,
        },
    )


@login_required
def release_export_csv(request):
    month_start, month_end, month_value = _month_bounds(request.GET.get("month"))
    releases = EquipmentRelease.objects.filter(
        release_date__range=(month_start, month_end)
    ).order_by("release_date", "created_at")

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="inventory-releases-{month_value}.csv"'
    response.write("﻿")  # BOM so Excel reads UTF-8 names correctly (same as Records)
    writer = csv.writer(response)
    writer.writerow(
        [csv_safe(value) for value in [
            "DATE",
            "ACTIVITY",
            "EQUIPMENT",
            "GPON",
            "SERIAL #",
            "MAC ADDRESS",
            "REMARKS",
            "STATUS",
            "TECHNICAL IN CHARGE",
            "ENDORSED TO",
        ]]
    )
    for row in releases:
        writer.writerow(
            [csv_safe(value) for value in [
                row.release_date.strftime("%m/%d/%Y"),
                row.get_activity_display(),
                row.equipment,
                row.gpon,
                row.serial_number,
                row.mac_address,
                row.remarks,
                row.get_status_display() if row.status else "",
                row.technical_in_charge,
                row.endorsed_to,
            ]]
        )
    return response


@login_required
def collection_export_csv(request):
    month_start, month_end, month_value = _month_bounds(request.GET.get("month"))
    records = CollectionRecord.objects.filter(
        collection_date__range=(month_start, month_end)
    ).order_by("collection_date", "created_at")

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="daily-collections-{month_value}.csv"'
    response.write("﻿")  # BOM so Excel reads UTF-8 names correctly (same as Records)
    writer = csv.writer(response)
    writer.writerow(
        [csv_safe(value) for value in [
            "DATE",
            "CASH AMOUNT",
            "ONLINE PAYMENT",
            "TOTAL",
            "PREP BY F.E.",
            "APPROVER",
            "DATE RECEIVED",
            "DATE REMITTED",
            "STATUS",
            "REMARKS",
        ]]
    )
    for row in records:
        writer.writerow(
            [csv_safe(value) for value in [
                row.collection_date.strftime("%m/%d/%Y"),
                row.cash_amount,
                row.online_payment,
                row.total_amount,
                row.prepared_by,
                row.approved_by,
                row.date_received.strftime("%m/%d/%Y") if row.date_received else "",
                row.date_remitted.strftime("%m/%d/%Y") if row.date_remitted else "",
                row.get_status_display(),
                row.remarks,
            ]]
        )
    return response
