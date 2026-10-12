import csv
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import CircuitProfileForm
from .models import CircuitProfile, LOCAL_CHOICES


@login_required
def mainpage(request):
    # Get the circuit type from URL, default to 'corporate'
    current_type = request.GET.get("type", "corporate")
    query = request.GET.get("search", "").strip()
    selected_local = request.GET.get("local", "").strip()

    # Filter by the current type
    circuits = CircuitProfile.objects.filter(circuit_type=current_type)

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
    if request.method == "POST":
        form = CircuitProfileForm(request.POST, request.FILES)
        if form.is_valid():
            circuit = form.save(commit=False)
            circuit.circuit_type = circuit_type
            circuit.save()
            messages.success(request, f"{circuit_type.capitalize()} Circuit added successfully.")
            return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")
    else:
        form = CircuitProfileForm()

    # Use a different template for transport circuits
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
            "title": f"Add {circuit_type.capitalize()} Circuit",
            "circuit_type": circuit_type,
        },
    )


@login_required
def circuit_update(request, pk):
    circuit = get_object_or_404(CircuitProfile, pk=pk)
    if request.method == "POST":
        form = CircuitProfileForm(request.POST, request.FILES, instance=circuit)
        if form.is_valid():
            form.save()
            messages.success(request, "Circuit updated successfully.")
            return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit.circuit_type}")
    else:
        form = CircuitProfileForm(instance=circuit)
    
    # Choose template based on circuit type
    template = (
        "circuits_profiling/transport_circuit_form.html"
        if circuit.circuit_type == "transport"
        else "circuits_profiling/circuit_form.html"
    )
    
    return render(
        request,
        template,
        {"form": form, "title": "Edit Circuit", "circuit_type": circuit.circuit_type},
    )


@login_required
def circuit_delete(request, pk):
    circuit = get_object_or_404(CircuitProfile, pk=pk)
    if request.method == "POST":
        circuit_type = circuit.circuit_type
        circuit.delete()
        messages.success(request, "Circuit deleted successfully.")
        return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")
    return render(
        request,
        "circuits_profiling/circuit_confirm_delete.html",
        {"circuit": circuit},
    )


@login_required
def circuit_import(request):
    if request.method == "POST" and request.FILES.get("csv_file"):
        csv_file = request.FILES["csv_file"]
        circuit_type = request.POST.get("circuit_type", "corporate")
        
        if not csv_file.name.endswith(".csv"):
            messages.error(request, "This is not a CSV file.")
            return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")

        try:
            decoded_file = csv_file.read().decode("utf-8").splitlines()
            reader = csv.DictReader(decoded_file)
            for row in reader:
                CircuitProfile.objects.create(
                    circuit_type=circuit_type,
                    company_name=row.get("Company Name", ""),
                    circuit_id=row.get("Circuit ID", ""),
                    local=row.get("Local", ""),
                    registration_date=row.get("Registration Date", None),
                    circuit_length=row.get("Circuit Length", ""),
                    location_link=row.get("Location Link", ""),
                )
            messages.success(request, f"{circuit_type.capitalize()} circuits imported successfully.")
        except Exception as exc:
            messages.error(request, f"Error importing CSV: {exc}")

    return redirect(f"{reverse('circuits_profiling:mainpage')}?type={circuit_type}")