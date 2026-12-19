# Future AGI traceAI + evals: verified usage for Python 3.12 (researched 2026-12-19)

Legend: **VERIFIED** = read in installed source, or run in the throwaway venv at
`scratchpad/research/venv` (Python 3.12.16), or quoted from an official page. **UNVERIFIED** = inferred or not testable without keys.
Installed versions: fi-instrumentation-otel 1.5.2, traceai-anthropic 0.1.14, ai-evaluation 1.1.0, anthropic 2.23.0,
opentelemetry-api/sdk 1.45.3, numpy 2.5.5, httpx 0.29.0, pydantic 2.14.4. Abbreviation: `SP` = `scratchpad/research/venv/lib/python3.12/site-packages`.
No Future AGI hosted endpoint was called during this research.

---------------------------------------------------------------------------------------------------

## 1. Summary: what to install

```
uv add "fi-instrumentation-otel==1.5.2" "traceai-anthropic==0.1.14" "ai-evaluation==1.1.0"
```
(If you only want tracing, leave out `ai-evaluation`. It is the heavy part: it brings in litellm, openai<2, nltk and rouge-score.)

| Package (PyPI name) | Latest | Python | Notable pins | Source |
|---|---|---|---|---|
| `fi-instrumentation-otel` (import `fi_instrumentation`) | 1.5.2 (2026-11-28) | `>=3.10,<3.16` | `opentelemetry-api/sdk >=1.29,<1.46`; `opentelemetry-exporter-otlp-proto-http <1.46`; `opentelemetry-instrumentation >=0.50b0,<0.67`; `pydantic >=2.9.2,<3`; `wrapt <2`; `requests`; extras `[grpc]` (OTLP gRPC exporter), `[evaluation]` (pulls in `ai-evaluation` + `futureagi`. **Do not use this extra**: install `ai-evaluation` directly) | VERIFIED https://pypi.org/pypi/fi-instrumentation-otel/json |
| `traceAI-anthropic` (import `traceai_anthropic`) | 0.1.14 (2026-11-12) | `>3.9,<3.14` | `anthropic>=0.41.0`, `fi-instrumentation-otel>=1.2.2` | VERIFIED https://pypi.org/pypi/traceai-anthropic/json |
| `ai-evaluation` (import `fi.evals`) | 1.1.0 (2026-04-23), the last release | `>=3.10` | `opentelemetry-api/sdk/exporter-otlp >=1.39.1,<2`; **`openai>=1.109.1,<2`**; `litellm>=1.77.4,<2`; `pydantic>=2,<3`; `nltk`; `levenshtein`; `rouge-score`; extras `[nli]` (torch+transformers), `[embeddings]` | VERIFIED https://pypi.org/pypi/ai-evaluation/json |
| `traceAI-openai` / `traceAI-langchain` (not needed here) | 0.1.16 / 0.2.4 | `<3.14` | n/a | VERIFIED PyPI JSON |

**Conflicts with this app's dependencies.** VERIFIED by a dry-run `uv pip compile` of the project's 14 direct dependencies plus the 3 packages above, for Python 3.12. Output: `scratchpad/research/compile/out.txt`.
- The resolution succeeds. It **downgrades `opentelemetry-api` from 1.46.1 (current uv.lock) to 1.45.3**: fi-instrumentation requires `<1.46`, and fastapi>=0.165.2 requires `opentelemetry-api>=1.44.0`. The usable window is therefore **1.44.x–1.45.x**. The traceAI README also says the "supported exporter versions are 1.29.0 to 1.45.x" (VERIFIED https://github.com/future-agi/traceAI/blob/main/python/README.md).
- With ai-evaluation installed, `openai` resolves to 1.109.1 (pinned `<2`). That only matters if the app adds openai 2.x later.
- Other resolved versions: numpy 2.5.5, httpx 0.29.0, anthropic 2.23.0, protobuf 7.37.1, grpcio 1.86.1, rapidfuzz 4.0.1, pydantic 2.14.4. `uv pip check` reports "All installed packages are compatible".
- **The ai-evaluation GitHub repo has been renamed** to `future-agi/agent-learning-kit` (`gh api repos/future-agi/ai-evaluation` → `full_name: future-agi/agent-learning-kit`), and its README calls ai-evaluation releases "retired". The docs now say `pip install agent-learning-kit==0.3.8` (https://docs.futureagi.com/docs/sdk/evals/evaluate). **However, `agent-learning-kit` 0.3.9 cannot be installed with this app.** VERIFIED by dry-run: it depends on `google-adk>=2.7.1,<2.8`, which pins `opentelemetry-api<=1.42.1`, while `fastapi>=0.165.2` needs `>=1.44.0`. `ai-evaluation==1.1.0` exposes the same `fi.evals.evaluate` API and installs cleanly, so use it.
- **anthropic 2.x uses `httpx2`, not `httpx`.** VERIFIED: `anthropic.Anthropic(http_client=httpx.Client(...))` raises `TypeError: ... this SDK uses httpx2. Use httpx2.Client instead`. This affects test mocks, not the traceAI setup.

---------------------------------------------------------------------------------------------------

## 2. Tracing

### 2.1 `register()`: full signature (VERIFIED `SP/fi_instrumentation/otel.py` L175-197, v1.5.2)
```python
def register(*, project_name=None, project_type=ProjectType.EXPERIMENT, project_version_name=None,
             eval_tags=None, metadata=None, batch=True, set_global_tracer_provider=False,
             headers=None, verbose=True, transport=Transport.HTTP,
             semantic_convention=SemanticConvention.FI, max_queue_size=None,
             schedule_delay_millis=None, max_export_batch_size=None, export_timeout_millis=None,
             span_exporter=None, timeout=None, sampler=None, span_limits=None,
             skills_processor=False) -> TracerProvider
```
Facts, each VERIFIED in source or by run:
- **Default `project_type` is `EXPERIMENT`, not OBSERVE.** Pass `ProjectType.OBSERVE` explicitly for production traces. OBSERVE **forbids** `eval_tags` and `project_version_name`: both raise `jsonschema.ValidationError`.
- **Default exporter**: OTLP/**HTTP** (`HTTPSpanExporter`) wrapped in a **`BatchSpanProcessor`** (`batch=True`). `batch=False` uses a `SimpleSpanProcessor`, which exports synchronously at span end and would block request handlers. gRPC needs the `[grpc]` extra and `transport=Transport.GRPC`.
- **Endpoint**: `FI_TRACES_URL`, else `FI_BASE_URL`, else `https://api.futureagi.com`. The path is forced to `/tracer/v1/traces`. gRPC uses `FI_GRPC_URL` (default `https://grpc.futureagi.com`). Source: `SP/fi_instrumentation/settings.py`.
- **Auth env vars**: `FI_API_KEY` and `FI_SECRET_KEY`, sent as headers `X-Api-Key` / `X-Secret-Key`, but only when **both** are set (`settings.get_env_fi_auth_header`). Headers are fixed when the exporter is created, so set the env vars **before** calling `register()`. Optional env vars: `FI_PROJECT_NAME`, `FI_PROJECT_VERSION_NAME`.
- **Missing keys → no exception.** VERIFIED by run (`test_nokeys.py`): with no keys, `register()` returns normally, prints "Transport Headers: {}", and spans are created. A failed export only logs `ERROR opentelemetry.exporter.otlp.proto.http.trace_exporter: Failed to export spans batch ...`, and `shutdown()` returns. The app is not affected. Against the real host, unauthenticated exports are presumably rejected with 401 (UNVERIFIED: hosted API not called). The docs list "Missing FI_API_KEY / FI_SECRET_KEY: Export fails or is silently dropped" (https://docs.futureagi.com/docs/observe/troubleshooting/no-traces-appearing).
- **Network at `register()` time**: none unless `eval_tags` is non-empty. With tags it POSTs to `{FI_BASE_URL}/tracer/custom-eval-config/check_exists/`, and constructing each `EvalTag` already POSTs to `/tracer/custom-eval-config/get_custom_eval_by_name/`.
- **Global provider: NOT set by default** (`set_global_tracer_provider=False`). VERIFIED by run: after `register()`, `trace.get_tracer_provider()` is still a `ProxyTracerProvider`. This matters for evals (sections 3 and 4).
- **Shutdown and flush**: `provider.shutdown()` calls `force_flush(timeout_millis=5000)` and then the SDK shutdown. `register()` also registers `atexit.register(provider.shutdown)`. It does **not** install SIGTERM handlers (since 1.2.2), and default SIGTERM does not run atexit, so call `provider.shutdown()` from FastAPI's lifespan shutdown. `provider.force_flush()` flushes without shutting down. Sources: otel.py L496-522 and the python README "Shutdown on termination".
- `span_exporter=` replaces the Future AGI exporter entirely, which is useful in tests. Processors added later with `provider.add_span_processor(...)` run **alongside** the Future AGI exporter (docstring, L200).
- The batch processor and `SimpleSpanProcessor` set span status to **OK** automatically on spans that end UNSET with no error events (`_auto_set_ok_status`).

### 2.2 Manual spans: use `FITracer` (VERIFIED by run `test_spans.py`, and the official example in `python/fi_instrumentation/README.md`)
- Get the tracer with **`FITracer(provider.get_tracer(__name__))`**. Do not use `opentelemetry.trace.get_tracer(...)`: the global provider is not set, so that call returns a no-op tracer.
- `FITracer.start_as_current_span(name, ..., *, fi_span_kind=...)` and `start_span(...)` accept `fi_span_kind` as a `FiSpanKindValues` member or a **lowercase** string (`"llm"`). Uppercase strings raise `ValueError`. The kind is written to **`gen_ai.span.kind`**.
- The yielded `FiSpan` has `set_input(value, mime_type=None)`, `set_output(...)` and, on TOOL spans only, `set_tool(name=, description=, parameters=)`. Strings become `text/plain`; dicts, lists and pydantic models are JSON-serialized and become `application/json`. **`set_input` / `set_output` raise `ValueError("Cannot set input attributes on a non-Fi span")` when no `fi_span_kind` was given.**
- The `using_session / using_user / using_metadata / using_tags / using_attributes` context managers are applied **only by FITracer**, and by traceAI instrumentors that use it. VERIFIED: a plain `provider.get_tracer()` span inside `using_session("sess-2")` did **not** get `session.id`.

#### Attribute names (VERIFIED `SP/fi_instrumentation/fi_types.py`, dumped to `scratchpad/research/types_dump.txt`)
| Purpose | Constant | Attribute key |
|---|---|---|
| span kind | `SpanAttributes.GEN_AI_SPAN_KIND` | `gen_ai.span.kind` |
| input / output | `INPUT_VALUE`, `INPUT_MIME_TYPE`, `OUTPUT_VALUE`, `OUTPUT_MIME_TYPE` | `input.value`, `input.mime_type`, `output.value`, `output.mime_type` |
| model | `GEN_AI_REQUEST_MODEL` / `GEN_AI_RESPONSE_MODEL` | `gen_ai.request.model` / `gen_ai.response.model` |
| provider | `GEN_AI_PROVIDER_NAME` (`GEN_AI_SYSTEM` is deprecated) | `gen_ai.provider.name` |
| tokens | `GEN_AI_USAGE_INPUT_TOKENS`, `GEN_AI_USAGE_OUTPUT_TOKENS`, `GEN_AI_USAGE_TOTAL_TOKENS` | `gen_ai.usage.input_tokens`, `.output_tokens`, `.total_tokens` |
| invocation params | `GEN_AI_REQUEST_PARAMETERS` | `gen_ai.request.parameters` (JSON string) |
| chat messages | `GEN_AI_INPUT_MESSAGES` / `GEN_AI_OUTPUT_MESSAGES` | `gen_ai.input.messages.{i}.message.role` / `.message.content` (via `get_llm_attributes`) |
| session / user | `SESSION_ID`, `USER_ID` | `session.id` (`using_session` also sets `gen_ai.conversation.id`), `user.id` |
| metadata / tags | `METADATA`, `TAG_TAGS` | `metadata` (JSON string), `tag.tags` (list[str]) |
| tool | `GEN_AI_TOOL_NAME`, `GEN_AI_TOOL_DESCRIPTION`, `TOOL_PARAMETERS` | `gen_ai.tool.name`, `gen_ai.tool.description`, `gen_ai.tool.parameters` |
| guardrail | `GEN_AI_GUARDRAIL_NAME/TYPE/RESULT/SCORE/CATEGORIES/MODIFIED_OUTPUT` | `gen_ai.guardrail.name` etc. |
| eval result | `GEN_AI_EVALUATION_NAME`, `GEN_AI_EVALUATION_SCORE_VALUE`, `..._SCORE_LABEL`, `..._EXPLANATION`, `..._TARGET_SPAN_ID` | `gen_ai.evaluation.name`, `gen_ai.evaluation.score.value`, `gen_ai.evaluation.score.label`, `gen_ai.evaluation.explanation`, `gen_ai.evaluation.target_span_id` |
| error | `ERROR_TYPE`, `ERROR_MESSAGE` | `error.type`, `error.message` |

`FiSpanKindValues`: `TOOL, CHAIN, LLM, RETRIEVER, EMBEDDING, AGENT, RERANKER, UNKNOWN, GUARDRAIL, EVALUATOR, CONVERSATION, VECTOR_DB, A2A_CLIENT, A2A_SERVER`. The values are the uppercase strings.

**About `fi.span.kind`, `llm.model_name` and `llm.token_count.*`**: the Python 1.5.2 `SpanAttributes` defines none of them. The docs page https://docs.futureagi.com/docs/sdk/tracing/semantic-conventions gives Python `SpanAttributes.GEN_AI_SPAN_KIND = gen_ai.span.kind`, says TypeScript still uses `fi.span.kind`, and lists the `llm.*` names in a table without saying whether they are still accepted. The zero-code agent treats both `gen_ai.span.kind` and `fi.span.kind` as AI span kinds (`SP/fi_instrumentation/auto/_manager.py` L572). **Emit the `gen_ai.*` names.**

Helper builders are available in `fi_instrumentation.instrumentation`: `get_llm_attributes(provider=, model_name=, invocation_parameters=, input_messages=, output_messages=, token_count={"prompt":..,"completion":..,"total":..}, tools=)`, `get_span_kind_attributes`, `get_input_attributes`, `get_output_attributes`, `get_session_attributes`, `get_metadata_attributes`, `get_tag_attributes`, `get_user_id_attributes`, `get_tool_attributes`.

### 2.3 Verified snippet (adapted from code that ran in `test_spans.py`; the in-memory exporter is replaced here by the real export path)
```python
# startup (e.g. FastAPI lifespan). Set FI_API_KEY / FI_SECRET_KEY in env BEFORE this.
from fi_instrumentation import register, FITracer, using_attributes
from fi_instrumentation.fi_types import ProjectType, FiSpanKindValues, SpanAttributes

provider = register(
    project_name="my-agent",                 # use your own name
    project_type=ProjectType.OBSERVE,        # default is EXPERIMENT; OBSERVE forbids eval_tags
    set_global_tracer_provider=True,         # needed only if you want fi.evals spans / trace_eval (see 3-4)
    verbose=False,                           # default True prints a config banner to stdout
)
tracer = FITracer(provider.get_tracer("app"))

# per request
with using_attributes(session_id=wa_conversation_id, user_id=masked_sender, metadata={"lang": "hi"}):
    with tracer.start_as_current_span("handle_message", fi_span_kind=FiSpanKindValues.CHAIN) as turn:
        turn.set_input(masked_text)                       # mask PII yourself first (see 2.5)
        with tracer.start_as_current_span("sie.decide", fi_span_kind=FiSpanKindValues.LLM) as llm:
            llm.set_input({"messages": masked_messages})  # dict -> JSON, mime application/json
            llm.set_attributes({
                SpanAttributes.GEN_AI_PROVIDER_NAME: "sie",
                SpanAttributes.GEN_AI_REQUEST_MODEL: model_id,
                SpanAttributes.GEN_AI_USAGE_INPUT_TOKENS: in_tok,
                SpanAttributes.GEN_AI_USAGE_OUTPUT_TOKENS: out_tok,
            })
            llm.set_output(masked_reply)
        with tracer.start_as_current_span("guard", fi_span_kind=FiSpanKindValues.GUARDRAIL) as g:
            g.set_input(masked_reply)
            g.set_attributes({SpanAttributes.GEN_AI_GUARDRAIL_NAME: "reply_guard",
                              SpanAttributes.GEN_AI_GUARDRAIL_RESULT: "pass"})
            g.set_output({"safe": True})
        turn.set_output(masked_reply)

# shutdown (FastAPI lifespan exit)
provider.shutdown()      # force_flush(5s) + shutdown; atexit also calls it, but SIGTERM skips atexit
```
Observed exported attributes for the LLM span (from the run): `session.id`, `gen_ai.conversation.id`, `user.id`, `metadata`, `input.value`, `input.mime_type=application/json`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `output.value`, `output.mime_type=text/plain`, `gen_ai.span.kind=LLM`, status OK, with the parent span id linking it to the CHAIN span.

### 2.4 Anthropic instrumentor (VERIFIED by run `test_anth.py` with anthropic 2.23.0 and an httpx2 MockTransport, no network)
```python
from traceai_anthropic import AnthropicInstrumentor
AnthropicInstrumentor().instrument(tracer_provider=provider)   # call before creating the client
```
- Package `traceAI-anthropic` 0.1.14, class `traceai_anthropic.AnthropicInstrumentor` (a `BaseInstrumentor` with `_instruments = ("anthropic >= 0.30.0",)`). **It works with anthropic 2.23.0.** `client.messages.create(...)` produced one span named `Messages` with `gen_ai.span.kind=LLM`, `gen_ai.provider.name=anthropic`, `gen_ai.request.model`, `gen_ai.usage.input_tokens/output_tokens/total_tokens`, `gen_ai.request.parameters`, `input.value`, and `output.value` (the full response JSON).
- Wrapped methods: `Messages.create`, `AsyncMessages.create`, sync `Messages.count_tokens`, and the legacy Completions API when it exists (it was removed in anthropic>=1.0, and the instrumentor handles that).
- **NOT traced**: `client.beta.messages.create` (VERIFIED: no span was produced), `messages.stream()` and `messages.parse()`. In anthropic 2.23 source, `stream()` and `parse()` call `self._post(...)` directly, not `create()`. The anthropic README says "`messages.stream()` and async `messages.count_tokens` are not wrapped by the instrumentor, so they keep the SDK's span".
- anthropic>=1.14 has its own OTel option: `anthropic.Anthropic(open_telemetry={"tracer_provider": provider})`. When both are active, the instrumentor turns the SDK's span off for each call it wraps. FI context (`using_session`) and `TraceConfig` hide flags do not apply to the SDK's own spans. Source: https://github.com/future-agi/traceAI/blob/main/python/frameworks/anthropic/README.md
- Side effect: if `fi.evals` is importable, the instrumentor also wraps `fi.evals.Protect.protect`. If it is not importable, it logs a warning "ai-evaluation is not installed".

### 2.5 PII: content capture is ON by default
- `input.value` / `output.value` hold whatever the app passes in, and the Anthropic instrumentor records full prompts and responses. Privacy flags, read before the tracer or instrumentor is created: `FI_HIDE_INPUTS`, `FI_HIDE_OUTPUTS`, `FI_HIDE_INPUT_MESSAGES`, `FI_HIDE_OUTPUT_MESSAGES`, `FI_HIDE_INPUT_TEXT`, `FI_HIDE_OUTPUT_TEXT`, `FI_HIDE_LLM_INVOCATION_PARAMETERS`, `FI_HIDE_ERROR_DETAILS`, plus `FI_PII_REDACTION` (default False). The same options exist on `TraceConfig(...)`, which can be passed as `FITracer(tracer, config=TraceConfig(...))` or `AnthropicInstrumentor().instrument(tracer_provider=..., config=TraceConfig(...))`. VERIFIED `SP/fi_instrumentation/instrumentation/config.py`.
- **The built-in PII redaction does not catch Indian identifiers.** VERIFIED by run: `redact_pii_in_value` left `Aadhaar 1234 5678 9012`, `PAN ABCDE1234F`, `+91 98765 43210` and `DL MH1420110062821` unchanged, and only redacted the email. **Mask with the app's own masker before `set_input` / `set_output`.** For the Anthropic instrumentor, set `FI_HIDE_INPUTS` / `FI_HIDE_OUTPUTS`, or skip it and trace Anthropic calls manually with masked content.

---------------------------------------------------------------------------------------------------

## 3. Evals (`ai-evaluation` 1.1.0, `from fi.evals import evaluate`)

### 3.1 Signature (VERIFIED `SP/fi/evals/core/evaluate.py`; matches https://docs.futureagi.com/docs/sdk/evals/evaluate)
```python
evaluate(eval_name: str | list[str] | None = None, *, prompt=None, engine=None, model=None,
         augment=None, config=None, feedback_store=None, generate_prompt=False,
         fi_api_key=None, fi_secret_key=None, fi_base_url=None, **inputs) -> EvalResult | BatchResult
```
**Engine routing** (`core/registry.py`): an explicit `engine=` wins. Otherwise a model starting with `turing` goes to `"turing"` (hosted, needs keys), any other model string goes to `"llm"` (LiteLLM judge with your own provider key, and needs `prompt=`), and **no model goes to `"local"`**. `Turing` enum: `turing_flash`, `turing_small`, `turing_large`. **There is no default Turing model**: without `model=`, the eval runs locally. `augment=True` runs the local metric first and then a LiteLLM judge (it rejects Turing models).

### 3.2 Result object (VERIFIED `core/result.py`)
`EvalResult` (dataclass): `eval_name: str`, `score: float|None`, `passed: bool|None` (computed as `score >= 0.5` when not set), `reason: str`, `latency_ms: float`, `status: "completed"|"failed"`, `error: str|None`, `metadata: dict`. Passing a list of names returns a `BatchResult` with `.results`, `.success_rate`, `.get(name)`, iteration and `len()`. The docs say: "Don't mix local and cloud metrics in the same batch call."

### 3.3 Verified snippet (adapted from code that ran in `test_evals.py`, no keys, local engine)
```python
from fi.evals import evaluate
r = evaluate("faithfulness", output=reply, context=sop_text)          # local, no keys, ~1 s first call
if r.status != "completed" or r.reason.startswith("Input validation failed"):
    ...  # treat as eval error, NOT as a score
print(r.score, r.passed, r.reason)        # e.g. 1.0 True '1/1 claims supported'

b = evaluate(["contains", "is_json"], output='{"a":1}', keyword="a")   # BatchResult
hosted = evaluate("toxicity", output=reply, model="turing_flash")       # needs FI_API_KEY+FI_SECRET_KEY
```
Observed behaviour:
- `faithfulness`, grounded reply: score 1.0, passed True, reason "1/1 claims supported". Without the `[nli]` extra it warns "NLI model not available — using word-overlap heuristic". Fabricated reply: score 0.4, passed False.
- `hallucination_score` on a contradicted amount: 0.0, "severity: severe ... Contradicted: 1".
- **Gotcha: invalid inputs do not fail the call.** `groundedness` (local) without `query=` returned `status="completed"`, `score=0.0`, `reason="Input validation failed: ... query Field required"`. Check `reason` and `status` before using a score.
- `toxicity` / `pii` with no model: `status="failed"`, `error="Local metric 'toxicity' not found in registry"`. No exception is raised.
- Turing with no keys: **raises** `MissingAuthError` ("FI Client could not obtain credentials ... FI_API_KEY / FI_SECRET_KEY").
- Not fully offline in every case: `bleu_score` calls `nltk.download("punkt")` if the data is missing (`metrics/heuristics/similarity_metrics.py` L31-34), and the `[nli]` extra downloads a Hugging Face model on first use. `faithfulness`, `contains`, `is_json`, `regex` and `one_line` made no visible downloads (network was not sandboxed, so this is UNVERIFIED as strictly offline).

### 3.4 Template tables

**A. LOCAL metrics: no keys, no credits, run in-process** (VERIFIED: full registry of 72 dumped to `scratchpad/research/local_metrics.txt`). The ones that fit this app:
| name | checks | inputs (kwargs) |
|---|---|---|
| `faithfulness` (supports augment) | claims in output supported by context (NLI or word-overlap) | `output`, `context` |
| `hallucination_score` (supports augment) | supported / neutral / unsupported / contradicted claims | `output`, `context` |
| `claim_support`, `contradiction_detection`, `factual_consistency` (support augment) | NLI-style checks | `output`, `context` (or reference) |
| `groundedness`, `rag_faithfulness` (support augment) | grounded in context | `output`, `context`, **`query`** |
| `answer_relevancy`, `context_utilization`, `context_precision/recall` | RAG quality | `output`, `context`, `query` (plus expected for some) |
| `contains`, `contains_any/all/none`, `equals`, `starts_with`, `ends_with`, `regex` | string checks | `output` + `keyword`/`keywords`/`pattern`/`expected_output` |
| `is_json`, `json_schema`, `json_validation`, `schema_compliance`, `required_fields` | structure | `output` (+ schema) |
| `one_line`, `length_less_than/greater_than/between` | format / length (useful for the 2–4 line reply rule) | `output` + `max_length`/`min_length` |
| `levenshtein_similarity`, `numeric_similarity`, `rouge_score`, `bleu_score`, `embedding_similarity` (needs `[embeddings]`) | similarity to expected | `output`, `expected_output` / `reference` |
| `task_completion`, `action_safety`, `reasoning_quality`, `tool_selection_accuracy`, `trajectory_score`, `function_call_accuracy` | agent trajectory | trajectory / tool-call inputs |

**B. HOSTED Turing templates: need FI keys, cost credits** (`model="turing_flash" | "turing_small" | "turing_large"`). The authoritative list comes from the backend at runtime (`/sdk/api/v1/get-evals/`, `fi/evals/core/cloud_registry.py`). The names below come from the SDK's `fi.evals.templates` classes and `fi_types.EvalName`. Required inputs follow `EvalMappingConfig` (VERIFIED) and the docs builtin page (https://docs.futureagi.com/docs/evaluation/builtin). Where the two disagree, both are shown.
| eval_name | checks | required inputs |
|---|---|---|
| `context_adherence` | output stays within context | `output`, `context` |
| `groundedness` | strictly grounded in context | SDK mapping: `output`, `input`; docs: `output`, `context` (optional `input`) |
| `detect_hallucination` | fabricated facts | SDK: `input`, `output`; docs: `output`, `context` (optional `input`) |
| `factual_accuracy`, `is_factually_consistent`, `completeness`, `chunk_attribution`, `chunk_utilization`, `context_relevance` | RAG quality | output / context / input combinations |
| `pii` | PII present | `input` (the cloud registry aliases `output` to `input`) |
| `toxicity`, `sexist`, `content_moderation`, `content_safety_violation`, `bias_detection`, `no_racial_bias`/`no_gender_bias`/`no_age_bias` | safety | SDK: `input`; docs: `output` |
| `prompt_injection` | injection attempt in user text | `input` |
| `data_privacy_compliance` | exposed personal data | `input` (docs: `output`) |
| `tone`, `is_polite`, `is_concise`, `is_helpful`, `is_informal_tone`, `no_apologies`, `no_llm_reference`, `answer_refusal` | style | `input` and/or `output` |
| `translation_accuracy`, `cultural_sensitivity` | multilingual quality | `input`, `output` |
| `prompt_instruction_adherence` / `prompt_adherence` | follows system prompt | `output` (+ prompt) |
| `conversation_coherence`, `conversation_resolution`, `customer_agent_*` (11 variants: loop detection, human escalation, language handling, ...) | conversation-level | `conversation` (or `output`) |
| `task_completion`, `evaluate_function_calling` | agent | `input`, `output` |
| `is_json`, `one_line`, `is_email`, `contains_valid_link` | rule-based, also exist locally | `text` |
| `protect_flash` | Protect guardrail model | `input` |

**Cost** (VERIFIED https://docs.futureagi.com/docs/billing/concepts/what-you-are-billed-for): Turing Flash costs $1.00 per 1K calls, Small 2× that, Large 5×. 1 credit = $1. New accounts get 10 one-time credits at signup plus 10 on card verification, with no monthly grant. Observe tracing is free up to 1 GB/month, then $1.00/GB. The Developer plan ($0) is hard-capped at these allowances.

---------------------------------------------------------------------------------------------------

## 4. Dashboard: showing evals next to traces

There are three mechanisms. All were VERIFIED in source; nothing was verified against the live UI.

**(a) Local `evaluate()` inside a span emits an EVALUATOR child span. This costs nothing.** VERIFIED by run (`test_evalspan.py`): with `register(..., set_global_tracer_provider=True)`, calling `evaluate("faithfulness", ...)` inside a FITracer span produced a child span `eval.faithfulness` whose parent is the current span. Its attributes were `gen_ai.span.kind=EVALUATOR`, `gen_ai.evaluation.name=faithfulness`, `gen_ai.evaluation.score.value=1.0`, `gen_ai.evaluation.explanation='1/1 claims supported'` and `eval.faithfulness.latency_ms`. It uses `trace.get_tracer("fi.evals.evaluation")`, **the GLOBAL provider**, so without `set_global_tracer_provider=True` the span is silently dropped. Auto-enrichment is on by default (`fi.evals.otel.enrichment.is_auto_enrichment_enabled()` → True; turn it off with `disable_auto_enrichment()`). The span will appear in the trace tree. **UNVERIFIED** whether the Observe UI also lists it in its "Evals" column.
  You can also add the same attributes to your own GUARDRAIL or EVALUATOR span: `SpanAttributes.GEN_AI_EVALUATION_NAME / _SCORE_VALUE / _SCORE_LABEL / _EXPLANATION`.

**(b) Hosted eval explicitly attached to the current span** (VERIFIED `SP/fi/evals/evaluator.py` L165-296; costs credits):
```python
from fi.evals import Evaluator
ev = Evaluator()                                   # reads FI_API_KEY / FI_SECRET_KEY / FI_BASE_URL
with tracer.start_as_current_span("reply", fi_span_kind="llm") as s:
    ...
    ev.evaluate("context_adherence", {"output": reply, "context": sop},
                model_name="turing_flash", custom_eval_name="reply_context_adherence",
                trace_eval=True)
```
It sends `span_id` (the current span's id) and `custom_eval_name` to the backend. **Requirements, from the code:** `custom_eval_name` must be set, or it warns and skips. The current span must be recording. `project_name` is read from `trace.get_tracer_provider().resource`, the **global** provider, so `set_global_tracer_provider=True` is required, or it logs "Could not determine project_name ... Skipping trace_eval".

**(c) Server-side evals on every matching span**, configured in one of two ways:
  - **In code**: `register(project_type=ProjectType.EXPERIMENT, project_version_name="v1", eval_tags=[EvalTag(type=EvalTagType.OBSERVATION_SPAN, value=EvalSpanKind.LLM, eval_name=EvalName.CONTEXT_ADHERENCE, model=ModelChoices.TURING_FLASH, mapping={"output": "output.value", "context": "<span attr holding context>"}, custom_eval_name="ctx_adherence")])`. Constraints, VERIFIED in code: **EXPERIMENT only** (OBSERVE raises). **`mapping` is required for every required key**: VERIFIED with a stubbed network call, `EvalTag(... GROUNDEDNESS ...)` without mapping raises `ValueError: Required mapping field 'output' is missing`. Constructing an `EvalTag` makes a network call (`get_custom_eval_template`), so it fails offline and without keys. Duplicate `custom_eval_name` raises, and so does an existing config for the project. The docs example (https://docs.futureagi.com/docs/sdk/tracing/eval-tags) **omits `mapping`**. Trust the code: that example would raise.
  - **In the UI**: Observe → project → Evals → eval task (historic or continuous, with sampling), mapping evaluator inputs to span fields, e.g. `{"text": "output.value"}`. Results appear as an eval column in the trace and span lists. Tasks consume credits (https://docs.futureagi.com/docs/observe/guides/setup-evals). This is the least code for an OBSERVE project.

**Recommendation for this app:** keep `ProjectType.OBSERVE`. Use (a) for free per-turn local scores such as faithfulness, hallucination_score and one_line. If credits are available, also add a UI eval task (c) or call (b) for a few hosted checks (context_adherence, pii, prompt_injection, translation_accuracy) on LLM spans mapped to `output.value` / `input.value`.

---------------------------------------------------------------------------------------------------

## 5. Testing without network (VERIFIED by run, both variants)

Variant 1 goes through `register()` with no network and no keys. `span_exporter=` replaces the Future AGI exporter entirely:
```python
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from fi_instrumentation import register, FITracer
from fi_instrumentation.fi_types import ProjectType

mem = InMemorySpanExporter()
provider = register(project_name="test", project_type=ProjectType.OBSERVE,
                    span_exporter=mem, batch=False, verbose=False)   # SimpleSpanProcessor -> mem
tracer = FITracer(provider.get_tracer("test"))
... run code ...
spans = mem.get_finished_spans()   # assert span.attributes["gen_ai.span.kind"] == "LLM", etc.
provider.shutdown()
```
Variant 2 skips `register()` and uses the plain OTel SDK. This also works with FITracer:
```python
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
tp = TracerProvider(); tp.add_span_processor(SimpleSpanProcessor(mem))
tracer = FITracer(tp.get_tracer("test"))
```
Notes:
- `register()` calls `atexit.register(provider.shutdown)` every time. In tests, create one provider per session (a fixture), or use Variant 2.
- With Variant 2, the auto-OK status is not applied: status stays UNSET.
- Do not use `set_global_tracer_provider=True` in tests unless needed. The OTel global can only be set once per process, and later sets are ignored with a warning (standard OTel behaviour, not re-verified here). For the fi.evals EVALUATOR-span test, set the global once in a session fixture.
- Make the app's tracer injectable (pass in `tracer` or `provider`) so tests use Variant 1 or 2 and production uses the `register()` provider. When `FI_API_KEY` is absent, the app can skip `register()` and use a no-op or plain SDK provider: no exception is raised either way.
- Anthropic instrumentor tests: anthropic 2.x needs `httpx2.MockTransport` / `httpx2.Client` (`import httpx2`), not httpx.

---------------------------------------------------------------------------------------------------

## 6. Corrections to the hackathon guide's snippets

| Guide says | Correction |
|---|---|
| `pip install fi-instrumentation-otel traceai-openai` | Correct for OpenAI apps. This app needs `fi-instrumentation-otel` (+ `traceai-anthropic` if Anthropic is used). traceai-openai is useless because SIE calls go through the app's own HTTP wrapper. |
| `register(project_name=..., project_type=ProjectType.OBSERVE)` | Valid. Note that the default type is EXPERIMENT, `set_global_tracer_provider` defaults to False, the default processor is batch over HTTP, and `verbose` defaults to True (prints a banner). |
| `OpenAIInstrumentor().instrument(tracer_provider=provider)` | Correct. The Anthropic equivalent is `AnthropicInstrumentor().instrument(tracer_provider=provider)`. |
| (implied) manual spans via the OTel global tracer | Wrong: the global provider is not set. Use `FITracer(provider.get_tracer(__name__))` and `fi_span_kind=`. |
| (implied) `fi.span.kind`, `llm.model_name`, `llm.token_count.*` | The Python SDK 1.5.2 uses `gen_ai.span.kind`, `gen_ai.request.model` and `gen_ai.usage.input_tokens/output_tokens/total_tokens`. |
| `provider.shutdown()` before exit | Correct. In FastAPI, call it in the lifespan shutdown, because SIGTERM does not run atexit. |
| `pip install ai-evaluation` | Still works (1.1.0). The docs now say `agent-learning-kit`, but that package **cannot be installed** alongside fastapi>=0.165.2. Keep `ai-evaluation==1.1.0`. |
| `evaluate("faithfulness", output=..., context=...)` then `result.score, result.passed` | Correct API and fields. Note that it runs **locally** (word-overlap heuristic without `[nli]`), not on Future AGI's hosted models, and nothing is sent to the dashboard unless the global provider is set (section 4a). For a hosted judge, add `model="turing_flash"` and keys. Check `result.status` and `result.reason`: input errors come back as `score=0.0`, `status="completed"`. |
| Eval names like toxicity / PII / tone / prompt injection without a model | These are **not local**. They return `status="failed"`. Use `model="turing_flash"`, which needs keys and costs credits. |

---------------------------------------------------------------------------------------------------

## 7. Open questions (UNVERIFIED)
1. Does the Observe UI show `fi.evals` EVALUATOR child spans (`gen_ai.evaluation.*`) in its Evals column, or only as spans in the tree? This needs a live project.
2. What exactly does the hosted endpoint return without keys (401 vs silent drop)? The hosted API was not called.
3. Are legacy `llm.model_name` / `llm.token_count.*` / `fi.span.kind` still parsed by the backend for Python spans? The docs table lists them but does not say.
4. Required-input disagreements between the SDK `EvalMappingConfig` and the docs (e.g. toxicity `input` vs `output`, groundedness `input` vs `context`). The live backend registry (`get-evals`) is authoritative. Check it with keys, or let the cloud registry's aliasing handle it (it maps output↔input automatically).
5. Hackathon bonus: no official Future AGI page about a hackathon, "Future AGI Hacks" or a hackathon quickstart was found. `futureagi.com/hackathon`, `/hacks` and `docs.futureagi.com/docs/hackathon` all return 404, the docs index (`docs.futureagi.com/llms.txt`, 600 KB) has no hackathon entry, and a web search found nothing. Use the participant guide provided by the organizers.
6. Free-tier quota for trace volume in events: billing is per GB (1 GB/mo free), and the "per-event tariff [is] retired".

## Sources
- PyPI JSON: https://pypi.org/pypi/fi-instrumentation-otel/json , https://pypi.org/pypi/ai-evaluation/json , https://pypi.org/pypi/traceai-anthropic/json , https://pypi.org/pypi/agent-learning-kit/json
- Repos: https://github.com/future-agi/traceAI (python/README.md, python/fi_instrumentation/README.md, python/frameworks/anthropic/README.md), https://github.com/future-agi/ai-evaluation (now redirects to future-agi/agent-learning-kit)
- Docs: https://docs.futureagi.com/docs/sdk/tracing/semantic-conventions , /docs/sdk/evals/evaluate , /docs/sdk/tracing/eval-tags , /docs/observe/guides/setup-evals , /docs/observe/troubleshooting/no-traces-appearing , /docs/evaluation/builtin , /docs/billing/concepts/what-you-are-billed-for
- Installed source (v1.5.2 / 0.1.14 / 1.1.0) under `scratchpad/research/venv/lib/python3.12/site-packages/{fi_instrumentation,traceai_anthropic,fi/evals}`
- Test scripts and outputs: `scratchpad/research/{test_spans,test_nokeys,test_anth,test_evals,test_evalspan,test_evaltag}.py`, `types_dump.txt`, `local_metrics.txt`, `compile/out.txt`
