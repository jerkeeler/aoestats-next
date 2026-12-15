"""Discord webhook notifications. Never log the URL or an HTTP exception."""

import logging
import os
import re

import httpx

LOG = logging.getLogger(__name__)


def send(content, message_id=None):
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not re.fullmatch(r"https://discord\.com/api/webhooks/\d+/[\w.-]+", webhook):
        raise RuntimeError("Missing or invalid DISCORD_WEBHOOK_URL")
    # Celery configures root-level INFO logging. HTTPX normally includes the URL.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    url = f"{webhook}/messages/{message_id}" if message_id else webhook
    try:
        response = httpx.request(
            "PATCH" if message_id else "POST",
            url,
            params={"wait": "true"},
            timeout=8,
            json={"content": content, "allowed_mentions": {"parse": []}},
        )
        if message_id and response.status_code == 404:
            return message_id
        if response.status_code != 200:
            raise RuntimeError(f"Discord returned HTTP {response.status_code}")
        result = response.json()
        if not str(result["id"]).isdigit() or result["content"] != content:
            raise ValueError
        return str(result["id"])
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        raise RuntimeError("Could not confirm Discord webhook delivery") from None


def alert_text(row):
    mod = row["gamemod_id"]
    title = {
        "pending": "Potential new AoE II patch",
        "approved": "AoE II patch approved",
        "published": f"AoE II patch {row['number']} published",
        "dismissed": "AoE II patch candidate dismissed",
        "conflict": "AoE II patch needs review",
    }[row["status"]]
    text = (
        f"**{title}**\nGame mod ID `{mod}` · Ranked match `{row['match_id']}`"
        f"\nFirst seen {row['first_seen']:%Y-%m-%d %H:%M UTC}"
    )
    if row["app_binary_checksum"] is not None:
        text += f"\nBinary checksum `{row['app_binary_checksum']}` · Data checksum `{row['data_checksum']}`"
    if row["status"] in ("pending", "conflict"):
        origin = os.getenv("SITE_ORIGIN", "https://aoestats.io").rstrip("/")
        text += f"\n[Review patch](<{origin}/admin/patches#candidate-{mod}>)"
    return text


def deliver(db):
    if not os.getenv("DISCORD_WEBHOOK_URL"):
        return
    with db.begin() as c:
        row = (
            c.exec_driver_sql("""
            select * from patch_review where match_id is not null
              and discord_status is distinct from status
              and (status='pending' or discord_message_id is not null)
            order by id limit 1 for update skip locked
        """)
            .mappings()
            .first()
        )
        if row:
            try:
                message = send(alert_text(row), row["discord_message_id"])
            except RuntimeError as exc:
                LOG.warning("Patch alert failed, will retry: %s", exc)
                return
            c.exec_driver_sql(
                """
                update patch_review set discord_message_id=%s, discord_status=status where id=%s
            """,
                (message, row["id"]),
            )


if __name__ == "__main__":
    print(
        "Verified Discord test message",
        send(
            "**aoestats · Webhook test**\nPatch notifications are connected. This is a test, no patch was detected or published."
        ),
    )
