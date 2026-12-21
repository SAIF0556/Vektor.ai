"""Future AGI tracing (app/obs/fi_trace.py): off without keys, one OTel trace per incident, masked text only, fail open.

No network and no keys: spans go to an in-memory exporter on a TracerProvider built here (register() is bypassed)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.agent.trace import Tracer
from app.contracts.schemas import TraceEvent
from app.db import open_db
from app.obs import fi_trace
from app.obs.fi_settings import FiSettings
from app.obs.fi_trace import FiExporter, FiTracer, make_tracer, setup_fi_tracing, span_kind

T0 = datetime(2026, 12, 7, 9, 0, 0, tzinfo=UTC)
IID = "I-20261207-0001"


def _ev(step: str, provider: str = "local", *, start_ms: int = 0, dur_ms: int = 10, method: str | None = None,
        model: str | None = None, inp: str = "", out: str = "", status: str = "ok", error: str | None = None,
        scores: dict | None = None, credits: float | None = None, trace_id: str = IID) -> TraceEvent:
    t0 = T0 + timedelta(milliseconds=start_ms)
    return TraceEvent(trace_id=trace_id, span_id=f"sp_{step}_{start_ms}", ts_start=t0, ts_end=t0 + timedelta(milliseconds=dur_ms),
                      latency_ms=dur_ms, step=step, provider=provider, method=method, model=model, input_summary=inp,
                      output_summary=out, status=status, error=error, scores=scores or {}, credits=credits)


@pytest.fixture
def mem():
    exp = InMemorySpanExporter()
    tp = TracerProvider()
    tp.add_span_processor(SimpleSpanProcessor(exp))
    yield exp, tp
    tp.shutdown()


@pytest.fixture
def fi(tmp_path, mem):
    exp, tp = mem
    return FiTracer(open_db(str(tmp_path / "t.db")), str(tmp_path / "traces"), exporter=FiExporter(tp)), exp


# ---------------------------------------------------------------- (a) off without keys
def test_no_keys_means_no_exporter_and_plain_tracer(tmp_path, monkeypatch):
    monkeypatch.setenv("FI_API_KEY", "")
    monkeypatch.setenv("FI_SECRET_KEY", "")
    called = []
    monkeypatch.setattr("fi_instrumentation.register", lambda **kw: called.append(kw))
    assert setup_fi_tracing() is None
    assert setup_fi_tracing(FiSettings(fi_api_key="k", fi_secret_key="")) is None
    assert not called
    t = make_tracer(open_db(str(tmp_path / "t.db")), str(tmp_path / "traces"))
    assert type(t) is Tracer


def test_create_app_uses_plain_tracer_without_keys(tmp_path):
    from app.main import create_app
    from app.settings import Settings

    from .api.test_approvals_auth import FakeAdapter, FakePortal, FakeTicketing

    s = Settings(sie_fake=True, sie_api_key="", anthropic_api_key="", db_path=str(tmp_path / "t.db"),
                 media_dir=str(tmp_path / "media"), trace_dir=str(tmp_path / "traces"), index_dir=str(tmp_path / "index"),
                 graph_base_url="http://127.0.0.1:9", portal_base_url="http://127.0.0.1:9/portal",
                 ticketing_base_url="http://127.0.0.1:9/ticketing")
    app = create_app(s, portal=FakePortal(), ticketing=FakeTicketing(), adapter=FakeAdapter(), start_worker=False)
    assert type(app.state.tracer) is Tracer


def test_setup_with_keys_registers_observe_project(monkeypatch):
    seen = {}

    def fake_register(**kw):
        seen.update(kw)
        return TracerProvider()

    monkeypatch.setattr("fi_instrumentation.register", fake_register)
    exp = setup_fi_tracing(FiSettings(fi_api_key="k1", fi_secret_key="s1", fi_project_name="gd-test"))
    assert isinstance(exp, FiExporter)
    from fi_instrumentation.fi_types import ProjectType
    assert seen["project_name"] == "gd-test" and seen["project_type"] == ProjectType.OBSERVE
    assert seen["set_global_tracer_provider"] is True
    assert seen["headers"] == {"X-Api-Key": "k1", "X-Secret-Key": "s1"}


def test_setup_failure_is_swallowed(monkeypatch):
    def boom(**kw):
        raise RuntimeError("no network")

    monkeypatch.setattr("fi_instrumentation.register", boom)
    assert setup_fi_tracing(FiSettings(fi_api_key="k", fi_secret_key="s")) is None


# ---------------------------------------------------------------- (b) one trace per incident
def test_flush_exports_root_and_children(fi):
    tracer, exp = fi
    tracer.emit(_ev("redact", start_ms=0, out="Vehicle MH01EW6115 assign nahi ho rahi"))
    tracer.emit(_ev("sie.encode", "sie", start_ms=5, method="encode", model="BAAI/bge-m3", credits=0.01))
    tracer.emit(_ev("llm.plan", "sie", start_ms=20, dur_ms=300, method="chat_completions", model="Qwen/Qwen3.8-27B-FP8",
                    credits=0.2, scores={"attempts": 1, "served_by": None}))
    tracer.emit(_ev("guard", start_ms=400, inp="Ticket bana diya", out="pass", scores={"safety": "Safe"}))
    tracer.emit(_ev("act", "ticketing", start_ms=330, dur_ms=40))
    assert exp.get_finished_spans() == ()  # nothing leaves before flush
    record = {"language": "hi-Latn", "decision": {"action": "raise_ticket", "rule_id": "R08_BUG_TICKET", "risk_tier": "auto"},
              "reply": {"text": "Ticket PA-0143 bana diya."}, "sie_calls": [{}, {}]}
    assert tracer.flush(IID, record) is True
    spans = exp.get_finished_spans()
    roots = [s for s in spans if s.parent is None]
    assert len(roots) == 1 and len(spans) == 6
    root = roots[0]
    assert root.name == "incident" and root.attributes["gen_ai.span.kind"] == "AGENT"
    assert root.attributes["session.id"] == IID and root.attributes["gaadidesk.action"] == "raise_ticket"
    assert root.attributes["gaadidesk.rule_id"] == "R08_BUG_TICKET" and root.attributes["gaadidesk.language"] == "hi-Latn"
    assert root.attributes["gaadidesk.sie_calls"] == 2 and root.attributes["gaadidesk.credits_total"] == pytest.approx(0.21)
    assert root.attributes["output.value"] == "Ticket PA-0143 bana diya."
    assert root.attributes["input.value"] == "Vehicle MH01EW6115 assign nahi ho rahi"
    t0 = int(T0.timestamp() * 1e9)
    assert root.start_time == t0 and root.end_time == t0 + 410 * 1_000_000
    children = {s.name: s for s in spans if s.parent is not None}
    assert all(s.parent.span_id == root.context.span_id for s in children.values())
    assert all(s.context.trace_id == root.context.trace_id for s in children.values())
    kinds = {n: s.attributes["gen_ai.span.kind"] for n, s in children.items()}
    assert kinds == {"redact": "CHAIN", "sie.encode": "EMBEDDING", "llm.plan": "LLM", "guard": "GUARDRAIL", "act": "TOOL"}
    plan = children["llm.plan"]
    assert plan.attributes["gen_ai.request.model"] == "Qwen/Qwen3.8-27B-FP8"
    assert plan.attributes["gaadidesk.scores.attempts"] == 1 and "gaadidesk.scores.served_by" not in plan.attributes
    assert plan.start_time == t0 + 20 * 1_000_000 and plan.end_time == t0 + 320 * 1_000_000
    assert children["guard"].attributes["gen_ai.guardrail.result"] == "pass"
    assert tracer.buffered(IID) == 0  # buffer dropped after export
    assert tracer.flush(IID, record) is False  # nothing left to export


def test_error_event_sets_error_status(fi):
    from opentelemetry.trace import StatusCode

    tracer, exp = fi
    tracer.emit(_ev("sie.extract", "sie", method="extract", status="error", error="SIEError: 503"))
    tracer.flush(IID)
    child = next(s for s in exp.get_finished_spans() if s.name == "sie.extract")
    assert child.status.status_code == StatusCode.ERROR and child.attributes["error.message"] == "SIEError: 503"


def test_local_trace_is_still_written(fi):
    tracer, _ = fi
    with tracer.span(IID, "rules") as sp:
        sp.out("R08_BUG_TICKET -> raise_ticket")
    assert [e["step"] for e in tracer.events(IID)] == ["rules"]
    assert tracer.buffered(IID) == 1


@pytest.mark.parametrize("step,provider,method,kind", [
    ("llm.plan", "sie", None, "LLM"), ("guard", "sie", "chat_completions", "GUARDRAIL"), ("sie.score", "sie", "score", "RERANKER"),
    ("sie.encode.ticket", "sie", "encode", "EMBEDDING"), ("ocr", "sie", "chat_completions", "TOOL"),
    ("sie.classify", "sie", "extract", "TOOL"), ("portal.lookup", "portal", None, "TOOL"), ("match", "local", None, "TOOL"),
    ("rules", "local", None, "CHAIN"), ("hold", "local", None, "CHAIN"), ("normalise", "local", None, "CHAIN")])
def test_span_kind_mapping(step, provider, method, kind):
    assert span_kind(_ev(step, provider, method=method)) == kind


# ---------------------------------------------------------------- (c) PII never leaves
AADHAAR, PAN, PHONE, DL = "2345 6789 0123", "ABCDE1234F", "+91 98765 43210", "MH1420110062821"


def test_no_pii_in_any_exported_attribute(fi):
    tracer, exp = fi
    dirty = f"Aadhaar {AADHAAR}, PAN {PAN}, call {PHONE} or 9876543210, DL {DL}, plate MH01EW6115"
    tracer.emit(_ev("redact", inp=dirty, out=dirty, scores={"note": dirty, "nested": {"x": dirty}}))
    tracer.emit(_ev("sie.extract", "sie", method="extract", status="error", error=f"bad {AADHAAR} {PHONE}", start_ms=5))
    tracer.flush(IID, {"reply": {"text": dirty}, "decision": {"action": "ignore"}}, input_text=dirty)
    spans = exp.get_finished_spans()
    assert spans
    values = [str(v) for s in spans for v in s.attributes.values()] + [s.status.description or "" for s in spans]
    blob = " | ".join(values)
    for raw in (AADHAAR, AADHAAR.replace(" ", ""), PAN, PHONE, "98765 43210", "9876543210", DL):
        assert raw not in blob, raw
    assert "MH01EW6115" in blob  # plates are operational keys, not PII


# ---------------------------------------------------------------- (d) fail open
class _Boom:
    def export(self, *a, **kw):
        raise RuntimeError("collector down")

    def shutdown(self):
        raise RuntimeError("collector down")


def test_exporter_errors_do_not_propagate(tmp_path):
    t = FiTracer(open_db(str(tmp_path / "t.db")), None, exporter=_Boom())
    t.emit(_ev("rules"))
    assert t.flush(IID, {"decision": {}}) is False
    t.shutdown()
    fi_trace.fi_flush(t, IID, None)


def test_buffer_error_does_not_propagate(fi, monkeypatch):
    tracer, _ = fi

    def bad_copy(self, **kw):
        raise RuntimeError("copy failed")

    monkeypatch.setattr(TraceEvent, "model_copy", bad_copy)
    tracer.emit(_ev("rules"))  # local trace still written, no exception
    assert [e["step"] for e in tracer.events(IID)] == ["rules"]


def test_fi_flush_ignores_plain_tracer(tmp_path):
    fi_trace.fi_flush(Tracer(open_db(str(tmp_path / "t.db"))), IID, None)  # no attribute error, no-op


# ---------------------------------------------------------------- (e) bounded buffer
def test_buffer_bound_drops_oldest_incident(tmp_path, mem):
    _, tp = mem
    t = FiTracer(open_db(str(tmp_path / "t.db")), None, exporter=FiExporter(tp), max_incidents=3, max_events=2)
    for i in range(5):
        t.emit(_ev("rules", trace_id=f"I-{i}"))
    assert [t.buffered(f"I-{i}") for i in range(5)] == [0, 0, 1, 1, 1]
    for k in range(4):
        t.emit(_ev("rules", trace_id="I-4", start_ms=k + 1))
    assert t.buffered("I-4") == 2
