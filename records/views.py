from datetime import date
from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render, redirect, get_object_or_404
from django.db.models import Q

from .models import ActivationRecord, ReconnectionRecord, Local, Client
from .forms import ActivationForm, ReconnectionForm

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
    selected_search = request.GET.get("search", "").strip()
    selected_sort = request.GET.get("sort", "")
    selected_direction = request.GET.get("direction", "asc")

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

    if selected_search:
        activations = activations.filter(
            Q(client__account_number__icontains=selected_search) |
            Q(client__client_name__icontains=selected_search)
        )

    total_entries = activations.count()

    total_activated = activations.filter(
        status="activated"
    ).count()

    total_processing = activations.filter(
        status="processing"
    ).count()

    
    # Sorting
    sort_fields = {
        "status": "status",
        "processed_by": "processed_by__username",
    }

    if selected_sort in sort_fields:
        sort_field = sort_fields[selected_sort]

        if selected_direction == "desc":
            sort_field = f"-{sort_field}"

        activations = activations.order_by(
            sort_field,
            "-created_at"
        )

    else:
        # Default sorting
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
    "selected_search": selected_search,
    "selected_sort": selected_sort,
    "selected_direction": selected_direction,

    "total_entries": total_entries,
    "total_activated": total_activated,
    "total_processing": total_processing,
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


@login_required
@permission_required(
    "records.view_reconnectionrecord",
    raise_exception=True
)
def reconnection_list(request):
    selected_date = request.GET.get("date")
    selected_local = request.GET.get("local")

    reconnections = ReconnectionRecord.objects.all()

    # Default to today's records
    if selected_date:
        reconnections = reconnections.filter(
            reconnection_date=selected_date
        )
    else:
        selected_date = date.today().isoformat()
        reconnections = reconnections.filter(
            reconnection_date=date.today()
        )

    # Local filter
    if selected_local:
        reconnections = reconnections.filter(
            client__local_id=selected_local
        )

    reconnections = reconnections.order_by(
        "-reconnection_date",
        "-created_at"
    )

    locals = Local.objects.all().order_by("name")

    context = {
        "reconnections": reconnections,
        "locals": locals,
        "selected_date": selected_date,
        "selected_local": selected_local,
    }

    return render(
        request,
        "records/reconnection_list.html",
        context
    )


@login_required
@permission_required(
    "records.add_reconnectionrecord",
    raise_exception=True
)
def reconnection_create(request):

    if request.method == "POST":
        form = ReconnectionForm(request.POST)

        if form.is_valid():

            account_number, client_name = (
                form.cleaned_data["client_entry"]
            )

            local = form.cleaned_data["local"]
            reconnection_date = form.cleaned_data[
                "reconnection_date"
            ]

            client = Client.objects.filter(
                account_number=account_number
            ).first()

            # Same account + same reconnection date = duplicate
            if client and ReconnectionRecord.objects.filter(
                client=client,
                reconnection_date=reconnection_date
            ).exists():

                form.add_error(
                    "client_entry",
                    "This client already has a reconnection record "
                    "for the selected date."
                )

            else:

                # Create client if account doesn't exist yet
                if client is None:
                    client = Client.objects.create(
                        account_number=account_number,
                        client_name=client_name,
                        local=local,
                    )

                reconnection = form.save(commit=False)

                reconnection.client = client
                reconnection.processed_by = request.user

                reconnection.save()

                return redirect("reconnection_list")

    else:
        form = ReconnectionForm()

    return render(
        request,
        "records/reconnection_form.html",
        {"form": form}
    )