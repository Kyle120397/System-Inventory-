import csv
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import CorporateCircuitForm, TransportCircuitForm
from .models import CorporateCircuit, TransportCircuit, LOCAL_CHOICES
from django.core.paginator import Paginator


# Map circuit_type strings to their models and forms
CIRCUIT_REGISTRY = {
    "corporate": {"model": CorporateCircuit, "form": CorporateCircuitForm, "label": "Corporate"},
    "transport": {"model": TransportCircuit, "form": TransportCircuitForm, "label": "Transport"},
}


def _get_registry(circuit_type):
    """Helper to fetch the correct model/form pair, defaulting to corporate."""
    return CIRCUIT_REGISTRY.get(circuit_type, CIRCUIT_REGISTRY["corporate"])


@login_required
def mainpage(request):
    current_type = request.GET.get("type", "corporate")
    registry = _get_registry(current_type)

    query = request.GET.get("search", "").strip()
    selected_local = request.GET.get("local", "").strip()

    circuits = registry["model"].objects.all()

    if query:
        circuits = circuits.filter(
            Q(company_name__icontains=query) | Q(circuit_id__icontains=query)
        )

    if selected_local:
        circuits = circuits.filter(local=selected_local)

    circuits = circuits.order_by("-registration_date")

    return render(
        request,
        "circuits_profiling/mainpage.html",
        {
            "circuits": circuits,
            "search_query": query,
            "selected_local": selected_local,
            "locals": LOCAL_CHOICES,
            "current_type": current_type,
        },
    )


@login_required
def circuit_create(request, circuit_type):
    registry = _get_registry(circuit_type)
    FormClass = registry["form"]

    if request.method == "POST":
        form = FormClass(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, f"{registry['label']} Circuit added successfully.")
            return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")
    else:
        form = FormClass()

    template = (
        "circuits_profiling/transport_circuit_form.html"
        if circuit_type == "transport"
        else "circuits_profiling/circuit_form.html"
    )

    return render(
        request,
        template,
        {
            "form": form,
            "title": f"Add {registry['label']} Circuit",
            "circuit_type": circuit_type,
        },
    )


@login_required
def circuit_update(request, circuit_type, pk):
    registry = _get_registry(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)
    FormClass = registry["form"]

    if request.method == "POST":
        form = FormClass(request.POST, request.FILES, instance=circuit)
        if form.is_valid():
            form.save()
            messages.success(request, "Circuit updated successfully.")
            return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")
    else:
        form = FormClass(instance=circuit)

    template = (
        "circuits_profiling/transport_circuit_form.html"
        if circuit_type == "transport"
        else "circuits_profiling/circuit_form.html"
    )

    return render(
        request,
        template,
        {"form": form, "title": "Edit Circuit", "circuit_type": circuit_type},
    )


@login_required
def circuit_delete(request, circuit_type, pk):
    registry = _get_registry(circuit_type)
    circuit = get_object_or_404(registry["model"], pk=pk)

    if request.method == "POST":
        circuit.delete()
        messages.success(request, "Circuit deleted successfully.")
        return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")

    return render(
        request,
        "circuits_profiling/circuit_confirm_delete.html",
        {"circuit": circuit, "circuit_type": circuit_type},
    )


@login_required
def circuit_import(request):
    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]
        circuit_type = request.POST.get("circuit_type", "corporate")
        registry = _get_registry(circuit_type)
        ModelClass = registry["model"]

        if not csv_file.name.endswith(".csv"):
            messages.error(request, "This is not a CSV file.")
            return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")

        try:
            decoded_file = csv_file.read().decode("utf-8").splitlines()
            reader = csv.DictReader(decoded_file)
            for row in reader:
                ModelClass.objects.create(
                    company_name=row.get("Company Name", ""),
                    circuit_id=row.get("Circuit ID", ""),
                    local=row.get("Local", ""),
                    registration_date=row.get("Registration Date", None),
                    circuit_length=row.get("Circuit Length", ""),
                    location_link=row.get("Location Link", ""),
                )
            messages.success(request, f"{registry['label']} circuits imported successfully.")
        except Exception as exc:
            messages.error(request, f"Error importing CSV: {exc}")

    return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")

@login_required
def mainpage(request):
    current_type = request.GET.get("type", "corporate")
    registry = _get_registry(current_type)

    query = request.GET.get("search", "").strip()
    selected_local = request.GET.get("local", "").strip()

    circuits = registry["model"].objects.all()

    if query:
        circuits = circuits.filter(
            Q(company_name__icontains=query) | Q(circuit_id__icontains=query)
        )

    if selected_local:
        circuits = circuits.filter(local=selected_local)

    # Order by latest first
    circuits = circuits.order_by("-registration_date")

       # --- PAGINATION LOGIC ---
    paginator = Paginator(circuits, 10) 
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    page_range = paginator.get_elided_page_range(page_obj.number, on_each_side=1, on_ends=1)
    # ------------------------

    return render(
        request,
        "circuits_profiling/mainpage.html",
        {
            "page_obj": page_obj,
            "page_range": page_range,  # <-- Pass this to the template
            "search_query": query,
            "selected_local": selected_local,
            "locals": LOCAL_CHOICES,
            "current_type": current_type,
        },
    )