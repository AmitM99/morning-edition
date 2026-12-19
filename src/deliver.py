"""Get the edition onto the morning screen. Pick ONE method tomorrow (docs/PLAN.md)."""
import os
import shutil
from pathlib import Path


def to_folder(files: dict, target: str) -> None:
    """Copy to a synced folder (Dropbox/Drive/iCloud) or a web server root."""
    dst = Path(target).expanduser()
    dst.mkdir(parents=True, exist_ok=True)
    for f in files.values():
        shutil.copy(f, dst / f.name)
    # stable name so a bookmark / Kindle always opens "today"
    if "html" in files:
        shutil.copy(files["html"], dst / "today.html")


def to_telegram(files: dict) -> None:
    """Send PDF via a Telegram bot. Needs TELEGRAM_TOKEN + TELEGRAM_CHAT_ID."""
    raise NotImplementedError("decide tomorrow")


def to_kindle_email(files: dict) -> None:
    """Send-to-Kindle by email. Works on any Kindle, no jailbreak.
    Needs: SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS (e.g. Gmail app password), KINDLE_EMAIL.
    SMTP_USER must be on Amazon's 'Approved Personal Document E-mail List'."""
    import smtplib
    from email.message import EmailMessage
    pdf = files["pdf"]
    msg = EmailMessage()
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = os.environ["KINDLE_EMAIL"]
    msg["Subject"] = ""                      # empty: keep PDF layout (no "convert")
    msg.set_content("Morning edition")
    title = os.getenv("KINDLE_TITLE", "Mered Tribune")
    msg.add_attachment(pdf.read_bytes(), maintype="application", subtype="pdf",
                       filename=f"{title} {pdf.parent.name}.pdf")
    with smtplib.SMTP(os.getenv("SMTP_HOST", "smtp.gmail.com"), int(os.getenv("SMTP_PORT", "587"))) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        s.send_message(msg)
    print(f"[deliver] sent {pdf.name} to Kindle")


def deliver(files: dict) -> None:
    method = os.getenv("DELIVERY", "none")
    if method == "folder":
        to_folder(files, os.environ["DELIVERY_PATH"])
    elif method == "kindle_email":
        to_kindle_email(files)
    elif method == "telegram":
        to_telegram(files)
    else:
        print("[deliver] DELIVERY not set, files stay in editions/")
