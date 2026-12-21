"""Future AGI tracing, built from the local trace (no new hooks in the pipeline).

`FiTracer` is a `Tracer` that also keeps a copy of each TraceEvent per incident. After `Pipeline.process(iid)` the
caller runs `flush(iid, record)`, which exports one OpenTelemetry trace for the incident: a root AGENT span `incident`
and one child span per event (SIE calls and local steps), with the event's own start and end times.

Rules:
- Optional. `setup_fi_tracing()` returns None unless FI_API_KEY and FI_SECRET_KEY are both set; callers then use the
  plain Tracer, so behaviour without keys is unchanged.
- Fail open. Any error in buffering, span creation or export is logged at warning level and swallowed. Export goes
  through the SDK's batch processor, so a decision never waits on the network.
- Masked text only. Event summaries are already masked and clipped by Tracer; every string attribute is masked again
  here (app.ingest.redact.mask plus two stricter outbound-only patterns) before it leaves the process.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections import OrderedDict
from datetime import UTC, datetime, timedelta
from typing import Any

from app.agent.trace import Tracer
from app.contracts.schemas import TraceEvent
from app.ingest.redact import mask
from app.obs.fi_settings import FiSettings

log = logging.getLogger("gaadidesk.fi_trace")

MAX_INCIDENTS = 500  # incidents buffered at once; the oldest is dropped beyond this
MAX_EVENTS = 2000  # events kept per incident

# Outbound-only extras (applied after mask): a bare 12-digit number in 4-4-4 groups (mask() needs a valid Verhoeff
# checksum or an "Aadhaar" keyword; incident ids like I-20261207-0001 do not match) and a mobile written with a space or dash inside the 10 digits (mask() needs the
# 10 digits contiguous). Over-masking a trace attribute is harmless; plates and DP ids contain letters and stay.
_AADHAAR_LIKE = re.compile(r"(?<![\dA-Za-z-])\d{4}([ -]?)\d{4}\1\d{4}(?![\dA-Za-z-])")  # same separator twice
_SPACED_MOBILE = re.compile(r"(?<![\dA-Za-z])(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]\d{5}(?!\d)")


def scrub(value: Any) -> str:
    s = mask(str(value or ""))
    s = _AADHAAR_LIKE.sub(lambda m: "XXXX XXXX " + re.sub(r"\D", "", m.group(0))[-4:], s)
    return _SPACED_MOBILE.sub(lambda m: "+91 XXXXXXXX" + re.sub(r"\D", "", m.group(0))[-2:], s)


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _ns(dt: datetime) -> int:
    """Exact epoch nanoseconds (float timestamp() loses the last digits)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return (dt - _EPOCH) // timedelta(microseconds=1) * 1000


def span_kind(ev: TraceEvent) -> str:
    """FiSpanKindValues member name for one event (step first, then method, then provider)."""
    step, method, provider = ev.step or "", (ev.method or "").lower(), ev.provider
    if step.startswith("llm."):
        return "LLM"
    if step.startswith("guard"):
        return "GUARDRAIL"
    if step.startswith("sie.encode") or method == "encode":
        return "EMBEDDING"
    if step.startswith("sie.score") or method in ("score", "rerank"):
        return "RERANKER"
    if step.startswith(("retriev", "sop", "kb")):
        return "RETRIEVER"
    if (step in ("ocr", "asr", "pdf", "match", "portal.lookup") or step.startswith(("sie.extract", "sie.classify"))
            or method == "extract" or provider in ("portal", "ticketing")):
        return "TOOL"
    if method in ("chat_completions", "chat", "generate"):
        return "LLM"
    return "CHAIN"


def _put(attrs: dict, key: str, value: Any) -> None:
    """Set an OTel-safe attribute: strings are scrubbed, None is skipped, containers become JSON strings."""
    if value is None:
        return
    if isinstance(value, bool | int | float):
        attrs[key] = value
    elif isinstance(value, str):
        attrs[key] = scrub(value)
    else:
        try:
            attrs[key] = scrub(json.dumps(value, ensure_ascii=False, default=str))
        except Exception:  # noqa: BLE001
            attrs[key] = scrub(repr(value))


def event_attributes(ev: TraceEvent) -> dict[str, Any]:
    a: dict[str, Any] = {}
    _put(a, "session.id", ev.trace_id)
    _put(a, "gen_ai.provider.name", ev.provider)
    _put(a, "gen_ai.request.model", ev.model)
    _put(a, "gaadidesk.step", ev.step)
    _put(a, "gaadidesk.method", ev.method)
    _put(a, "gaadidesk.request_id", ev.request_id)
    _put(a, "gaadidesk.credits", ev.credits)
    _put(a, "gaadidesk.latency_ms", ev.latency_ms)
    _put(a, "gaadidesk.status", ev.status)
    if ev.error:
        _put(a, "error.type", ev.status)
        _put(a, "error.message", ev.error)
    if ev.input_summary:
        _put(a, "input.value", ev.input_summary)
        a["input.mime_type"] = "text/plain"
    if ev.output_summary:
        _put(a, "output.value", ev.output_summary)
        a["output.mime_type"] = "text/plain"
    for k, v in (ev.scores or {}).items():
        _put(a, f"gaadidesk.scores.{k}", v)
    for k, v in (ev.tokens or {}).items():
        _put(a, f"gaadidesk.tokens.{k}", v)
    if span_kind(ev) == "GUARDRAIL" and ev.provider == "local":
        _put(a, "gen_ai.guardrail.name", "reply_guard")
        _put(a, "gen_ai.guardrail.result", ev.output_summary)
    return a


def root_attributes(trace_id: str, events: list[TraceEvent], record: dict | None, input_text: str | None) -> dict:
    rec = record or {}
    dec = rec.get("decision") or {}
    a: dict[str, Any] = {}
    _put(a, "session.id", trace_id)
    _put(a, "gaadidesk.incident_id", trace_id)
    _put(a, "gaadidesk.language", rec.get("language"))
    _put(a, "gaadidesk.action", dec.get("action"))
    _put(a, "gaadidesk.rule_id", dec.get("rule_id"))
    _put(a, "gaadidesk.risk_tier", dec.get("risk_tier"))
    _put(a, "gaadidesk.credits_total", round(sum(e.credits or 0 for e in events), 6))
    sie_calls = rec.get("sie_calls")
    _put(a, "gaadidesk.sie_calls", len(sie_calls) if isinstance(sie_calls, list)
         else sum(1 for e in events if e.provider == "sie" and e.method))
    _put(a, "gaadidesk.n_events", len(events))
    _put(a, "gaadidesk.n_errors", sum(1 for e in events if e.status == "error"))
    if input_text is None:  # the local redact step's output is the masked message text
        input_text = next((e.output_summary for e in events if e.step == "redact" and e.provider == "local"
                           and e.output_summary), None)
    if input_text:
        _put(a, "input.value", input_text)
        a["input.mime_type"] = "text/plain"
    reply = (rec.get("reply") or {}).get("text")
    if reply:
        _put(a, "output.value", reply)
        a["output.mime_type"] = "text/plain"
    return a


class FiExporter:
    """Turns one incident's buffered TraceEvents into OTel spans on a Future AGI (or injected test) provider."""

    def __init__(self, provider, tracer=None):
        from fi_instrumentation import FITracer

        self.provider = provider
        self.tracer = tracer or FITracer(provider.get_tracer("gaadidesk"))

    def export(self, trace_id: str, events: list[TraceEvent], record: dict | None = None,
               input_text: str | None = None) -> None:
        from fi_instrumentation.fi_types import FiSpanKindValues
        from opentelemetry.trace import Status, StatusCode, set_span_in_context

        events = sorted(events, key=lambda e: e.ts_start)
        start = min(_ns(e.ts_start) for e in events)
        end = max(max(_ns(e.ts_end) for e in events), start)
        root = self.tracer.start_span("incident", start_time=start, fi_span_kind=FiSpanKindValues.AGENT,
                                      attributes=root_attributes(trace_id, events, record, input_text))
        ctx = set_span_in_context(root)
        try:
            for ev in events:
                s0 = _ns(ev.ts_start)
                child = self.tracer.start_span(ev.step or "step", context=ctx, start_time=s0,
                                               fi_span_kind=FiSpanKindValues[span_kind(ev)],
                                               attributes=event_attributes(ev))
                if ev.status == "error":
                    child.set_status(Status(StatusCode.ERROR, scrub(ev.error or "error")[:200]))
                child.end(end_time=max(_ns(ev.ts_end), s0))
        finally:
            root.end(end_time=end)

    def shutdown(self) -> None:
        self.provider.shutdown()


def setup_fi_tracing(settings: FiSettings | None = None) -> FiExporter | None:
    """Register the Future AGI provider (OBSERVE project) when both keys are set; otherwise None."""
    try:
        s = settings or FiSettings()
        if not s.enabled:
            return None
        from fi_instrumentation import register
        from fi_instrumentation.fi_types import ProjectType

        provider = register(project_name=s.fi_project_name or "gaadidesk", project_type=ProjectType.OBSERVE,
                            set_global_tracer_provider=True, verbose=False,
                            headers={"X-Api-Key": s.fi_api_key.strip(), "X-Secret-Key": s.fi_secret_key.strip()})
        log.info("Future AGI tracing on (project %s)", s.fi_project_name)
        return FiExporter(provider)
    except Exception as exc:  # noqa: BLE001  tracing must never stop the app
        log.warning("Future AGI tracing disabled: setup failed (%s: %s)", type(exc).__name__, exc)
        return None


class FiTracer(Tracer):
    """Tracer that also buffers each event per incident for export to Future AGI on flush()."""

    def __init__(self, db, trace_dir: str | None = None, *, exporter: FiExporter, max_incidents: int = MAX_INCIDENTS,
                 max_events: int = MAX_EVENTS):
        super().__init__(db, trace_dir)
        self.exporter = exporter
        self.max_incidents, self.max_events = max_incidents, max_events
        self._buf: OrderedDict[str, list[TraceEvent]] = OrderedDict()
        self._buf_lock = threading.Lock()

    def emit(self, ev: TraceEvent) -> None:
        super().emit(ev)
        try:
            copy = ev.model_copy(deep=True)
            with self._buf_lock:
                events = self._buf.get(ev.trace_id)
                if events is None:
                    events = self._buf[ev.trace_id] = []
                    while len(self._buf) > self.max_incidents:
                        self._buf.popitem(last=False)
                if len(events) < self.max_events:
                    events.append(copy)
        except Exception as exc:  # noqa: BLE001
            log.warning("Future AGI trace buffer error: %s: %s", type(exc).__name__, exc)

    def buffered(self, trace_id: str) -> int:
        with self._buf_lock:
            return len(self._buf.get(trace_id, []))

    def flush(self, trace_id: str, record: Any = None, input_text: str | None = None) -> bool:
        """Export the incident's buffered events as one trace and drop the buffer. True if something was exported."""
        with self._buf_lock:
            events = self._buf.pop(trace_id, None)
        if not events:
            return False
        try:
            if record is not None and hasattr(record, "model_dump"):
                record = record.model_dump(mode="json")
            self.exporter.export(trace_id, events, record if isinstance(record, dict) else None, input_text)
            return True
        except Exception as exc:  # noqa: BLE001
            log.warning("Future AGI export failed for %s: %s: %s", trace_id, type(exc).__name__, exc)
            return False

    def shutdown(self) -> None:
        try:
            self.exporter.shutdown()
        except Exception as exc:  # noqa: BLE001
            log.warning("Future AGI shutdown failed: %s: %s", type(exc).__name__, exc)


def fi_flush(tracer: Tracer, trace_id: str | None, record: Any = None) -> None:
    """Call site helper: flush when `tracer` is a FiTracer, do nothing otherwise. Never raises."""
    if not trace_id or not isinstance(tracer, FiTracer):
        return
    try:
        tracer.flush(trace_id, record)
    except Exception as exc:  # noqa: BLE001
        log.warning("Future AGI flush failed for %s: %s", trace_id, exc)


def make_tracer(db, trace_dir: str | None = None) -> Tracer:
    """FiTracer when Future AGI keys are set and setup works, else the plain Tracer (unchanged behaviour)."""
    exporter = setup_fi_tracing()
    return FiTracer(db, trace_dir, exporter=exporter) if exporter is not None else Tracer(db, trace_dir)


def fi_shutdown(tracer: Tracer) -> None:
    if isinstance(tracer, FiTracer):
        tracer.shutdown()
