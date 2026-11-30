# WhatsUp Deployment Guide

This guide covers deploying WhatsUp to different environments: local development, staging, and production.

## Prerequisites

All deployments require:
- Docker & Docker Compose (version 1.29+)
- A Meta WhatsApp Business Account with API credentials
- PostgreSQL 16+ connection details (for external database)
- Redis 7+ (optional, can use Docker)

## Local Development

### 1. Clone & Setup

```bash
git clone <repo>
cd whatsup
cp .env.example .env
```

### 2. Configure Environment

Edit `.env` with your values:
```bash
# Meta WhatsApp Configuration
META_APP_ID=123456789
META_APP_SECRET=your_app_secret
WEBHOOK_VERIFY_TOKEN=your_custom_token
META_ACCESS_TOKEN=your_access_token

# Security
FERNET_KEY=$(python -c "import base64; from cryptography.fernet import Fernet; print(base64.urlsafe_b64encode(Fernet.generate_key()).decode())")
SECRET_KEY=your_jwt_secret_key

# Database
DB_PASSWORD=dev_password
DATABASE_URL=postgresql+asyncpg://whatsup:dev_password@postgres:5432/whatsup

# Redis
REDIS_PASSWORD=dev_redis_password
REDIS_URL=redis://:dev_redis_password@redis:6379/0
```

### 3. Start Services

```bash
# Copy local development overrides
cp docker-compose.override.yml.example docker-compose.override.yml

# Start all services
docker compose up -d

# Watch logs
docker compose logs -f backend

# Run migrations
docker compose exec backend alembic -c alembic/alembic.ini upgrade head
```

When migrating a database with existing BGE-M3 vectors, the migration retains them in `embedding_bge_m3_legacy`. RAG uses the new 768-dimensional Nomic vectors; historical messages are not automatically re-embedded, so the new vector index fills as messages are processed.

After backing up and confirming the legacy vectors are no longer needed, reclaim their storage with `ALTER TABLE message_embeddings DROP COLUMN embedding_bge_m3_legacy;`.

### 4. Create Test Data

```bash
# SSH into database
docker compose exec postgres psql -U whatsup -d whatsup

# Create test tenant
INSERT INTO tenants (name, meta_phone_number_id, meta_waba_id, access_token_encrypted, webhook_verify_token, plan)
VALUES ('Test Business', '1234567890', 'waba_id_123', '[encrypted_token]', 'test_verify_token', 'pro');

# Create test agent
INSERT INTO agents (tenant_id, name, email, is_available)
SELECT id, 'Test Agent', 'agent@example.com', true FROM tenants WHERE name = 'Test Business';
```

### 5. Access Dashboard

- Frontend: http://localhost:5173
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs

### 6. Setup ngrok for Webhooks (Local Testing)

```bash
# Install ngrok
npm install -g ngrok

# Start ngrok
ngrok http 80

# Copy the forwarding URL (e.g., https://abc123.ngrok.io)

# In Meta App Console:
# 1. Go to WhatsApp > Configuration
# 2. Set Webhook URL: https://abc123.ngrok.io/webhook
# 3. Set Verify Token: use your WEBHOOK_VERIFY_TOKEN
# 4. Subscribe to message events
```

## Production Deployment (Contabo VPS)

### 1. VPS Setup

```bash
# SSH into VPS
ssh root@your_vps_ip

# Update system
apt-get update && apt-get upgrade -y

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh

# Install Docker Compose
curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
chmod +x /usr/local/bin/docker-compose

# Add docker group
usermod -aG docker $USER
```

### 2. Clone Project

```bash
cd /opt
git clone <repo> whatsup
cd whatsup
```

### 3. Configure Environment

```bash
# Create .env for production
cat > .env << 'EOF'
ENVIRONMENT=production
DEBUG=false
AUTO_MIGRATE=true

# Meta WhatsApp
META_APP_ID=your_app_id
META_APP_SECRET=your_app_secret
WEBHOOK_VERIFY_TOKEN=$(openssl rand -hex 16)
META_ACCESS_TOKEN=your_token

# Security (generate these!)
FERNET_KEY=$(python3 -c "import base64; from cryptography.fernet import Fernet; print(base64.urlsafe_b64encode(Fernet.generate_key()).decode())")
SECRET_KEY=$(openssl rand -hex 32)

# Database
DB_PASSWORD=$(openssl rand -hex 16)
DATABASE_URL=postgresql+asyncpg://whatsup:${DB_PASSWORD}@postgres:5432/whatsup

# Redis
REDIS_PASSWORD=$(openssl rand -hex 16)
REDIS_URL=redis://:${REDIS_PASSWORD}@redis:6379/0

# Domain & SSL
DOMAIN=your.domain.com
LETSENCRYPT_EMAIL=admin@your.domain.com
EOF

# Keep a secure backup
cp .env /root/.whatsup-env.backup
chmod 600 /root/.whatsup-env.backup
```

### 4. Setup SSL Certificates

```bash
# Install certbot
apt-get install certbot -y

# Generate certificates (standalone mode)
certbot certonly --standalone \
  -d your.domain.com \
  -d www.your.domain.com \
  --email admin@your.domain.com \
  --agree-tos \
  --non-interactive

# Create nginx cert directory and link certs
mkdir -p ./nginx/certs
ln -s /etc/letsencrypt/live/your.domain.com/fullchain.pem ./nginx/certs/fullchain.pem
ln -s /etc/letsencrypt/live/your.domain.com/privkey.pem ./nginx/certs/privkey.pem
```

### 5. Configure DNS

Update your DNS provider (Cloudflare, Route53, etc.):
```
A record: your.domain.com → VPS_IP_ADDRESS
CNAME: www.your.domain.com → your.domain.com
```

### 6. Start Services

```bash
# Build and start
docker compose build
docker compose up -d

# Run migrations
docker compose exec backend alembic -c alembic/alembic.ini upgrade head

# Check status
docker compose ps

# View logs
docker compose logs -f backend worker nginx
```

### 7. Create Initial Tenant

```bash
# Access database container
docker compose exec postgres psql -U whatsup -d whatsup

# Create tenant
INSERT INTO tenants (name, meta_phone_number_id, meta_waba_id, access_token_encrypted, webhook_verify_token, plan)
VALUES ('Your Business', '1234567890', 'waba_id', '[encrypted_token]', 'webhook_token', 'pro');

# Verify
SELECT * FROM tenants;
```

### 8. Setup Systemd Service (Auto-start)

```bash
# Create systemd service
cat > /etc/systemd/system/whatsup.service << 'EOF'
[Unit]
Description=WhatsUp Docker Compose Service
Requires=docker.service
After=docker.service
BindsTo=docker.service

[Service]
Type=oneshot
WorkingDirectory=/opt/whatsup
ExecStart=/usr/local/bin/docker-compose up -d
ExecStop=/usr/local/bin/docker-compose down
RemainAfterExit=yes
StandardOutput=journal

[Install]
WantedBy=multi-user.target
EOF

# Enable and start
systemctl enable whatsup.service
systemctl start whatsup.service
```

### 9. Setup SSL Auto-Renewal

```bash
# Create renewal hook script
cat > /etc/letsencrypt/renewal-hooks/post/whatsup-reload.sh << 'EOF'
#!/bin/bash
cd /opt/whatsup
docker compose exec -T nginx nginx -s reload
EOF

chmod +x /etc/letsencrypt/renewal-hooks/post/whatsup-reload.sh

# Test renewal
certbot renew --dry-run
```

### 10. Configure Firewall

```bash
ufw enable
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp    # SSH
ufw allow 80/tcp    # HTTP
ufw allow 443/tcp   # HTTPS
```

### 11. Monitor and Backup

```bash
# Create backup script
cat > /opt/whatsup/backup.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/backups/whatsup-$(date +%Y%m%d-%H%M%S)"
mkdir -p $BACKUP_DIR

# Backup database
docker compose exec -T postgres pg_dump -U whatsup whatsup > $BACKUP_DIR/db.sql

# Backup Redis
docker compose exec -T redis redis-cli --rdb $BACKUP_DIR/dump.rdb

# Compress
tar -czf $BACKUP_DIR.tar.gz $BACKUP_DIR/
rm -rf $BACKUP_DIR

# Keep last 7 days
find /backups -name 'whatsup-*.tar.gz' -mtime +7 -delete
EOF

chmod +x /opt/whatsup/backup.sh

# Schedule daily backups at 2 AM
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/whatsup/backup.sh") | crontab -
```

## Health Checks & Monitoring

### Manual Health Check

```bash
# Check all services
curl https://your.domain.com/healthz
```

Expected response:
```json
{
  "status": "ok",
  "database": "ok",
  "redis": "ok",
  "llm": "ok",
  "embeddings": "ok"
}
```

### View Logs

```bash
# Real-time logs
docker compose logs -f

# Specific service
docker compose logs -f backend

# Last 100 lines
docker compose logs --tail=100 worker
```

## Updating to Latest Version

```bash
cd /opt/whatsup
git pull origin main
docker compose build
docker compose up -d
docker compose exec backend alembic -c alembic/alembic.ini upgrade head
```

## Troubleshooting

### Database Connection Issues

```bash
# Check database container logs
docker compose logs postgres

# Verify connection
docker compose exec backend python -c "from app.database import engine; print('DB OK')"
```

### Webhook Not Receiving Messages

1. Check webhook logs:
```bash
docker compose logs backend | grep webhook
```

2. Verify signature validation:
   - Ensure META_APP_SECRET matches Meta Console
   - Check WEBHOOK_VERIFY_TOKEN in database

3. Test webhook manually:
```bash
curl -X POST https://your.domain.com/webhook \
  -H "X-Hub-Signature-256: sha256=$(echo -n 'test' | openssl dgst -sha256 -hmac 'secret' -hex | cut -d' ' -f2)" \
  -H "Content-Type: application/json" \
  -d '{"object":"whatsapp_business_account","entry":[{"id":"123","changes":[{"value":{"messaging_product":"whatsapp","metadata":{"phone_number_id":"123456"}}}]}]}'
```

### Memory Issues

```bash
# Check resource usage
docker stats

# Increase container limits in docker-compose.yml:
services:
  backend:
    deploy:
      resources:
        limits:
          memory: 2G
```

### LLM/Embedding Service Not Starting

```bash
# Check llama-server logs
docker compose logs llm embed

# Quantized models download on first run; allow time for the initial download
# Monitor volume:
docker volume inspect whatsup_llm_models
```

## Disaster Recovery

### Database Restoration

```bash
# Restore from backup
docker compose exec -T postgres psql -U whatsup whatsup < backup.sql

# Verify
docker compose exec postgres psql -U whatsup -d whatsup -c "SELECT count(*) FROM tenants;"
```

### Complete Reset

```bash
# Remove all data
docker compose down -v

# Recreate from scratch
docker compose up -d
docker compose exec backend alembic -c alembic/alembic.ini upgrade head
```

## Production Checklist

- [ ] DNS records point to VPS
- [ ] SSL certificates installed and auto-renewal configured
- [ ] Firewall rules configured
- [ ] All secrets in .env (never commit)
- [ ] Database backups scheduled
- [ ] Monitoring/alerting configured
- [ ] Meta App webhook URL updated
- [ ] ngrok session closed (don't use for production)
- [ ] Load balancing configured (if multiple VPS)
- [ ] Log aggregation setup (optional but recommended)

## Support & Contact

For issues:
1. Check logs: `docker compose logs`
2. Review troubleshooting section above
3. Check Meta API status: https://status.developers.facebook.com/
