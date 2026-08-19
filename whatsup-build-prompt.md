# Build prompt: WhatsUp — multi-tenant WhatsApp customer messaging platform

Copy everything below into Claude Code (or another coding agent) as the task brief.

---

## Objective

Build a production-ready, **multi-tenant** customer messaging platform called **WhatsUp** that connects businesses to their customers over WhatsApp using the **Meta WhatsApp Cloud API**. Each business ("tenant") has its own WhatsApp Business phone number, its own agents, and its own conversation data, fully isolated by `tenant_id`. The platform stores every message, generates AI draft/auto replies with a locally hosted Gemma 3 model, routes conversations to either AI or a human agent, and sends replies back through the Cloud API. Deploy the whole stack with Docker Compose on a Contabo VPS so it is easy to spin up, test, and move between environments.

Reference documentation for the Cloud API integration: https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started.md

## Architecture

```
Customer (WhatsApp)
   │
   ▼
Meta Cloud API  ──webhook──▶  nginx  ──▶  FastAPI (webhook receiver)
                                              │
                                              ▼
                                   Redis (arq job queue)
                                              │
                                              ▼
                                        arq worker
                                    ┌──────────┴──────────┐
                                    ▼                     ▼
                          AI response path        Human agent path
                     (llama-server: Gemma 3   (Redis pub/sub → WebSocket
                      + bge-m3 embeddings         → React agent dashboard)
                      + pgvector RAG lookup)
                                    │                     │
                                    └──────────┬──────────┘
                                               ▼
                                   Send reply via Meta Cloud API
                                               │
                                               ▼
                                        Customer (WhatsApp)
```

nginx also serves the built React app and reverse-proxies `/api` to FastAPI and `/ws` to the WebSocket endpoint.

## Tech stack (pin these)

- **Reverse proxy**: nginx (Alpine image)
- **Frontend**: React + Vite + TypeScript, Tailwind CSS
- **Backend**: FastAPI (Python 3.12), Pydantic v2, SQLAlchemy 2.0 (async) + Alembic migrations
- **Job queue**: `arq` (async, Redis-backed) — do not use Celery, keep it lightweight
- **Database**: PostgreSQL 16 with the `pgvector` extension (use the `pgvector/pgvector:pg16` image)
- **Cache / queue / pub-sub**: Redis 7
- **WhatsApp integration**: Meta Cloud API (Graph API v23.0)
- **LLM serving**: `llama.cpp`'s `llama-server` (NOT Ollama — keep the footprint minimal), running:
  - Generation: `google/gemma-3-4b-it-GGUF` (Q4_K_M quantization)
  - Embeddings: `BAAI/bge-m3-GGUF` (Q4_K_M quantization), served on a separate port with `--embedding`
- **Containerization**: Docker + Docker Compose

## Multi-tenancy requirements (critical — build this first)

- A single Meta App/webhook endpoint serves all tenants. Every inbound webhook payload is routed to a tenant by looking up `metadata.phone_number_id` in the `tenants` table.
- Every table except `tenants` itself must carry a `tenant_id` foreign key (`contacts`, `conversations`, `messages`, `agents`, `message_embeddings`).
- Enforce tenant isolation at the query layer with a reusable dependency/helper that injects `tenant_id` into every query — never trust a `tenant_id` passed from the client without deriving it from the authenticated session or the webhook payload.
- Add Postgres Row-Level Security (RLS) policies on all tenant-scoped tables as defense-in-depth, keyed on a `current_setting('app.tenant_id')` session variable set per request.
- Each tenant's Meta access token must be stored encrypted at rest (use `cryptography.fernet` with a key from an environment variable, not plaintext in the DB).
- Onboarding a new tenant should require only inserting a row into `tenants` (name, `meta_phone_number_id`, `meta_waba_id`, encrypted access token, plan) — no code deploy or restart needed.

## Database schema (Alembic migration, initial version)

- `tenants`: id (uuid pk), name, meta_phone_number_id (unique), meta_waba_id, access_token_encrypted, webhook_verify_token, plan, created_at
- `contacts`: id (uuid pk), tenant_id (fk), wa_id, display_name, created_at — unique on (tenant_id, wa_id)
- `conversations`: id (uuid pk), tenant_id (fk), contact_id (fk), status (enum: `ai_handled`, `escalated`, `closed`), assigned_agent_id (nullable fk), created_at, updated_at
- `messages`: id (uuid pk), tenant_id (fk), conversation_id (fk), direction (enum: `in`, `out`), message_type, content (text), wamid, status (enum: `sent`, `delivered`, `read`, `failed`), created_at
- `agents`: id (uuid pk), tenant_id (fk), name, email, is_available (bool), created_at
- `message_embeddings`: id (uuid pk), tenant_id (fk), message_id (fk), embedding (`vector(1024)`), created_at — with an HNSW index on `embedding`

## FastAPI backend requirements

1. **Webhook endpoints** (`/webhook`):
   - `GET /webhook` — Meta's verification handshake (`hub.mode`, `hub.verify_token`, `hub.challenge`), matched per tenant via `webhook_verify_token`.
   - `POST /webhook` — validate the `X-Hub-Signature-256` header against the tenant's app secret before processing anything. Resolve tenant from `metadata.phone_number_id`. Persist the inbound message and enqueue an arq job. Return `200` immediately — do not block on AI inference inside the request handler.
2. **arq worker**:
   - Fetches conversation history + relevant `message_embeddings` (top-k pgvector similarity search) to build a RAG context window.
   - Calls the Gemma 3 `llama-server` (`/v1/chat/completions`, OpenAI-compatible) for a draft reply or summary.
   - Applies a routing rule: escalate to a human agent if the message contains an explicit request for a human, if sentiment/complaint signals are detected, or if the AI response confidence is below a configurable threshold. Otherwise auto-send the AI reply.
   - On escalation, publish a Redis pub/sub event; a WebSocket endpoint pushes it to the connected agent dashboard.
   - Sends the final reply via `POST https://graph.facebook.com/v23.0/{phone_number_id}/messages` using the tenant's decrypted access token, and logs the outbound message.
3. **REST API for the dashboard**: list conversations (scoped to tenant + optionally agent), get conversation detail/messages, send a manual reply, mark conversation resolved, list/manage agents, tenant-scoped auth (JWT with `tenant_id` and `agent_id` claims).
4. **WebSocket endpoint** (`/ws/{tenant_id}`) for live inbox updates to the React dashboard, authenticated the same way as the REST API.
5. Structured logging, health check endpoint (`/healthz`) that checks DB, Redis, and both `llama-server` instances.

## React frontend requirements

- Login screen (JWT auth) scoped to a tenant.
- Inbox view: list of conversations with status badges (AI-handled / escalated / closed), live-updating via WebSocket.
- Conversation detail view: message thread, manual reply box, "take over from AI" / "resolve" actions.
- Basic tenant settings page: view/update phone number config, invite agents.
- Tailwind for styling, no component library dependency beyond what's needed.

## Docker Compose setup (build this for local + VPS use)

Produce a `docker-compose.yml` with these services, plus a `.env.example` documenting every variable:

- `nginx` — reverse proxy, serves the built React app, proxies `/api` → `backend`, `/ws` → `backend`, `/webhook` → `backend`; terminates TLS via mounted certs (support both local self-signed for testing and certbot-issued certs for the VPS)
- `frontend` — multi-stage build: Node build stage producing static assets, copied into the nginx image (do not ship a Node runtime container to production)
- `backend` — FastAPI app (Uvicorn/Gunicorn), depends on `postgres`, `redis`, `llm`, `embed`
- `worker` — same image as `backend`, runs `arq worker.WorkerSettings`, depends on the same services
- `postgres` — `pgvector/pgvector:pg16`, named volume for data, init script that enables the `vector` extension
- `redis` — `redis:7-alpine`, named volume with AOF persistence enabled
- `llm` — `llama-server` serving Gemma 3 (Q4_K_M GGUF), exposed only on the internal Docker network (not published to the host)
- `embed` — `llama-server` serving bge-m3 in `--embedding` mode, internal network only

Requirements for the Dockerfiles:
- Multi-stage builds everywhere to keep images small.
- The `llm`/`embed` images should build `llama.cpp` from source (or use an official llama.cpp release image if available) and pull the GGUF weights via `-hf` at container start, cached in a named volume so re-creating the container doesn't re-download weights.
- Everything must run with `docker compose up` on a fresh Contabo VPS with only Docker + Docker Compose installed — no manual host setup beyond DNS pointing at the VPS and `.env` being filled in.
- Include a `docker-compose.override.yml.example` for local development (hot reload for FastAPI/React, published ports for Postgres/Redis for local debugging).

## Non-functional requirements

- Target load: ~1000 messages/day across all tenants combined — no need to over-engineer for high concurrency, but the job queue and webhook ack pattern should not block under bursty traffic.
- All secrets (DB password, Redis password, Fernet key, Meta app secret) come from environment variables, never hardcoded.
- Include a `README.md` with: architecture summary, first-time setup steps (create a Meta app, get the webhook verify token, add a tenant row), how to run locally, how to deploy to a Contabo VPS, and how to add a new tenant.
- Include basic automated tests: webhook signature validation, tenant resolution, and the AI routing decision logic.

## Deliverable checklist

- [ ] Alembic migration creating the full schema with RLS policies
- [ ] FastAPI app with webhook, REST, and WebSocket endpoints
- [ ] arq worker with AI response + routing logic
- [ ] React dashboard (inbox + conversation view + settings)
- [ ] `docker-compose.yml` + Dockerfiles for every service
- [ ] `.env.example` with every required variable documented
- [ ] `README.md` covering setup, local dev, and Contabo VPS deployment
- [ ] Minimal test suite for webhook auth, tenant routing, and AI escalation logic
