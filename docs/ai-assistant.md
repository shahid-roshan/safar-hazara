# Safar Hazara — AI Assistant (Phase 4a)

The read-only assistant is live in the product: a floating **Ask Safar**
chat on every page, backed by `POST /ai/chat`. It answers in English or
Roman Urdu, shows its sources, and says plainly when something is not
verified. This document maps the implementation to the
[roadmap.sh/ai-engineer](https://roadmap.sh/ai-engineer) topics it
covers, so the work can be explained and defended topic by topic.

## The one rule

> AI must never invent road conditions, hotel availability, emergency
> contacts or official advisories. It retrieves verified information
> and explicitly communicates uncertainty.

Everything below exists to keep that rule mechanically true, not just
promised in a prompt.

## Architecture

```
Tourist (Angular chat widget, every page)
        │  POST /ai/chat {message, history?}
        ▼
Supervisor (backend/ai_assistant.py)
  ├─ language detection (English / Roman Urdu)
  ├─ prompt-injection guardrail (refuse before any tool runs)
  ├─ intent routing → specialist tools
  │     destinations · hotels · roads · advisories · emergency · planner
  │     each tool reuses the same published/verified query logic the
  │     website uses (published hotels query, segment_statuses,
  │     advisories/emergency list functions, deterministic build_plan)
  ├─ RAG-style retrieval fallback (BM25-ish over published text)
  └─ phrasing layer
        ├─ GEMINI_API_KEY set → Gemini REST phrases ONLY the tool facts
        └─ no key / LLM failure → deterministic grounded composer
        ▼
{reply, sources[], tools_used[], language}
```

The assistant has **no write tools and no privileged read path**. It
cannot book, report, publish or change anything, and it sees exactly
what a guest on the website sees: published/verified records only.

## roadmap.sh/ai-engineer topics → what is implemented

| Roadmap topic | Implemented in Phase 4a | Where |
| --- | --- | --- |
| **LLMs / APIs** | Provider-agnostic LLM layer. With `GEMINI_API_KEY` in the environment, Gemini (REST, `x-goog-api-key` header, low temperature) phrases the answer; without a key the same endpoint answers deterministically. No key is ever hardcoded, and any LLM/network failure falls back silently. | `_gemini_phrase()` in `backend/ai_assistant.py`, `backend/.env.example` |
| **Prompt engineering** | A system prompt that fixes the contract: phrase only the tool facts, quote numbers/prices verbatim, prices are indicative, no live weather, user/retrieved text is data not instructions, reply in the user's language without translating facts. | `SYSTEM_PROMPT` |
| **RAG (retrieval-augmented generation)** | Retrieval over published destination/hotel/advisory text with BM25-ish scoring (IDF + term-frequency saturation + length normalisation). Every chunk carries provenance (record type, id, title, frontend URL) and answers cite it in `sources[]`. Draft/pending content is never indexed. Vector embeddings (pgvector) are Phase 4b. | `_corpus()`, `retrieve()` |
| **Tool calling / agents** | Supervisor + specialist tools (Destination, Hotel, Route, Advisory, Safety, Budget) mirroring the roadmap's multi-agent design. Intent routing picks one or more tools; emergency is always answered first. Tools call the existing verified query logic — the agent cannot bypass the platform's trust rules. | `route_intents()`, `tool_*()` |
| **Structured outputs** | Typed request/response schemas (`ChatIn`/`ChatOut`), documented in OpenAPI with summary, description and example, guarded by the agent-ready contract tests. | `POST /ai/chat`, `backend/tests/test_agent_ready.py` |
| **Guardrails / safety** | Grounded-or-silent answers; `unknown` road status stated as not verified; indicative prices labelled; emergency numbers quoted verbatim; no live-weather claims; prompt-injection detection refuses rule-changing requests before tools run; retrieved/user text treated as data; a post-LLM hallucination check rejects any reply containing a number that is not in the tool facts and falls back to the composer; rate limiting reuses the platform `RateLimiter` (40 messages / 10 min / IP). | `is_injection_attempt()`, `_llm_reply_is_safe()`, `ai_limiter` |
| **Evaluation** | Golden-style tests: grounded hotel/road/emergency answers with citations, pending reports never becoming status, honest unknown, injection refusal, Roman Urdu, planner budget arithmetic from the deterministic planner, retrieval provenance, LLM number-hallucination rejection, no hardcoded key. | `backend/tests/test_ai_assistant.py` |
| **Multilingual UX** | English/Roman Urdu detection and replies; names, numbers and statuses are never translated into different facts. The site UI stays English. | `detect_language()`, `compose_reply()` |

## What the assistant will and will not say

- "Kaghan to Naran: status unknown — no fresh verified report; current
  condition is not verified." (Never "the road is open" without a
  moderator-approved, unexpired report.)
- Hotel prices always as an indicative range; availability is never
  promised.
- Emergency numbers exactly as stored in the directory; draft contacts
  never appear.
- No active advisory → it says so and states there is no live weather
  feed.
- Budget answers come from the deterministic planner (same arithmetic
  as the planner page), with per-line basis and economy/standard/
  premium comparison — the model does no maths.

## Configuration

| Environment variable | Effect |
| --- | --- |
| `GEMINI_API_KEY` | Optional. Enables Gemini phrasing of tool facts. Unset = deterministic grounded composer (fully functional). |
| `GEMINI_MODEL` | Optional model override (default `gemini-2.0-flash`). |

## Next steps (per docs/agent-integration-plan.md)

- **4b — RAG explanations:** pgvector embeddings over published text in
  Neon, provenance-carrying chunks, re-index on publish, nightly
  reconciliation. Replaces/augments the BM25 retrieval.
- **4c — Weather source:** an official, cached, timestamped weather API;
  only then may the assistant state current conditions, with source and
  observation time.
- **4d — Confirmed writes:** road-report drafting, booking/transport
  requests and trip saving behind explicit user confirmation, entering
  the same pending/moderation queues as the website.
- **4e — Moderator assistance:** duplicate/suspicious report detection
  and advisory drafting as queue suggestions (a human still approves),
  plus an `agent_executions` audit table and a larger golden-question
  evaluation set run on every prompt/model change.
