"""Helpers to turn provider HTTP error bodies into short, safe messages (never includes keys or prompts)."""
import httpx


def api_message(r: httpx.Response, secrets: tuple[str, ...] = ()) -> str:
    msg = ""
    try:
        j = r.json()
        e = j.get("error", j) if isinstance(j, dict) else {}
        msg = e.get("message", "") if isinstance(e, dict) else str(e)
        if isinstance(e, dict) and e.get("metadata", {}).get("raw"):
            msg += f" | {str(e['metadata']['raw'])[:120]}"
    except Exception:
        msg = (r.text or "")[:150]
    for sec in secrets:
        if sec:
            msg = msg.replace(sec, "***")
    return " ".join(msg.split())[:220]
