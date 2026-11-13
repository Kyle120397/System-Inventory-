import logging

from django.conf import settings
from django.core.mail import send_mail

from .models import Ticket

logger = logging.getLogger(__name__)


def _address(user):
    if user is None:
        return ""
    return (user.email or "").strip()


def ticket_recipients(ticket, *, include_requester=True, include_assignee=True, include_department=True):
    recipients = set()
    if include_requester:
        recipients.add(_address(ticket.requester))
    if include_assignee:
        recipients.add(_address(ticket.assignee))
    if include_department and ticket.department and ticket.department.email:
        recipients.add(ticket.department.email.strip())
    return sorted(address for address in recipients if address)


def send_ticket_mail(ticket, *, subject, body, recipients):
    if not ticket.notify_email or not recipients:
        return False
    try:
        send_mail(
            subject,
            body,
            settings.DEFAULT_FROM_EMAIL,
            recipients,
            fail_silently=False,
        )
        return True
    except OSError:
        logger.warning("Could not send ticket mail for %s", ticket.ticket_number, exc_info=True)
        return False


def notify_ticket_created(ticket: Ticket):
    recipients = ticket_recipients(
        ticket, include_requester=False, include_assignee=True, include_department=True
    )
    body = (
        f"A new ticket was created.\n\n"
        f"Ticket: {ticket.ticket_number}\n"
        f"Subject: {ticket.subject}\n"
        f"Requester: {ticket.requester}\n"
        f"Priority: {ticket.get_priority_display()}\n\n"
        f"{ticket.description}\n"
    )
    return send_ticket_mail(
        ticket,
        subject=f"[{ticket.ticket_number}] New ticket: {ticket.subject}",
        body=body,
        recipients=recipients,
    )


def notify_ticket_comment(comment):
    ticket = comment.ticket
    if not comment.notify_email:
        return False
    include_requester = comment.is_public
    recipients = ticket_recipients(
        ticket,
        include_requester=include_requester,
        include_assignee=True,
        include_department=not comment.is_public,
    )
    kind = "Reply" if comment.is_public else "Internal note"
    body = (
        f"{kind} on {ticket.ticket_number} by {comment.author}.\n\n"
        f"{comment.body}\n"
    )
    return send_ticket_mail(
        ticket,
        subject=f"[{ticket.ticket_number}] {kind}: {ticket.subject}",
        body=body,
        recipients=recipients,
    )


def notify_ticket_solved(ticket: Ticket):
    recipients = ticket_recipients(
        ticket, include_requester=True, include_assignee=True, include_department=False
    )
    body = (
        f"Ticket {ticket.ticket_number} was marked solved.\n\n"
        f"Subject: {ticket.subject}\n"
        f"Status: {ticket.get_status_display()}\n"
    )
    return send_ticket_mail(
        ticket,
        subject=f"[{ticket.ticket_number}] Solved: {ticket.subject}",
        body=body,
        recipients=recipients,
    )
