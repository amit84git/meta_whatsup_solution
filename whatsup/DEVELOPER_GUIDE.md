# WhatsUp Developer Quick Reference

## Common Commands

### Docker Compose
```bash
# Start all services
docker compose up -d

# Stop all services
docker compose down

# View logs (all services)
docker compose logs -f

# View logs (specific service)
docker compose logs -f backend

# Run command in container
docker compose exec backend python -c "..."

# Rebuild images
docker compose build
```

### Database
```bash
# Connect to database
docker compose exec postgres psql -U whatsup -d whatsup

# Run migrations
docker compose exec backend alembic -c alembic/alembic.ini upgrade head

# Create new migration
docker compose exec backend alembic -c alembic/alembic.ini revision -m "description"

# View migration status
docker compose exec backend alembic -c alembic/alembic.ini current
```

### Testing
```bash
# Run all tests
docker compose exec backend pytest -v

# Run specific test file
docker compose exec backend pytest tests/test_security.py -v

# Run with coverage
docker compose exec backend pytest --cov=app tests/
```

### Development
```bash
# Install new Python package
docker compose exec backend pip install package_name
# Then update requirements.txt

# Access React dev server
http://localhost:5173

# Access API docs
http://localhost:8000/docs

# Access Redis CLI
docker compose exec redis redis-cli
```

---

## API Endpoints Reference

### Authentication
```
POST /api/auth/login
  Body: { tenant_id, email, password }
  Returns: { access_token, token_type, tenant_id, agent_id }

POST /api/auth/refresh
  Headers: Authorization: Bearer {token}
  Returns: { access_token, token_type }
```

### Conversations
```
GET /api/conversations?status_filter=ai_handled&limit=20&offset=0
  Returns: [{ id, contact, status, assigned_agent, message_count, created_at, updated_at }]

GET /api/conversations/{id}
  Returns: { ...conversation, messages: [...] }

PATCH /api/conversations/{id}
  Body: { status, notes }

POST /api/conversations/{id}/messages
  Body: { content, message_type: "text" }
```

### Agents
```
GET /api/agents?available_only=false
  Returns: [{ id, name, email, is_available }]

POST /api/agents
  Body: { name, email }

PATCH /api/agents/{id}
  Body: { is_available, name, email }

DELETE /api/agents/{id}
```

### Health
```
GET /healthz
  Returns: { status, database, redis, llm, embeddings }
```

### Webhook (Incoming)
```
GET /webhook?hub.mode=subscribe&hub.challenge=...&hub.verify_token=...
  Response: hub.challenge value

POST /webhook
  Headers: X-Hub-Signature-256: sha256={signature}
  Body: Meta Webhook payload
```

### WebSocket
```
WS /ws/{tenant_id}?token={jwt_token}
  Broadcast: { type: "message|escalation|conversation_update", ... }
```

---

## Environment Variables

### Essential
```
# Meta API
META_APP_SECRET          # For webhook signature validation
WEBHOOK_VERIFY_TOKEN     # Custom verification token
META_ACCESS_TOKEN        # Tenant's Meta token (encrypted in DB)

# Security
FERNET_KEY              # Base64-encoded key for encryption
SECRET_KEY              # JWT signing secret

# Database
DATABASE_URL            # PostgreSQL async connection string
DB_PASSWORD             # DB user password

# Redis
REDIS_URL               # Redis connection string
REDIS_PASSWORD          # Redis password

# LLM
LLM_API_URL            # Qwen3 0.6B server URL
EMBED_API_URL          # Nomic Embed Text server URL
```

### Optional
```
ENVIRONMENT            # development | staging | production
DEBUG                  # true | false
AUTO_MIGRATE          # true | false (auto-run migrations)
CORS_ORIGINS          # Comma-separated allowed origins
LOG_LEVEL             # DEBUG | INFO | WARNING | ERROR
```

---

## Database Schema Quick Reference

```sql
-- Tenants (root, not tenant-scoped)
tenants:
  - id (UUID, PK)
  - name, meta_phone_number_id, meta_waba_id
  - access_token_encrypted, webhook_verify_token
  - plan (free|pro|enterprise)
  - created_at, updated_at

-- All others are tenant-scoped (have tenant_id FK)

contacts:
  - id, tenant_id (FK), wa_id, display_name, metadata

agents:
  - id, tenant_id (FK), name, email, is_available

conversations:
  - id, tenant_id (FK), contact_id (FK)
  - status (ai_handled|escalated|closed)
  - assigned_agent_id (FK, nullable)

messages:
  - id, tenant_id (FK), conversation_id (FK)
  - direction (in|out), message_type
  - content, wamid, status (sent|delivered|read|failed)

message_embeddings:
  - id, tenant_id (FK), message_id (FK)
  - embedding (vector(768), Nomic Embed Text; nullable for legacy records)
  - embedding_bge_m3_legacy (retained 1024-dimensional BGE-M3 vectors)
```

---

## File Organization by Layer

### API Layer (`/routers`)
- `webhook.py` - Incoming messages
- `conversations.py` - CRUD + messaging
- `agents.py` - Team management
- `auth.py` - Authentication
- `ws.py` - Real-time updates
- `health.py` - Monitoring

### Business Logic (`/worker`)
- `tasks.py` - AI processing, routing, API calls

### Data Layer
- `models.py` - ORM definitions
- `database.py` - SQLAlchemy setup
- `schemas.py` - Validation schemas

### Cross-Cutting (`/dependencies`)
- `dependencies.py` - Auth, tenant context, validation

### Configuration
- `config.py` - Settings from env
- `security.py` - Encryption, JWT, signatures

---

## Common Development Tasks

### Add New API Endpoint
1. Create schema in `schemas.py`
2. Create router function in `routers/new_feature.py`
3. Add router to `app.include_router()` in `main.py`
4. Test with `pytest`

### Add New Database Model
1. Define model in `models.py` with `tenant_id` FK
2. Create Alembic migration: `alembic -c alembic/alembic.ini revision -m "name"`
3. Write migration in `alembic/versions/`
4. Run: `docker compose exec backend alembic -c alembic/alembic.ini upgrade head`

### Modify Worker Logic
1. Edit `worker/tasks.py`
2. Test: `docker compose exec worker python -m pytest`
3. Worker auto-restarts if watching

### Add Frontend Page
1. Create component in `src/pages/`
2. Add route in `App.tsx`
3. Use `useAuth()` for auth context
4. Call API via axios: `/api/endpoint`

---

## Debugging Tips

### View Database State
```bash
docker compose exec postgres psql -U whatsup -d whatsup
# Then: SELECT * FROM conversations;
```

### Check Job Queue
```bash
docker compose exec redis redis-cli
# Then: LRANGE arq:queue 0 -1
```

### Trace Message Flow
```bash
# Watch backend logs
docker compose logs -f backend | grep "message\|escalat"

# Watch worker logs
docker compose logs -f worker
```

### Test Webhook Locally
```bash
# Start ngrok
ngrok http 80

# In Meta console, set webhook URL to ngrok URL
# Send test message from WhatsApp

# Check logs
docker compose logs -f backend | grep "webhook\|message"
```

---

## Performance Optimization

### Database
- Indexes on `(tenant_id, status)`, `created_at`
- HNSW index on embeddings for fast similarity search
- Connection pooling: 20 pool size, 0 overflow

### Redis
- AOF persistence enabled
- Key expiration for temporary data
- Pub/sub for scalable real-time updates

### LLM
- Model cached in Docker volume
- Context window limited to last 5 messages
- Top-k RAG limited to 5 results

### Frontend
- Vite for fast dev rebuild
- Lazy loading for routes
- Gzip compression on nginx

---

## Troubleshooting Checklist

| Issue | Solution |
|-------|----------|
| "Port already in use" | Change port in docker-compose or kill existing container |
| "Database connection refused" | Wait for postgres health check to pass |
| "LLM not responding" | Wait for the quantized models to download on first start |
| "WebSocket connection failed" | Verify JWT token in query param, check CORS |
| "Webhook signature invalid" | Verify META_APP_SECRET matches Meta console |
| "No messages appear" | Check webhook URL is public; use ngrok for local |
| "Escalations not appearing" | Verify Redis connection; check agent availability |

---

## Resources

- [FastAPI Docs](https://fastapi.tiangolo.com/)
- [React Docs](https://react.dev/)
- [PostgreSQL Docs](https://www.postgresql.org/docs/)
- [Docker Docs](https://docs.docker.com/)
- [Meta WhatsApp API](https://developers.facebook.com/docs/whatsapp)
- [arq Documentation](https://arq-docs.helpmanual.io/)
- [llama.cpp](https://github.com/ggerganov/llama.cpp)

---

**Last Updated**: 2024

**Version**: 0.1.0
