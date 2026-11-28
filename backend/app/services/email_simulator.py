"""LOCAL DEVELOPMENT ONLY. No real email provider is configured, so nothing is ever emailed.
In development the reset link is printed to the server console (and kept in `outbox` for tests).
In production nothing is printed: a reset link would be a credential in the logs."""
import logging

from app.core.config import get_settings

log = logging.getLogger("securevault.email")
outbox: list[dict] = []


def send_reset_link(email: str, link: str) -> None:
    if get_settings().is_production:
        log.error("No email provider configured: password reset link was NOT delivered.")
        return
    outbox.append({"to": email, "link": link})
    log.warning("\n=== DEV EMAIL SIMULATION (no email was sent) ===\nTo: %s\nReset link: %s\n"
                "================================================", email, link)
