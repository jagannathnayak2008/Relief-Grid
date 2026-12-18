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


def _parse_ts_ms(ts_raw: Any) -> Optional[float]:
    """Parse ADK timestamp (Unix float/int seconds or ISO string) into milliseconds."""
    if isinstance(ts_raw, (int, float)):
        return float(ts_raw) * 1000.0
    if isinstance(ts_raw, str) and ts_raw:
        try:
            normalized = ts_raw.replace("Z", "+00:00")
            return datetime.fromisoformat(normalized).timestamp() * 1000.0
        except Exception:
            return None
    return None


def _compute_agent_totals_from_events(events: List[Any]) -> Dict[str, int]:
    """Derive total agent durations in milliseconds from sequential ADK event timestamps."""
    totals: Dict[str, float] = {}
    prev_ts_ms: Optional[float] = None
    first_ts_ms: Optional[float] = None
    for ev in events or []:
        author = getattr(ev, "author", None)
        ts_ms = _parse_ts_ms(getattr(ev, "timestamp", None))
        if ts_ms is not None and first_ts_ms is None:
            first_ts_ms = ts_ms
        if author and author != "user" and ts_ms is not None:
            if prev_ts_ms is not None and ts_ms >= prev_ts_ms:
                totals[author] = totals.get(author, 0.0) + (ts_ms - prev_ts_ms)
            prev_ts_ms = ts_ms
        elif ts_ms is not None and prev_ts_ms is None:
            prev_ts_ms = ts_ms
    return {k: max(1, round(v)) for k, v in totals.items() if v > 0}


def build_trace_from_events(
    events: List[Any],
    step_timings_ms: Optional[Dict[str, int]] = None,
    retries_used: int = 0,
) -> List[Dict[str, Any]]:
    """Build a real, non-fabricated step-by-step trace from ADK Runner events.

    Each step captures:
        `step`, `agent`, `tool`, `arguments`, `observation` (truncated safely),
        `note`, `status` (`done` | `failed` | `retried`), `duration_ms` (per-tool-call
        or synthesis turn), `agentDurationMs` (total agent execution time),
        `timestamp`, and `review_round`.
    """
    explicit_timings = dict(step_timings_ms or {})
    event_totals = _compute_agent_totals_from_events(events)

    def _agent_total_ms(agent_name: str) -> int:
        if agent_name in explicit_timings:
            return int(explicit_timings[agent_name])
        if agent_name in event_totals:
            return int(event_totals[agent_name])
        return 0

    trace: List[Dict[str, Any]] = []
    pending_calls: Dict[str, Dict[str, Any]] = {}
    pending_call_ts_ms: Dict[int, Optional[float]] = {}
    loop_round = 0
    prev_author: Optional[str] = None

    for ev in events or []:
        author = getattr(ev, "author", None)
        if not author or author == "user":
            continue

        if author == "allocation_agent" and prev_author != "allocation_agent":
            loop_round += 1
        prev_author = author

        ts_raw = getattr(ev, "timestamp", None)
        ts_ms = _parse_ts_ms(ts_raw)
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
        current_round = max(1, loop_round) if in_loop else None
        agent_ms = _agent_total_ms(author)

        if fn_calls:
            for fc in fn_calls:
                fc_id = getattr(fc, "id", None) or f"{author}:{getattr(fc, 'name', 'tool')}:{len(trace)}"
                fc_name = getattr(fc, "name", "unknown_tool")
                fc_args = dict(getattr(fc, "args", {}) or {})

                entry = {
                    "step": len(trace) + 1,
                    "agent": author,
                    "tool": fc_name,
                    "arguments": fc_args,
                    "observation": "",
                    "note": _truncate(note_text, MAX_NOTE_LEN),
                    "status": "retried" if (retries_used > 0 and len(trace) == 0) else "done",
                    "duration_ms": 0,
                    "agentDurationMs": agent_ms,
                    "timestamp": ts_iso,
                    "review_round": current_round,
                }
                trace.append(entry)
                pending_calls[fc_id] = entry
                pending_call_ts_ms[id(entry)] = ts_ms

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
                    target = next(
                        (item for item in reversed(trace) if item["agent"] == author and item["tool"] == fr_name and not item["observation"]),
                        None,
                    )
                if target is not None:
                    target["observation"] = obs_str
                    call_ts = pending_call_ts_ms.get(id(target))
                    if call_ts is not None and ts_ms is not None and ts_ms >= call_ts:
                        target["duration_ms"] = max(1, round(ts_ms - call_ts))
                    if isinstance(fr_resp, dict) and fr_resp.get("error") and fr_resp.get("available") is not False:
                        target["status"] = "failed"
                else:
                    trace.append(
                        {
                            "step": len(trace) + 1,
                            "agent": author,
                            "tool": fr_name,
                            "arguments": {},
                            "observation": obs_str,
                            "note": _truncate(note_text, MAX_NOTE_LEN),
                            "status": "done",
                            "duration_ms": 1,
                            "agentDurationMs": agent_ms,
                            "timestamp": ts_iso,
                            "review_round": current_round,
                        }
                    )

        if not fn_calls and not fn_resps and note_text:
            last_same = next(
                (item for item in reversed(trace) if item["agent"] == author and item.get("review_round") == current_round),
                None,
            )
            if last_same and not last_same["note"]:
                last_same["note"] = _truncate(note_text, MAX_NOTE_LEN)
            else:
                trace.append(
                    {
                        "step": len(trace) + 1,
                        "agent": author,
                        "tool": None,
                        "arguments": {},
                        "observation": "LLM synthesis step completed.",
                        "note": _truncate(note_text, MAX_NOTE_LEN),
                        "status": "retried" if (retries_used > 0 and len(trace) == 0) else "done",
                        "duration_ms": agent_ms,
                        "agentDurationMs": agent_ms,
                        "timestamp": ts_iso,
                        "review_round": current_round,
                    }
                )

    return trace
