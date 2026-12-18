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


def _compute_agent_turn_durations(
    events: List[Any],
    run_start_ms: Optional[float] = None,
) -> Dict[tuple, int]:
    """Measure each agent turn from turn start (including model call time) to its last event."""
    turn_durations: Dict[tuple, int] = {}
    turn_start_ms: Optional[float] = run_start_ms
    loop_round = 0
    prev_author: Optional[str] = None
    active_key: Optional[tuple] = None
    active_first_ms: Optional[float] = None
    active_last_ms: Optional[float] = None

    def _flush_turn() -> None:
        nonlocal turn_start_ms, active_key, active_first_ms, active_last_ms
        if active_key is None or active_last_ms is None:
            return
        start_anchor = turn_start_ms if turn_start_ms is not None else active_first_ms
        if start_anchor is not None and active_last_ms >= start_anchor:
            turn_durations[active_key] = max(1, round(active_last_ms - start_anchor))
        turn_start_ms = active_last_ms
        active_key = None
        active_first_ms = None
        active_last_ms = None

    for ev in events or []:
        author = getattr(ev, "author", None)
        ts_ms = _parse_ts_ms(getattr(ev, "timestamp", None))
        if author == "user":
            _flush_turn()
            if ts_ms is not None:
                turn_start_ms = ts_ms
            prev_author = "user"
            continue
        if not author:
            continue

        if author != prev_author:
            _flush_turn()
            if author == "allocation_agent":
                loop_round += 1
            in_loop = author in ("allocation_agent", "review_agent")
            current_round = max(1, loop_round) if in_loop else None
            active_key = (author, current_round)
            active_first_ms = ts_ms
        prev_author = author

        if ts_ms is not None:
            if active_first_ms is None:
                active_first_ms = ts_ms
            active_last_ms = ts_ms

    _flush_turn()
    return turn_durations


def build_trace_from_events(
    events: List[Any],
    step_timings_ms: Optional[Dict[str, int]] = None,
    retries_used: int = 0,
    run_started_at: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    """Build a real, non-fabricated step-by-step trace from ADK Runner events.

    Each step captures:
        `step`, `agent`, `tool`, `arguments`, `observation` (truncated safely),
        `note`, `noteSource` (`model` | `system` | None), `status` (`done` | `failed` | `retried`),
        `duration_ms` (per-tool-call or synthesis turn), `agentDurationMs` (start of agent turn
        including model call time to its last event), `timestamp`, and `review_round`.
    """
    explicit_timings = dict(step_timings_ms or {})
    run_start_ms = _parse_ts_ms(run_started_at)
    event_turn_durations = _compute_agent_turn_durations(events, run_start_ms=run_start_ms)

    def _agent_turn_ms(agent_name: str, round_num: Optional[int]) -> int:
        if round_num is not None:
            round_key = f"{agent_name}:round:{round_num}"
            if round_key in explicit_timings:
                return int(explicit_timings[round_key])
        if agent_name in explicit_timings:
            return int(explicit_timings[agent_name])
        if (agent_name, round_num) in event_turn_durations:
            return int(event_turn_durations[(agent_name, round_num)])
        return 0

    trace: List[Dict[str, Any]] = []
    pending_calls: Dict[str, Dict[str, Any]] = {}
    pending_call_ts_ms: Dict[int, Optional[float]] = {}
    loop_round = 0
    prev_author: Optional[str] = None

    for ev in events or []:
        author = getattr(ev, "author", None)
        if not author or author == "user":
            if author == "user":
                prev_author = "user"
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
        clean_note = _truncate(note_text, MAX_NOTE_LEN)
        fn_calls = ev.get_function_calls() if hasattr(ev, "get_function_calls") else []
        fn_resps = ev.get_function_responses() if hasattr(ev, "get_function_responses") else []

        in_loop = author in ("allocation_agent", "review_agent")
        current_round = max(1, loop_round) if in_loop else None
        agent_ms = _agent_turn_ms(author, current_round)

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
                    "note": clean_note,
                    "noteSource": "model" if clean_note else None,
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
                            "note": clean_note,
                            "noteSource": "model" if clean_note else None,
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
                last_same["note"] = clean_note
                last_same["noteSource"] = "model"
            else:
                trace.append(
                    {
                        "step": len(trace) + 1,
                        "agent": author,
                        "tool": None,
                        "arguments": {},
                        "observation": "LLM synthesis step completed.",
                        "note": clean_note,
                        "noteSource": "model",
                        "status": "retried" if (retries_used > 0 and len(trace) == 0) else "done",
                        "duration_ms": agent_ms,
                        "agentDurationMs": agent_ms,
                        "timestamp": ts_iso,
                        "review_round": current_round,
                    }
                )

    return trace
