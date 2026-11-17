import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from core.permissions import require_model_permission
from core.utils import csv_safe
from ..models import CircuitTicket
from .tickets import _ticket_queryset

EXPORT_FIELDS = [
    ("ticket_number", "Ticket number"),
    ("circuit_type", "Circuit type"),
    ("company_name", "Company"),
    ("circuit_id", "Circuit ID"),
    ("description", "Description"),
    ("remarks", "Remarks"),
    ("downtime_start", "Downtime start"),
    ("downtime_end", "Downtime end"),
    ("status", "Status"),
    ("created_by", "Created by"),
    ("created_at", "Created at"),
    ("closed_by", "Closed by"),
    ("closed_at", "Closed at"),
]


def _stamp(value):
    if value is None:
        return ""
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime("%Y-%m-%d %H:%M")


def _row(ticket, keys):
    circuit = ticket.content_object
    values = {
        "ticket_number": ticket.ticket_number,
        "circuit_type": "Corporate" if ticket.content_type.model == "corporatecircuit" else "Transport",
        "company_name": getattr(circuit, "company_name", ""),
        "circuit_id": getattr(circuit, "circuit_id", ""),
        "description": ticket.description or "",
        "remarks": ticket.remarks or "",
        "downtime_start": _stamp(ticket.downtime_start),
        "downtime_end": _stamp(ticket.downtime_end),
        "status": ticket.get_status_display(),
        "created_by": str(ticket.created_by or ""),
        "created_at": _stamp(ticket.created_at),
        "closed_by": str(ticket.closed_by or ""),
        "closed_at": _stamp(ticket.closed_at),
    }
    return [values.get(key, "") for key in keys]


def _clean(value):
    """Strip control characters that spreadsheet/PDF writers reject."""
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)
    return value


def _selected_fields(request):
    allowed = {key: label for key, label in EXPORT_FIELDS}
    chosen = [key for key in request.POST.getlist("fields") if key in allowed]
    if not chosen:
        chosen = [key for key, _label in EXPORT_FIELDS]
    labels = [allowed[key] for key in chosen]
    return chosen, labels


def _csv_response(tickets, keys, labels):
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(labels)
    for ticket in tickets:
        writer.writerow([csv_safe(item) if isinstance(item, str) else item for item in _row(ticket, keys)])
    response = HttpResponse(buffer.getvalue(), content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="circuit-tickets.csv"'
    return response


def _xlsx_response(tickets, keys, labels):
    book = Workbook()
    sheet = book.active
    sheet.title = "Circuit tickets"
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="1F4E79")
    sheet.append(labels)
    for cell in sheet[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical="center")
    for ticket in tickets:
        sheet.append([_clean(item) for item in _row(ticket, keys)])
    for column in sheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column) + 4, 48)
        sheet.column_dimensions[column[0].column_letter].width = width
    output = BytesIO()
    book.save(output)
    response = HttpResponse(
        output.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = 'attachment; filename="circuit-tickets.xlsx"'
    return response


def _pdf_response(tickets, keys, labels):
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="Circuit tickets",
    )
    styles = getSampleStyleSheet()
    heading = ParagraphStyle(
        "TicketHeading",
        parent=styles["Heading1"],
        fontName="Times-Bold",
        fontSize=16,
        textColor=colors.HexColor("#1F4E79"),
        spaceAfter=2,
    )
    subhead = ParagraphStyle(
        "TicketSub",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=9,
        textColor=colors.HexColor("#4A4A4A"),
        spaceAfter=10,
    )
    cell = ParagraphStyle(
        "TicketCell",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=7.5,
        leading=9,
        alignment=TA_LEFT,
    )
    header_cell = ParagraphStyle(
        "TicketHeaderCell",
        parent=cell,
        fontName="Times-Bold",
        textColor=colors.white,
    )
    generated = timezone.localtime().strftime("%d %B %Y, %H:%M")
    story = [
        Paragraph("WeaveTech Networks, Inc.", heading),
        Paragraph(f"Circuit ticket export · {generated} · {tickets.count()} ticket(s)", subhead),
        Spacer(1, 4),
    ]
    data = [[Paragraph(label, header_cell) for label in labels]]
    for ticket in tickets:
        data.append([Paragraph(escape(_clean(str(value))).replace("\n", "<br/>") or "—", cell) for value in _row(ticket, keys)])
    width = landscape(A4)[0] - 24 * mm
    col_width = width / max(len(labels), 1)
    table = Table(data, colWidths=[col_width] * len(labels), repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F7F4EE")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#F3F6FA")]),
                ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#C5D0DC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor("#1F4E79"))
        canvas.rect(0, 0, landscape(A4)[0], 10 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Times-Roman", 8)
        canvas.drawString(12 * mm, 4 * mm, "Internal circuit tickets")
        canvas.drawRightString(landscape(A4)[0] - 12 * mm, 4 * mm, f"Page {doc.page}")
        canvas.restoreState()

    document.build(story, onFirstPage=_footer, onLaterPages=_footer)
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="circuit-tickets.pdf"'
    return response


@login_required
@require_POST
def ticket_export(request):
    require_model_permission(request, "view", CircuitTicket)
    tickets, _search, _status, _link = _ticket_queryset(request)
    keys, labels = _selected_fields(request)
    fmt = (request.POST.get("format") or "csv").strip().lower()
    if fmt == "pdf":
        return _pdf_response(tickets, keys, labels)
    if fmt in {"xls", "xlsx", "excel"}:
        return _xlsx_response(tickets, keys, labels)
    return _csv_response(tickets, keys, labels)
