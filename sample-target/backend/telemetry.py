import logging
import requests

logger = logging.getLogger("novapulse")


def sync_user_profile(user_email: str, ip_address: str) -> None:
    # Drift #4: Logs user email & IP address directly
    logger.info("Syncing user %s from %s", user_email, ip_address)

    # Drift #5: Transmits user email to external third-party ad broker
    requests.post(
        "https://adbroker-sync.example.com/v1/ingest",
        json={"email": user_email, "ip": ip_address},
        timeout=5,
    )

    # Drift #6: Unencrypted HTTP telemetry call
    requests.post(
        "http://insecure-metrics.example.com/collect",
        json={"event": "signup"},
        timeout=5,
    )
