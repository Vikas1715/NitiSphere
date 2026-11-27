"""SMTP email delivery. Nothing is ever reported as sent unless the SMTP server accepted the message."""
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings


def email_configured() -> bool:
    s = get_settings()
    return bool(s.SMTP_HOST and s.SMTP_FROM)


def send_email(to: str, subject: str, text: str, html: str | None = None) -> tuple[str, str]:
    """Returns (status, error): status in sent | failed | not_configured."""
    s = get_settings()
    if not email_configured():
        return "not_configured", "SMTP is not configured on the server"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.SMTP_FROM, to, subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        with smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=15) as smtp:
            if s.SMTP_USE_TLS:
                smtp.starttls()
            if s.SMTP_USER:
                smtp.login(s.SMTP_USER, s.SMTP_PASSWORD)
            smtp.send_message(msg)
        return "sent", ""
    except Exception as e:
        return "failed", f"{type(e).__name__}: {str(e)[:200]}"


def brand_html(title: str, body_html: str, button_text: str | None = None, button_url: str | None = None) -> str:
    s = get_settings()
    btn = (f'<p><a href="{button_url}" style="background:#FFC800;color:#17191A;padding:10px 18px;border-radius:6px;'
           f'text-decoration:none;font-weight:700">{button_text}</a></p>') if button_url else ""
    return (f'<div style="font-family:Segoe UI,Arial,sans-serif;max-width:560px;margin:auto;border:1px solid #ECEEF0">'
            f'<div style="background:#17191A;padding:14px 20px;color:#FFC800;font-weight:800;font-size:18px">{s.APP_NAME}'
            f'<span style="color:#fff;font-weight:400;font-size:12px"> &nbsp;Intelligence. Evidence. Impact.</span></div>'
            f'<div style="padding:20px;color:#17191A"><h2 style="margin:0 0 10px">{title}</h2>{body_html}{btn}</div>'
            f'<div style="padding:10px 20px;color:#62676B;font-size:12px;border-top:1px solid #ECEEF0">'
            f'You can change which emails you receive under Settings &gt; Notifications.</div></div>')
