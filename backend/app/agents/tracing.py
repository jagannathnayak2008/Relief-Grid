"""Real execution trace builder from Google ADK runner events."""

import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

MAX_OBS_LEN = 400
MAX_NOTE_LEN = 400


def _truncate(value: str, limit: int = MAX_OBS_LEN) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _extract_text(content: Any) -> str:
    parts = getattr(content, "parts", None) if content else None
    if not parts:
        return ""
    out: List[str] = []
    for p in parts:
        t = getattr(p, "text", None)
        if t:
            out.append(t.strip())
    return "\n".join(out).strip()


def build_trace_from_events(
    events: List[Any],
    step_timings_ms: Optional[Dict[str, int]] = None,
    retries_used: int = 0,
) -> List[Dict[str, Any]]:
    """Build a real, non-fabricated step-by-step trace from ADK Runner events.

    Each step captures:
        `step`, `agent`, `tool`, `arguments`, `observation` (truncated safely),
        `note`, `status` (`done` | `failed` | `retried`), `duration_ms`,
        `timestamp`, and `review_round`.
    """
    timings = step_timings_ms or {}
    trace: List[Dict[str, Any]] = []
    author_rounds: Dict[str, int] = {}
    pending_calls: Dict[str, Dict[str, Any]] = {}

    for ev in events or []:
        author = getattr(ev, "author", None)
        if not author or author == "user":
            continue

        ts_raw = getattr(ev, "timestamp", None)
        if isinstance(ts_raw, (int, float)):
            ts_iso = datetime.fromtimestamp(ts_raw, tz=timezone.utc).isoformat()
        elif isinstance(ts_raw, str) and ts_raw:
            ts_iso = ts_raw
        else:
            ts_iso = datetime.now(timezone.utc).isoformat()

        note_text = _extract_text(getattr(ev, "content", None))
        fn_calls = ev.get_function_calls() if hasattr(ev, "get_function_calls") else []
        fn_resps = ev.get_function_responses() if hasattr(ev, "get_function_responses") else []

        in_loop = author in ("allocation_agent", "review_agent")
        if fn_calls:
            for fc in fn_calls:
                fc_id = getattr(fc, "id", None) or f"{author}:{getattr(fc, 'name', 'tool')}:{len(trace)}"
                fc_name = getattr(fc, "name", "unknown_tool")
                fc_args = dict(getattr(fc, "args", {}) or {})
                author_rounds[author] = author_rounds.get(author, 0) + (1 if fc_name in ("allocate_relief_resources", "verify_relief_plan") else 0)
                r_num = max(1, author_rounds.get(author, 1)) if in_loop else None

                entry = {
                    "step": len(trace) + 1,
                    "agent": author,
                    "tool": fc_name,
                    "arguments": fc_args,
                    "observation": "",
                    "note": _truncate(note_text, MAX_NOTE_LEN),
                    "status": "retried" if (retries_used > 0 and len(trace) == 0) else "done",
                    "duration_ms": timings.get(f"{author}:{fc_name}:{r_num or 1}", timings.get(author, 0)),
                    "timestamp": ts_iso,
                    "review_round": r_num,
                }
                trace.append(entry)
                pending_calls[fc_id] = entry

        if fn_resps:
            for fr in fn_resps:
                fr_id = getattr(fr, "id", None)
                fr_name = getattr(fr, "name", "unknown_tool")
                fr_resp = getattr(fr, "response", {})
                obs_str = _truncate(
                    json.dumps(fr_resp, default=str) if isinstance(fr_resp, (dict, list)) else str(fr_resp),
                    MAX_OBS_LEN,
                )
                target = pending_calls.get(fr_id)
                if target is None:
                    # Match most recent trace item with same agent & tool
                    target = next(
                        (item for item in reversed(trace) if item["agent"] == author and item["tool"] == fr_name and not item["observation"]),
                        None,
                    )
                if target is not None:
                    target["observation"] = obs_str
                    if isinstance(fr_resp, dict) and fr_resp.get("error") and fr_resp.get("available") is not False:
                        target["status"] = "failed"
                else:
                    r_num = max(1, author_rounds.get(author, 1)) if in_loop else None
                    trace.append(
                        {
                            "step": len(trace) + 1,
                            "agent": author,
                            "tool": fr_name,
                            "arguments": {},
                            "observation": obs_str,
                            "note": _truncate(note_text, MAX_NOTE_LEN),
                            "status": "done",
                            "duration_ms": timings.get(author, 0),
                            "timestamp": ts_iso,
                            "review_round": r_num,
                        }
                    )

        if not fn_calls and not fn_resps and note_text:
            # Attach final reasoning note to the last step of this agent, or record reasoning step
            last_same = next((item for item in reversed(trace) if item["agent"] == author), None)
            if last_same and not last_same["note"]:
                last_same["note"] = _truncate(note_text, MAX_NOTE_LEN)
            else:
                r_num = max(1, author_rounds.get(author, 1)) if in_loop else None
                trace.append(
                    {
                        "step": len(trace) + 1,
                        "agent": author,
                        "tool": None,
                        "arguments": {},
                        "observation": "LLM synthesis step completed.",
                        "note": _truncate(note_text, MAX_NOTE_LEN),
                        "status": "retried" if (retries_used > 0 and len(trace) == 0) else "done",
                        "duration_ms": timings.get(author, 0),
                        "timestamp": ts_iso,
                        "review_round": r_num,
                    }
                )

    return trace
