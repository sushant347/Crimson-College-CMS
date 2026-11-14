"""
SMTP notification service.

Design
------
**Never block the request.** Every call site dispatches through FastAPI
``BackgroundTasks``, so the HTTP response is already on its way before the
socket to the mail server is opened. A dead or slow SMTP host therefore delays
nothing the user can see.

**Never fail the request.** ``send_email`` returns a bool and swallows transport
errors into a log line. A student's complaint must not fail to save because the
mail relay is down — the database write is the operation that matters, the email
is a courtesy.

**Never send in development.** With ``EMAIL_ENABLED=False`` (the default) the
function logs what it *would* have sent and returns ``False``. Tests and local
runs therefore never attempt real delivery and never need a mock.

Every message is sent as ``multipart/alternative`` carrying both a plain-text
part and an HTML part, so text-only clients get a readable message rather than
a wall of markup, and the plain-text body is the authoritative content.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from typing import Optional, Sequence

from app.core.config import settings

logger = logging.getLogger("campus-hub.email")

# Flat crimson/white HTML shell — matching the UI, and with no gradients or
# shadows, which most mail clients strip anyway.
_HTML_SHELL = """\
<div style="font-family:Arial,Helvetica,sans-serif;color:#1A1A1A;max-width:600px;
            border:1px solid #E2E2E2;">
  <div style="background:#C8102E;color:#FFFFFF;padding:16px 20px;">
    <div style="font-size:18px;font-weight:bold;">Campus Service Hub</div>
    <div style="font-size:12px;">Crimson College of Technology</div>
  </div>
  <div style="padding:20px;background:#FFFFFF;">
    <h2 style="margin:0 0 12px;font-size:16px;color:#C8102E;">{heading}</h2>
    <div style="font-size:14px;line-height:1.6;">{body}</div>
  </div>
  <div style="padding:12px 20px;border-top:1px solid #E2E2E2;font-size:11px;color:#6B6B6B;">
    This is an automated message. Please do not reply.
  </div>
</div>
"""

_TEXT_SHELL = """\
CAMPUS SERVICE HUB
Crimson College of Technology
{rule}

{heading}

{body}

{rule}
This is an automated message. Please do not reply.
"""


# ═════════════════════════════════════════════════════════════════════════════
#  CORE SEND
# ═════════════════════════════════════════════════════════════════════════════
def send_email(
    to: str | Sequence[str],
    subject: str,
    body_text: str,
    body_html: Optional[str] = None,
) -> bool:
    """
    Send one message. Returns True on success, False on any failure.

    Args:
        to: a single address or a list of them.
        subject: the subject line.
        body_text: the plain-text body — always required, and authoritative.
        body_html: optional HTML alternative.

    This function is safe to call from a background task: it raises nothing.
    """
    recipients = [to] if isinstance(to, str) else list(to)
    recipients = [address for address in recipients if address]
    if not recipients:
        logger.warning("send_email called with no recipients (subject=%r)", subject)
        return False

    if not settings.EMAIL_ENABLED:
        logger.info(
            "[email disabled] would send %r to %s\n%s",
            subject, ", ".join(recipients), body_text,
        )
        return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM
    message["To"] = ", ".join(recipients)
    message.set_content(body_text)                       # text/plain part
    if body_html:
        message.add_alternative(body_html, subtype="html")   # text/html part

    try:
        context = ssl.create_default_context()
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
            server.ehlo()
            server.starttls(context=context)             # never send credentials plaintext
            server.ehlo()
            if settings.SMTP_USER:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(message)
        logger.info("Sent %r to %s", subject, ", ".join(recipients))
        return True
    except Exception as exc:  # pragma: no cover — depends on a live mail server
        # Deliberately broad: a failed notification must never propagate into
        # the request that triggered it.
        logger.warning("Email %r to %s failed: %s", subject, ", ".join(recipients), exc)
        return False


def send_templated(
    to: str | Sequence[str], subject: str, heading: str, body_lines: Sequence[str]
) -> bool:
    """
    Send a message using the shared shell, from plain lines of text.

    The plain-text and HTML parts are generated from the same source lines, so
    the two can never drift out of step.

    Several call sites splice user-supplied text into ``body_lines`` — a
    complaint title, a resolution note, an event title — so every line is
    HTML-escaped before it goes into ``_HTML_SHELL``. Without this, a title
    like ``<img src=x onerror=alert(1)>`` would render as live markup in any
    mail client that shows the HTML part. The plain-text part is built from
    the raw lines, since that one is never parsed as markup.
    """
    text_body = "\n".join(body_lines)
    html_body = "<br>".join(escape(line) if line else "<br>" for line in body_lines)
    return send_email(
        to,
        subject,
        body_text=_TEXT_SHELL.format(heading=heading, body=text_body, rule="-" * 46),
        body_html=_HTML_SHELL.format(heading=escape(heading), body=html_body),
    )


# ═════════════════════════════════════════════════════════════════════════════
#  NOTIFICATIONS
#  Each is a thin wrapper so call sites read as intent, and the wording of a
#  given notification lives in exactly one place.
# ═════════════════════════════════════════════════════════════════════════════
def notify_complaint_filed(to: str, complaint_id: int, token: str) -> bool:
    """Acknowledge a newly filed complaint and hand over the tracking token."""
    return send_templated(
        to,
        f"Complaint #{complaint_id} received",
        "Your complaint has been registered",
        [
            f"Your complaint has been recorded with reference #{complaint_id}.",
            "",
            f"Tracking token: {token}",
            "",
            "Keep the QR receipt from your dashboard — you will need it to track "
            "progress at the administration desk.",
        ],
    )


def notify_complaint_resolved(
    to: str,
    complaint_id: int,
    title: str,
    resolution_note: Optional[str] = None,
    handler: Optional[str] = None,
) -> bool:
    """
    Tell a student their complaint has been resolved.

    This is the notification the specification calls for: it fires only on the
    transition *into* Resolved, not on every status change, so the student is not
    emailed twice for one closure.
    """
    lines = [
        f"Your complaint #{complaint_id} has been resolved.",
        "",
        f"Subject: {title}",
    ]
    if resolution_note:
        lines += ["", f"Resolution: {resolution_note}"]
    if handler:
        lines += ["", f"Handled by: {handler}"]
    lines += [
        "",
        "If the issue persists, please file a new complaint referencing this one.",
    ]
    return send_templated(
        to, f"Complaint #{complaint_id} resolved", "Complaint resolved", lines
    )


def notify_complaint_status(
    to: str, complaint_id: int, new_status: str, note: Optional[str] = None
) -> bool:
    """Generic status-change notice, used for transitions other than Resolved."""
    lines = [f"Complaint #{complaint_id} is now {new_status}."]
    if note:
        lines += ["", f"Note: {note}"]
    return send_templated(
        to,
        f"Complaint #{complaint_id} is now {new_status}",
        "Complaint status updated",
        lines,
    )


def notify_event_registration(
    to: str,
    event_title: str,
    qr_token: str,
    event_date: Optional[str] = None,
    venue: Optional[str] = None,
    seat_no: Optional[int] = None,
) -> bool:
    """
    Confirm an event registration, including the **raw QR token string**.

    The token is sent as text on purpose: it is the fallback when the attendee
    cannot open the app at the gate. Staff can key it into the scanner by hand,
    so a flat battery does not cost someone their seat.
    """
    lines = [f"You are confirmed for {event_title}."]
    if event_date:
        lines.append(f"When: {event_date}")
    if venue:
        lines.append(f"Where: {venue}")
    if seat_no is not None:
        lines.append(f"Seat: {seat_no}")
    lines += [
        "",
        "Check-in token:",
        qr_token,
        "",
        "Present the QR code from your dashboard at the venue. If you cannot open "
        "the app, read out the token above and the organizer can enter it manually.",
        "",
        "This ticket admits one person and can be used only once.",
    ]
    return send_templated(
        to, f"Registered: {event_title}", "Event registration confirmed", lines
    )


def notify_password_reset(to: str, reset_link: str, minutes_valid: int) -> bool:
    """
    Send a reset link.

    The link is the only copy of the token in existence — the server stores a
    digest and cannot reproduce it. If this email does not arrive, the user must
    request a new one; there is no recovery path, and that is the point.
    """
    return send_templated(
        to,
        "Reset your Campus Service Hub password",
        "Password reset requested",
        [
            "Someone asked to reset the password on this account.",
            "",
            "Open the link below to choose a new one:",
            reset_link,
            "",
            f"The link works once and expires in {minutes_valid} minutes.",
            "",
            "If this was not you, no action is needed — the link cannot be used "
            "without access to this mailbox, and your current password still works.",
        ],
    )


def notify_password_changed(to: str, when: str) -> bool:
    """
    Tell a user their password changed.

    Sent *after* the change, not before: if the account has been taken over,
    this is the message that tells the real owner something happened.
    """
    return send_templated(
        to,
        "Your Campus Service Hub password was changed",
        "Password changed",
        [
            f"The password on this account was changed on {when}.",
            "",
            "Every other signed-in device has been signed out.",
            "",
            "If this was not you, contact the campus administrator immediately — "
            "someone else may have had access to your account.",
        ],
    )


def notify_low_attendance(to: str, subject_name: str, percentage: float) -> bool:
    """Warn a student who has dropped below the attendance threshold."""
    return send_templated(
        to,
        f"Low attendance warning — {subject_name}",
        "Attendance below threshold",
        [
            f"Your attendance in {subject_name} is {percentage:.1f}%, which is "
            f"below the required {settings.ATTENDANCE_THRESHOLD}%.",
            "",
            "Students below the threshold may not be permitted to sit the "
            "semester examination. Please speak to your subject teacher.",
        ],
    )


def notify_lost_found_match(
    to: str, item_title: str, match_title: str, match_location: Optional[str] = None
) -> bool:
    """Tell a reporter that a plausible counterpart listing has appeared."""
    lines = [
        f"A possible match has been posted for your report: {item_title}",
        "",
        f"Matching listing: {match_title}",
    ]
    if match_location:
        lines.append(f"Location: {match_location}")
    lines += ["", "Open Lost & Found in the app to review and contact the reporter."]
    return send_templated(
        to, f"Possible match for '{item_title}'", "Lost & Found match", lines
    )
