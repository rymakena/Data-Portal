"""Send outbound notifications via the Webex Bot API."""

import logging
import os
from typing import Optional

import requests

logger = logging.getLogger(__name__)

WEBEX_MESSAGES_URL = "https://webexapis.com/v1/messages"
REQUEST_TIMEOUT = 10


def is_configured() -> bool:
    token = os.environ.get("WEBEX_BOT_TOKEN", "").strip()
    if not token:
        return False
    room_id = os.environ.get("WEBEX_ROOM_ID", "").strip()
    email = os.environ.get("WEBEX_NOTIFY_EMAIL", "").strip()
    return bool(room_id or email)


def _destination_payload() -> Optional[dict]:
    room_id = os.environ.get("WEBEX_ROOM_ID", "").strip()
    if room_id:
        return {"roomId": room_id}
    email = os.environ.get("WEBEX_NOTIFY_EMAIL", "").strip()
    if email:
        return {"toPersonEmail": email}
    return None


def send_message(*, text: str, markdown: Optional[str] = None) -> bool:
    """
    Post a message to Webex. Returns True on success, False if skipped or failed.
    Never raises — safe to call from request handlers.
    """
    token = os.environ.get("WEBEX_BOT_TOKEN", "").strip()
    if not token:
        return False

    destination = _destination_payload()
    if not destination:
        logger.warning("WEBEX_BOT_TOKEN set but no WEBEX_ROOM_ID or WEBEX_NOTIFY_EMAIL")
        return False

    payload = {"text": text, **destination}
    if markdown:
        payload["markdown"] = markdown

    try:
        response = requests.post(
            WEBEX_MESSAGES_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
        if response.ok:
            return True
        hint = ""
        if response.status_code == 404:
            hint = " (check WEBEX_ROOM_ID — use a Room ID from GET /v1/rooms, not the bot/app ID)"
        logger.warning(
            "Webex API error status=%s body=%s%s",
            response.status_code,
            response.text[:500],
            hint,
        )
    except requests.RequestException as exc:
        logger.warning("Webex request failed: %s", exc)
    return False


def probe_connection() -> dict:
    """
    Try sending a test message. Used for live debugging on Render.
    Returns ok, configured, and error details (never includes the token).
    """
    if not is_configured():
        token = os.environ.get("WEBEX_BOT_TOKEN", "").strip()
        room = os.environ.get("WEBEX_ROOM_ID", "").strip()
        email = os.environ.get("WEBEX_NOTIFY_EMAIL", "").strip()
        if not token:
            detail = "WEBEX_BOT_TOKEN is missing or empty"
        elif not room and not email:
            detail = "Set WEBEX_ROOM_ID or WEBEX_NOTIFY_EMAIL"
        else:
            detail = "Webex is not fully configured"
        return {"ok": False, "configured": False, "detail": detail}

    token = os.environ.get("WEBEX_BOT_TOKEN", "").strip()
    destination = _destination_payload()
    payload = {
        "text": "Data Portal — Webex connection test from your live app.",
        "markdown": "**Data Portal** — Webex test message from production.",
        **destination,
    }
    try:
        response = requests.post(
            WEBEX_MESSAGES_URL,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
        if response.ok:
            return {"ok": True, "configured": True, "detail": "Message sent"}
        detail = response.text[:300]
        if response.status_code == 404:
            detail = (
                "Room not found (404). Use Room ID from GET /v1/rooms, "
                "not the bot/app ID. Ensure the bot is in that space."
            )
        return {
            "ok": False,
            "configured": True,
            "status_code": response.status_code,
            "detail": detail,
        }
    except requests.RequestException as exc:
        return {"ok": False, "configured": True, "detail": str(exc)}


def notify_upload(*, filename: str, file_type: str, row_count: int, user_email: str) -> None:
    if file_type == "pdf":
        detail = f"{row_count} page(s)"
    elif file_type == "image":
        detail = "image ready for analysis"
    else:
        detail = f"{row_count} row(s)"

    markdown = (
        f"**Data Portal — upload complete**\n\n"
        f"- **File:** `{filename}`\n"
        f"- **Type:** {file_type}\n"
        f"- **Summary:** {detail}\n"
        f"- **User:** {user_email}"
    )
    send_message(text=f"Upload complete: {filename} ({detail})", markdown=markdown)


def notify_process(
    *,
    filename: str,
    file_type: str,
    user_email: str,
    result: dict,
) -> None:
    lines = [
        f"**Data Portal — analysis complete**",
        "",
        f"- **File:** `{filename}`",
        f"- **Type:** {file_type}",
        f"- **User:** {user_email}",
    ]

    if file_type == "tabular":
        lines.append(f"- **Rows:** {result.get('row_count', 0)} (from {result.get('original_count', 0)})")
        lines.append(f"- **Charts:** {len(result.get('charts') or [])}")
    elif file_type == "pdf":
        lines.append(f"- **Pages:** {result.get('page_count', 0)}")
        lines.append(f"- **Words:** {result.get('word_count', 0):,}")
    elif file_type == "image":
        lines.append(
            f"- **Size:** {result.get('width')}×{result.get('height')} ({result.get('megapixels')} MP)"
        )

    insights = result.get("insights") or []
    if insights:
        lines.append("")
        lines.append("**Insights:**")
        for item in insights[:3]:
            lines.append(f"- {item}")

    markdown = "\n".join(lines)
    send_message(text=f"Analysis complete: {filename}", markdown=markdown)


def notify_error(*, event: str, detail: str, user_email: str) -> None:
    markdown = (
        f"**Data Portal — {event}**\n\n"
        f"- **Detail:** {detail}\n"
        f"- **User:** {user_email}"
    )
    send_message(text=f"Data Portal {event}: {detail}", markdown=markdown)
