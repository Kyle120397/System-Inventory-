from datetime import date
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render, redirect, get_object_or_404

from .models import ActivationRecord, Local, Client
from .forms import ActivationForm

@login_required
def dashboard(request):
    return render(request, "records/dashboard.html")

@login_required
@permission_required(
    "records.view_activationrecord",
    raise_exception=True
)
def activation_list(request):
    selected_date = request.GET.get("date")
    selected_local = request.GET.get("local")

    activations = ActivationRecord.objects.all()

    # Default to today's records
    if selected_date:
        activations = activations.filter(
            activation_date=selected_date
        )
    else:
        selected_date = date.today().isoformat()
        activations = activations.filter(
            activation_date=date.today()
        )

    # Local filter
    if selected_local:
        activations = activations.filter(
            client__local_id=selected_local
        )

    activations = activations.order_by(
        "-activation_date",
        "-created_at"
    )

    locals = Local.objects.all().order_by("name")

    context = {
        "activations": activations,
        "locals": locals,
        "selected_date": selected_date,
        "selected_local": selected_local,
    }

    return render(
        request,
        "records/activation_list.html",
        context
    )

@login_required
@permission_required(
    "records.add_activationrecord",
    raise_exception=True
)
def activation_create(request):
    if request.method == "POST":
        form = ActivationForm(request.POST)

        if form.is_valid():

            account_number, client_name = form.cleaned_data["client_entry"]

            local = form.cleaned_data["local"]
            activation_date = form.cleaned_data["activation_date"]

            # Check if client already exists
            client = Client.objects.filter(
                account_number=account_number
            ).first()

            # Same account + same date = duplicate
            if client and ActivationRecord.objects.filter(
                client=client,
                activation_date=activation_date
            ).exists():

                form.add_error(
                    "client_entry",
                    "This client already has a record for the selected date."
                )

            else:

                # Create client if this is their first record
                if client is None:
                    client = Client.objects.create(
                        account_number=account_number,
                        client_name=client_name,
                        local=local,
                    )

                activation = form.save(commit=False)

                activation.client = client

                if request.user.is_authenticated:
                    activation.processed_by = request.user

                activation.save()

                return redirect("activation_list")

    else:
        form = ActivationForm()

    return render(
        request,
        "records/activation_form.html",
        {"form": form}
    )

@login_required
@permission_required(
    "records.change_activationrecord",
    raise_exception=True
)
def activation_edit(request, pk):
    activation = get_object_or_404(
        ActivationRecord,
        pk=pk
    )

    if request.method == "POST":
        form = ActivationForm(
            request.POST,
            instance=activation
        )

        if form.is_valid():

            account_number, client_name = form.cleaned_data["client_entry"]
            local = form.cleaned_data["local"]
            activation_date = form.cleaned_data["activation_date"]

            client = Client.objects.filter(
                account_number=account_number
            ).first()

            # Create client if account does not exist
            if client is None:
                client = Client.objects.create(
                    account_number=account_number,
                    client_name=client_name,
                    local=local
                )

            # Check duplicate, but ignore the record we're editing
            duplicate = ActivationRecord.objects.filter(
                client=client,
                activation_date=activation_date
            ).exclude(
                pk=activation.pk
            ).exists()

            if duplicate:
                form.add_error(
                    "client_entry",
                    "This client already has a record for the selected date."
                )

            else:
                # Keep client information updated
                client.client_name = client_name
                client.local = local
                client.save()

                activation = form.save(commit=False)
                activation.client = client

                if request.user.is_authenticated:
                    activation.processed_by = request.user

                activation.save()

                return redirect("activation_list")

    else:
        form = ActivationForm(instance=activation)

    return render(
        request,
        "records/activation_form.html",
        {
            "form": form,
            "editing": True,
            "activation": activation,
        }
    )