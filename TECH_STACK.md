# Tech Stack & Dependencies

## High-Level Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    FRONTEND (Web Browser)                   │
│  Odoo Web Interface (JavaScript/HTML/CSS - Owl framework)   │
└────────────┬────────────────────────────────────────────────┘
             │ HTTP/WebSocket
             ▼
┌─────────────────────────────────────────────────────────────┐
│              BACKEND (Python/Odoo 18)                       │
│  - Django-like ORM                                          │
│  - RESTful API (JSON-RPC)                                   │
│  - Models, Views, Controllers                              │
└────────────┬────────────────────────────────────────────────┘
             │ SQL
             ▼
┌─────────────────────────────────────────────────────────────┐
│           DATABASE (PostgreSQL 14+)                         │
│  - Relational DB for Odoo models                           │
│  - Persistent storage of sessions/messages                 │
└─────────────────────────────────────────────────────────────┘
             │ HTTP API calls
         ┌───┴────────────────────────┐
         ▼                            ▼
    ┌─────────────┐           ┌──────────────┐
     │ Meta Graph  │           │  Google      │
     │ API         │           │  Gemini API  │
     │ (WhatsApp,  │           │  (AI Model)  │
     │ Instagram,  │           │              │
     │ Facebook)   │           └──────────────┘
     └─────────────┘
```

---

## Backend Dependencies

### Core Framework

| Package | Version | Purpose |
|---------|---------|---------|
| **Odoo** | 18.0.x | ERP Framework, ORM, Web UI |
| **Python** | 3.11+ | Runtime environment |
| **PostgreSQL** | 14+ | Relational database |
| **Docker** | 20.10+ | Containerization |

### Python Libraries (Auto-installed with Odoo)

```python
# Core
werkzeug>=2.0         # WSGI toolkit
jinja2>=3.0           # Template engine
requests>=2.28        # HTTP client library
pytz                  # Timezone handling
python-dateutil       # Date/time utilities

# Database
psycopg2>=2.9         # PostgreSQL adapter
SQLAlchemy>=1.4       # ORM (used by Odoo)

# Security
cryptography>=38.0    # Encryption
pycryptodome>=3.15    # Cryptographic library

# Web
Flask-like routing    # (built into Odoo)
urllib3>=1.26         # HTTP client utilities
```

### Project-Specific Libraries

```python
# Installed via pip (if needed)
google-generativeai>=0.3.0  # Google Gemini SDK
requests-oauth2>=0.3.0      # OAuth2 for Meta Graph API
```

---

## Database

### PostgreSQL 14+

```sql
-- Odoo creates these tables automatically:

CREATE TABLE wp_whatsapp_chat_session (
  id SERIAL PRIMARY KEY,
  phone_number VARCHAR(20) NOT NULL,
  channel VARCHAR(20) DEFAULT 'whatsapp',
  partner_id INTEGER REFERENCES res_partner(id) ON DELETE SET NULL,
  assigned_agent INTEGER REFERENCES res_users(id) ON DELETE SET NULL,
  status VARCHAR(20) DEFAULT 'active_bot',
  has_escalation_trigger BOOLEAN DEFAULT FALSE,
  escalation_reason TEXT,
  escalation_message TEXT,
  created_at TIMESTAMP DEFAULT NOW(),
  paused_at TIMESTAMP NULL,
  resumed_at TIMESTAMP NULL,
  resolved_at TIMESTAMP NULL,
  pause_duration INTEGER DEFAULT 24,
  notes TEXT,
  agent_reply TEXT,
  message_count INTEGER DEFAULT 0
);

CREATE TABLE wp_whatsapp_message (
  id SERIAL PRIMARY KEY,
  message_body TEXT,
  message_type VARCHAR(20) DEFAULT 'text',
  phone_number VARCHAR(20),
  partner_id INTEGER REFERENCES res_partner(id),
  direction VARCHAR(20) DEFAULT 'incoming',
  chat_session_id INTEGER REFERENCES wp_whatsapp_chat_session(id) ON DELETE CASCADE,
  lead_id INTEGER REFERENCES crm_lead(id),
  processed BOOLEAN DEFAULT FALSE,
  ai_response_text TEXT,
  received_date TIMESTAMP,
  processed_date TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_chat_session_phone ON wp_whatsapp_chat_session(phone_number);
CREATE INDEX idx_chat_session_status ON wp_whatsapp_chat_session(status);
CREATE INDEX idx_message_session ON wp_whatsapp_message(chat_session_id);
CREATE INDEX idx_message_partner ON wp_whatsapp_message(partner_id);
```

### Data Retention

- **Messages:** Kept indefinitely (audit trail)
- **Sessions:** Soft-deleted after resolution (configurable)
- **Backups:** PostgreSQL backup strategy (outside scope)

---

## Docker Architecture

### Container Stack

```yaml
version: '3.8'

services:
  web:
    # Odoo container
    image: odoo:18.0
    ports:
      - "8069:8069"    # Odoo web interface
    depends_on:
      - db
    environment:
      - DB_ENGINE=postgresql
      - DB_NAME=odoo
      - DB_USER=odoo
      - DB_PASSWORD=${POSTGRES_PASSWORD}
      - DB_HOST=db
      - DB_PORT=5432
      - ADMIN_PASSWD=${ADMIN_PASSWORD}
      - PYTHONUNBUFFERED=1
    volumes:
      - ./addons:/mnt/extra-addons  # Mount custom addon

  db:
    # PostgreSQL container
    image: postgres:14-alpine
    environment:
      - POSTGRES_DB=odoo
      - POSTGRES_USER=odoo
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
    volumes:
      - pg_data:/var/lib/postgresql/data

volumes:
  pg_data:
```

### Networking

```
┌─────────────┐
│  Odoo Web   │ Port 8069
│  (Port 8069)│ ──────► http://localhost:8069
└──────┬──────┘
       │ SQL Connection (5432)
       ▼
┌──────────────┐
│ PostgreSQL   │ Port 5432
│  (Port 5432) │ Internal only (not exposed)
└──────────────┘
```

### Volume Mounts

| Source | Destination | Purpose |
|--------|-------------|---------|
| `./addons` | `/mnt/extra-addons` | Custom addon code |
| `pg_data` | `/var/lib/postgresql/data` | Database persistence |
| `.env` | Environment | Secret credentials |

---

## External APIs

### Meta Graph API (WhatsApp Business + Instagram + Facebook Messenger)

**Base URL:** `https://graph.instagram.com` or `https://graph.facebook.com`

**Version:** v18.0

```python
# Webhook endpoint (receiving messages)
POST /v18.0/{phone_number_id}/messages/webhooks
Content-Type: application/json
Authorization: Bearer {ACCESS_TOKEN}

{
  "messaging_product": "whatsapp",
  "to": "1234567890",
  "type": "text",
  "text": {"body": "Your message"}
}

# Status codes
200 OK        ✓ Message queued
400 Bad Req   ✗ Invalid payload
401 Unauth    ✗ Token expired
429 Rate Lim  ⟳ Too many requests
500+ Error    ⟳ Server error
```

**Authentication:**
```python
# Headers required
headers = {
  'Authorization': f'Bearer {access_token}',
  'Content-Type': 'application/json'
}
```

**Webhook Verification:**
```python
# X-Hub-Signature header verification
import hmac
import hashlib

def verify_webhook(body, signature, secret):
  expected = 'sha256=' + hmac.new(
    secret.encode(),
    body.encode(),
    hashlib.sha256
  ).hexdigest()
  return hmac.compare_digest(expected, signature)
```

### Google Gemini API

**Base URL:** `https://generativelanguage.googleapis.com`

**Version:** v1beta

**Model:** `gemini-2.5-flash` (latest, fastest)

```python
# Endpoint for text generation
POST /v1beta/models/gemini-2.5-flash:generateContent?key={API_KEY}
Content-Type: application/json

{
  "contents": [{
    "role": "user",
    "parts": [{"text": "Your prompt here"}]
  }],
  "generationConfig": {
    "temperature": 0.7,
    "maxOutputTokens": 500,
    "responseMimeType": "application/json",
    "responseSchema": { /* JSON schema */ }
  }
}

# Response
{
  "candidates": [{
    "content": {
      "parts": [{
        "text": "{\"response\": \"...\", \"sentiment\": \"positive\"}"
      }]
    }
  }]
}

# Status codes
200 OK        ✓ Response generated
401 Unauth    ✗ Invalid API key
429 Rate Lim  ⟳ Quota exceeded
500+ Error    ⟳ Service error
```

**Pricing (as of March 2026):**
```
Input tokens:  $0.075 per 1M tokens
Output tokens: $0.30 per 1M tokens
Typical cost:  $0.0001 - $0.001 per message
```

---

## Environment Variables & Secrets

### Required Configuration

```bash
# .env file (NOT checked into version control)

# Database
DB_ENGINE=postgresql
DB_NAME=odoo
DB_USER=odoo
DB_PASSWORD=secure_password_here
DB_HOST=db
DB_PORT=5432

# Odoo Admin
ADMIN_PASSWORD=admin_password_here

# Meta APIs
WHATSAPP_ACCESS_TOKEN=EAABsZCfXXXXXXXXXX...
INSTAGRAM_ACCESS_TOKEN=EAABsZCfXXXXXXXXXX...
META_WEBHOOK_SECRET=webhook_secret_key...

# Google Gemini API
GEMINI_API_KEY=AIzaSyDXXXXXXXXXXXX...

# Odoo Configuration
ODOO_DB_FILTER=odoo_db
ODOO_WORKERS=4
ODOO_LIMIT_MEMORY_HARD=1677721600
```

### Security Best Practices

**DO:**
- Store secrets in `.env` file
- Use environment variables in code
- Rotate tokens regularly
- Use strong passwords (32+ chars)
- Never commit `.env` to git

**DON'T:**
- Hardcode API keys in source code
- Share `.env` files via email/chat
- Use default credentials in production
- Store passwords in comments

---

## Deployment Requirements

### Minimum System Requirements

| Resource | Minimum | Recommended | Notes |
|----------|---------|-------------|-------|
| CPU | 2 cores | 4+ cores | Gemini API calls are I/O-bound |
| RAM | 2 GB | 4+ GB | Odoo processes + buffer |
| Disk | 20 GB | 100+ GB | Database growth + logs |
| Bandwidth | 1 Mbps | 10+ Mbps | API calls are small but frequent |

### Network Requirements

- **Outbound HTTPS:** Required for Meta Graph API and Gemini API
- **Inbound HTTP:** Port 8069 (Odoo web interface)
- **Inbound HTTP:** Port 80/443 (webhook endpoint) if behind reverse proxy
- **Database:** PostgreSQL connection (can be internal)

### SSL/TLS Configuration

```nginx
# Example Nginx reverse proxy for production
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    location / {
        proxy_pass http://localhost:8069;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Webhook endpoint (no auth required, but verify signature)
    location /webhook {
        proxy_pass http://localhost:8069/webhook;
        proxy_set_header Host $host;
    }
}
```

---

## Performance Tuning

### Database Optimization

```sql
-- Create indexes for common queries
CREATE INDEX CONCURRENTLY idx_chat_session_status 
ON wp_whatsapp_chat_session(status);

CREATE INDEX CONCURRENTLY idx_message_session 
ON wp_whatsapp_message(chat_session_id);

-- Analyze query plans
EXPLAIN ANALYZE 
SELECT * FROM wp_whatsapp_chat_session 
WHERE status = 'awaiting_human';
```

### Odoo Configuration

```python
# odoo.conf optimization
[options]

# Worker configuration (adjust based on CPU cores)
workers = 4                    # Number of worker processes
max_cron_threads = 1           # Cron jobs run in separate process

# Memory limits
limit_memory_hard = 1677721600 # 1.6 GB per worker
limit_memory_soft = 1073741824 # 1 GB soft limit

# Caching
session_dir = /var/lib/odoo/sessions
cache_db = True

# Logging
log_level = info
logfile = /var/log/odoo/odoo.log
```

### API Rate Limiting

```python
# Redis-backed rate limiter (future enhancement)
import redis

redis_client = redis.Redis(host='localhost', port=6379)

def rate_limit_check(phone_number):
    key = f"rate_limit:{phone_number}"
    current = redis_client.get(key) or 0
    
    if int(current) >= 1:  # Max 1 per second
        return False
    
    redis_client.setex(key, 1, 1)  # Expire after 1 second
    return True
```

---

## Development Stack

### Version Control

```bash
# Git configuration
git --version  # 2.30+

# .gitignore exclusions
.env
__pycache__/
*.pyc
.vscode/
.idea/
node_modules/

# Branches
main                 # Production
develop              # Staging
feature/...          # Features
bugfix/...           # Bug fixes
```

### Code Quality Tools

| Tool | Purpose | Config |
|------|---------|--------|
| pylint | Python linting | `.pylintrc` |
| black | Code formatting | `pyproject.toml` |
| isort | Import sorting | `.isort.cfg` |
| mypy | Type checking | `mypy.ini` |

### Documentation

```bash
# Sphinx for API docs
sphinx-build -b html docs/ docs/_build/

# Requirements
sphinx>=4.0
sphinx-rtd-theme
```

---

## CI/CD Pipeline (Recommended)

### GitHub Actions Example

```yaml
name: Tests & Deploy

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      
      - name: Install dependencies
        run: pip install -r requirements-dev.txt
      
      - name: Run linting
        run: pylint addons/wp_webhook
      
      - name: Run tests
        run: pytest tests/
      
      - name: Deploy to staging
        if: github.ref == 'refs/heads/develop'
        run: ./deploy-staging.sh
```

---

## Dependency Management

### Python Requirements

```
# requirements.txt
odoo>=18.0
psycopg2-binary>=2.9.0
google-generativeai>=0.3.0
requests>=2.28.0
```

### Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Update Odoo
odoo-bin --upgrade all -d odoo_db

# Install specific addon
odoo-bin -m install -d odoo_db wp_webhook
```

---

## Troubleshooting

### Common Issues & Solutions

| Issue | Cause | Solution |
|-------|-------|----------|
| `Module not found` | Addon path not in PYTHONPATH | Check `addons_path` in odoo.conf |
| `401 Unauthorized` | Token expired | Refresh Meta/Gemini API tokens |
| `429 Rate Limited` | Too many API calls | Implement/adjust rate limiter |
| `Database connection failed` | PostgreSQL down | `docker-compose logs db` |
| `Memory limit exceeded` | Too many workers | Reduce `workers` in odoo.conf |

---

**Last Updated:** March 2026 | **Odoo Version:** 18.0+ | **Python Version:** 3.11+
