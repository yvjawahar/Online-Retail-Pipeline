from email.message import EmailMessage
import os
import smtplib


def send_alert_email(subject: str, body: str) -> None:
  smtp_host = os.getenv("SMTP_HOST")
  smtp_port = int(os.getenv("SMTP_PORT", "587"))
  smtp_user = os.getenv("SMTP_USER")
  smtp_password = os.getenv("SMTP_PASSWORD")
  alert_from = os.getenv("ALERT_FROM", smtp_user or "")
  alert_to = os.getenv("ALERT_TO")

  if not all([smtp_host, alert_from, alert_to]):
    print(
        "[ALERT SKIPPED - SMTP not configured]"
        f" Subject: {subject} | Body: {body}"
    )
    return

  msg = EmailMessage()
  msg["Subject"] = subject
  msg["From"] = alert_from
  msg["To"] = alert_to
  msg.set_content(body)

  with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
    server.starttls()
    if smtp_user and smtp_password:
      server.login(smtp_user, smtp_password)
    server.send_message(msg)
