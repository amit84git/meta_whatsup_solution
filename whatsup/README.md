# WhatsUp — Multi-tenant WhatsApp Customer Messaging Platform

A production-ready, multi-tenant customer messaging platform that connects businesses to their customers over WhatsApp using the Meta WhatsApp Cloud API.

## Architecture Overview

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
                     (llama-server: Qwen3 0.6B (Redis pub/sub → WebSocket
                      Q4 + Nomic embeddings       → React agent dashboard)
                      + pgvector RAG lookup)
                                    │                     │
                                    └──────────┬──────────┘
                                               ▼
                                   Send reply via Meta Cloud API
                                               │
                                               ▼
                                        Customer (WhatsApp)
```

## Tech Stack

- **Reverse Proxy**: nginx (Alpine)
- **Frontend**: React + Vite + TypeScript, Tailwind CSS
- **Backend**: FastAPI (Python 3.12), Pydantic v2, SQLAlchemy 2.0 (async) + Alembic
- **Job Queue**: arq (async, Redis-backed)
- **Database**: PostgreSQL 16 with pgvector
- **Cache/Queue**: Redis 7
- **WhatsApp Integration**: Meta Cloud API (Graph API v23.0)
- **LLM Serving**: llama.cpp's llama-server with CPU-friendly quantized inference
  - Generation: Qwen3 0.6B (Q4_K_M)
  - Embeddings: Nomic Embed Text v1.5 (Q4_K_M, 768 dimensions)
- **Containerization**: Docker + Docker Compose

The inference containers use CPU-only defaults (2 LLM threads, 1 embedding thread) to avoid GPU requirements and limit host load. Override `LLM_THREADS` or `EMBED_THREADS` in `.env` to tune CPU usage.

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Python 3.12 (for local development)
- Node.js 18+ (for React development)

### Local Development Setup

1. Clone the repository and navigate to the project directory:

```bash
cd whatsup
```

2. Create environment files:

```bash
cp .env.example .env
cp docker-compose.override.yml.example docker-compose.override.yml
```

3. Create a Meta App:
   - Go to https://developers.facebook.com/
   - Create a new app for "Business Messaging"
   - Set up WhatsApp as a product
   - Get your `WEBHOOK_VERIFY_TOKEN`, `WEBHOOK_SECRET`, and `META_ACCESS_TOKEN`

4. Insert initial tenant record (before starting containers):
   - Update `.env` with your Meta credentials
   - The DB init script will be ready once you start

5. Start the stack:

```bash
docker compose up
```

6. Access the dashboard:
   - Frontend: http://localhost:5173
   - API: http://localhost:8000
   - ngrok tunnel (for Meta webhook): Run `ngrok http 80` and set webhook URL in Meta App settings

### Adding a New Tenant

No code deploy needed! Simply:

1. Get the tenant's Meta phone number ID, WABA ID, and access token
2. Encrypt the token using the `FERNET_KEY` from `.env`
3. Insert into the `tenants` table:

```sql
INSERT INTO tenants (name, meta_phone_number_id, meta_waba_id, access_token_encrypted, webhook_verify_token, plan, created_at)
VALUES ('Business Name', '1234567890', 'waba_id', '[encrypted_token]', 'verify_token', 'pro', NOW());
```

## Project Structure

```
whatsup/
├── backend/                 # FastAPI application
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py         # FastAPI app initialization
│   │   ├── config.py       # Configuration from env
│   │   ├── models.py       # Pydantic models
│   │   ├── database.py     # SQLAlchemy setup
│   │   ├── security.py     # Auth, encryption, validation
│   │   ├── routers/        # API endpoints
│   │   │   ├── webhook.py
│   │   │   ├── messages.py
│   │   │   ├── conversations.py
│   │   │   ├── agents.py
│   │   │   └── health.py
│   │   ├── schemas/        # Request/response schemas
│   │   ├── services/       # Business logic
│   │   └── dependencies.py # Shared dependencies
│   ├── worker/
│   │   ├── __init__.py
│   │   └── settings.py     # arq worker configuration
│   ├── migrations/         # Alembic migrations
│   ├── tests/              # Unit & integration tests
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/               # React application
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── hooks/
│   │   ├── utils/
│   │   ├── services/
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── package.json
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   └── Dockerfile
├── nginx/
│   ├── nginx.conf
│   └── Dockerfile
├── docker-compose.yml
├── docker-compose.override.yml.example
├── .env.example
└── README.md (this file)
```

## Multi-tenancy

Every table (except `tenants`) includes a `tenant_id` foreign key. Tenant isolation is enforced at:

1. **Query layer**: Automatic `tenant_id` filtering via SQLAlchemy session dependency
2. **Database layer**: PostgreSQL Row-Level Security (RLS) policies keyed on `app.tenant_id`
3. **Webhook routing**: Tenant resolved from `metadata.phone_number_id`
4. **Authentication**: JWT claims include `tenant_id` and `agent_id`

## Environment Variables

See `.env.example` for a complete reference. Key variables:

- `DATABASE_URL`: PostgreSQL connection string
- `REDIS_URL`: Redis connection string
- `FERNET_KEY`: Base64-encoded encryption key for storing Meta tokens
- `WEBHOOK_SECRET`: Meta app webhook secret
- `WEBHOOK_VERIFY_TOKEN`: Custom verification token
- `META_ACCESS_TOKEN`: Default tenant's Meta access token (for local testing)
- `LLM_API_URL`: llama-server endpoint (Qwen3 0.6B)
- `EMBED_API_URL`: llama-server embedding endpoint (Nomic Embed Text)

## Deployment to Contabo VPS

1. SSH into your VPS
2. Install Docker & Docker Compose
3. Clone the repo and configure `.env` with real values
4. Run `docker compose up -d`
5. Set up SSL certificates:
   - Use certbot with the ACME challenge or provide certs in `/etc/letsencrypt/live/yourdomain.com/`
   - nginx will auto-reload with HTTPS

## API Endpoints

### Webhook (Meta Cloud API)

- `GET /webhook` — Verification handshake
- `POST /webhook` — Inbound message handling

### REST API (requires JWT auth)

- `GET/POST /api/conversations` — List/search conversations
- `GET /api/conversations/{conversation_id}` — Get conversation detail
- `GET /api/conversations/{conversation_id}/messages` — Get message thread
- `POST /api/messages` — Send manual reply
- `PATCH /api/conversations/{conversation_id}` — Mark resolved/closed
- `GET/POST /api/agents` — List/manage agents
- `PATCH /api/agents/{agent_id}` — Update agent availability

### WebSocket

- `WS /ws/{tenant_id}` — Live inbox updates (requires JWT auth)

## Testing

Run the test suite:

```bash
cd backend
pytest tests/ -v
```

Coverage includes:

- Webhook signature validation
- Tenant resolution & isolation
- AI routing decision logic
- Message embedding & RAG lookup

## Troubleshooting

### Messages not receiving?

- Check webhook URL is publicly accessible (use ngrok for local testing)
- Verify `webhook_verify_token` and `webhook_secret` match Meta App settings
- Check backend logs: `docker compose logs backend`

### AI responses not generating?

- Ensure llama-server containers are running: `docker compose logs llm embed`
- Verify models are downloaded (check named volume)
- Check Redis job queue: Use `redis-cli` to inspect arq jobs

### Agent not receiving escalations?

- WebSocket connection must use correct JWT token
- Check Redis pub/sub is working: `redis-cli PUBSUB CHANNELS`

## License

MIT

## Support

For issues or questions, check the logs:

```bash
docker compose logs -f backend      # Backend API logs
docker compose logs -f worker       # Job processing logs
docker compose logs -f frontend     # Frontend build logs
```
