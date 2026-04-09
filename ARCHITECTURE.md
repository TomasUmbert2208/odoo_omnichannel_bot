# Architecture Documentation

## System Overview

The Odoo Omnichannel AI Bot is a modular, scalable system for managing customer conversations across multiple channels through a single intelligent interface.

### Design Principles

- **Separation of Concerns:** Controllers handle HTTP, services handle business logic, models handle persistence
- **Resilience First:** Retry logic, rate limiting, and error handling built into every layer
- **Extensibility:** Easy to add new channels or AI models without modifying core logic
- **Auditability:** All conversations logged in Odoo database for compliance

---

## 1. Data Flow: Message Ingestion

```
External Channel          Odoo Webhook              Processor                  Database
  (WhatsApp)                                                                    
     │                                                                          
     ├─────► Meta Graph API ─────► webhook.py ────► intent_detection.py ──► ChatSession
     │       (sends message)      (HTTP endpoint)   (escalate or reply?)       (persist)
     │                                                     │
     ├─────────────────────────────────────────────────────┼─────────────────► WhatsappMessage
  (Instagram)                                              │
     │                                                      ▼
     ├─────► webhook.py                         Should escalate?
     │       (unified entry point)                         │
     │                                            Yes ─────┴─────► pause_for_human()
  (Facebook)                                              │
     │                                            No ──────┴─────► gemini_service.py
     └─────────────────────────────────────────────────────────► (generate AI response)
                                                                          │
                                                                          ▼
                                                                   meta_service.py
                                                                   (route back to channel)
```

### Phase 1: Webhook Reception (webhook.py)

```python
# Incoming POST request from Meta
POST /webhook
{
  "entry": [{
    "changes": [{
      "value": {
        "messages": [{
          "from": "1234567890",      # Sender phone/user ID
          "text": { "body": "Hi!" }, # Message content
          "timestamp": "1234567890"  # Timestamp
        }]
      }
    }]
  }]
}

# Processing:
1. Verify webhook signature (Meta security)
2. Extract phone_number and message_body
3. Detect channel (WhatsApp, Instagram, or Facebook Messenger) based on API endpoint
4. Log incoming message
5. Pass to intent_detection service
```

**File:** `controllers/webhook.py` (305 lines)

---

### Phase 2: Intent Detection & Escalation

```
Message arrives
      │
      ▼
keyword_matcher.py
  - Check if matches ESCALATION_KEYWORDS
  - Examples: "hablar con humano", "urgente", "problema"
      │
      ├─── Yes ──► intent = "escalate"
      │
      └─── No ──► intent = "continue_ai"
           │
           ▼
Should escalate?
      │
      ├─── Yes ──► chat_session.pause_for_human()
      │           - Update status to "awaiting_human"
      │           - Generate conversation_summary
      │           - Send alert to assigned_agent
      │           - Reply to customer: "conectando con un agente..."
      │
      └─── No ──► gemini_service.generate_response()
                  - Use full conversation history
                  - Generate AI-powered response
                  - Send via meta_service
```

**Files:** 
- `services/intent_detection.py` (152 lines)
- `services/keyword_matcher.py` (108 lines)

---

### Phase 3: AI Response Generation

```
gemini_service.py
      │
      ├─ Build context:
      │  - System prompt (role definition)
      │  - Conversation history (last 10 messages)
      │  - Customer profile (if available)
      │
      ├─ Call Google Gemini API (gemini-2.5-flash, v1beta)
      │  - Structured outputs (JSON schema)
      │  - Temperature: 0.7 (consistent but creative)
      │  - Max tokens: 500
      │
      ├─ Handle API responses:
      │  - 200 OK → Extract content, log, pass to meta_service
      │  - 429 Rate Limit → retry_logic.exponential_backoff()
      │  - 503 Service Unavailable → retry_logic.exponential_backoff()
      │  - Error → Log and send error response to customer
      │
      └─ Structured output validation:
         - Validate JSON schema matches expected format
         - Extract response_text, sentiment, suggested_next_action
```

**File:** `services/gemini_service.py` (76 lines)

---

### Phase 4: Message Routing & Sending

```
meta_service.py
      │
      ├─ Determine channel:
      │  - WhatsApp → Use WhatsApp Business API
      │  - Instagram → Use Instagram Graph API
      │  - Facebook → Use Facebook Messenger API
      │
      ├─ Build message payload:
      │  {
      │    "messaging_product": "whatsapp" or "instagram" or "facebook",
      │    "recipient_type": "individual",
      │    "to": "recipient_phone_or_id",
      │    "type": "text",
      │    "text": { "preview_url": true, "body": "response" }
      │  }
      │
      ├─ Send via Meta API:
      │  - Check rate_limiter (max 1 msg/sec per user)
      │  - POST to Meta endpoint
      │  - Handle 401 (token expired) → log alert
      │  - Handle 500+ → retry_logic
      │
      └─ Persist sent message:
         - Create WhatsappMessage record
         - Link to ChatSession
         - Mark as sent
```

**File:** `services/meta_service.py` (93 lines)

---

## 2. Data Model: Odoo Database Schema

### ChatSession Model (`wp_whatsapp.chat_session`)

```python
# Primary tracking entity for each conversation

class ChatSession(models.Model):
    _name = 'wp_whatsapp.chat_session'
    
     # Identifiers
     phone_number: Char              # E.164 format or Instagram/Facebook user ID
     channel: Selection              # 'whatsapp' | 'instagram' | 'facebook'
    
    # CRM Link
    partner_id: Many2one            # Link to res.partner (customer record)
    assigned_agent: Many2one        # Link to res.users (sales agent)
    
    # Conversation State
    status: Selection               # 'active_bot' | 'awaiting_human' | 'human_active' | 'resolved'
    message_count: Integer          # Total messages in session
    
    # Escalation Tracking
    has_escalation_trigger: Boolean # Was escalation detected?
    escalation_reason: Text         # Why did it escalate?
    escalation_message: Text        # What customer said that triggered it
    
    # Timeline
    created_at: Datetime            # Conversation start
    paused_at: Datetime             # When bot was paused
    resumed_at: Datetime            # When bot resumed
    resolved_at: Datetime           # When marked complete
    
    # Configuration
    pause_duration: Integer         # Hours before auto-resume (default 24)
    notes: Text                     # Internal agent notes
    agent_reply: Text               # Agent's manual response (editable field)
    
    # Relations
    whatsapp_message_ids: One2many  # All messages in this session
```

**Fields Explanation:**

| Field | Purpose | Nullable |
|-------|---------|----------|
| `phone_number` | Unique identifier for customer on channel | No |
| `channel` | Track if WhatsApp, Instagram, or Facebook for proper routing | No |
| `partner_id` | Link to Odoo CRM (automatically created on first message) | Yes |
| `assigned_agent` | Which salesperson is handling this chat | Yes |
| `status` | State machine for workflow (active_bot → human_active → resolved) | No |
| `has_escalation_trigger` | Boolean flag for reporting/filtering escalated chats | No |
| `escalation_reason` | Machine-generated reason (for audit trail) | Yes |
| `pause_duration` | Configurable auto-resume timeout | No (default 24h) |
| `agent_reply` | Editable field for agents to type responses | Yes |

---

### WhatsappMessage Model (`wp_whatsapp.message`)

```python
# Immutable message log (audit trail)

class WhatsappMessage(models.Model):
    _name = 'wp_whatsapp.message'
    _order = 'received_date DESC'
    
    # Content
    message_body: Text              # Message text
    message_type: Selection         # 'text' | 'image' | 'button' | etc
    
    # Sender Info
    phone_number: Char              # Source phone/user ID (WhatsApp/Facebook/Instagram)
    partner_id: Many2one            # Linked customer (for searches)
    
    # Direction & Session
    direction: Selection            # 'incoming' | 'outgoing'
    chat_session_id: Many2one       # Link back to ChatSession
    lead_id: Many2one               # CRM lead if applicable
    
    # Processing State
    processed: Boolean              # Was this message processed by AI?
    ai_response_text: Text          # AI-generated response (if any)
    
    # Timestamps
    received_date: Datetime         # When message arrived
    processed_date: Datetime        # When AI processed it
    
    # Indexing (for search/reporting)
    metadata: JSON                  # Any additional data
```

---

### Relationship Diagram

```
ChatSession (1) ──────────── (N) WhatsappMessage
    │                              │
    ├─ partner_id ─► res.partner   └─ partner_id ─► res.partner
    │
    └─ assigned_agent ─► res.users
```

**Cascading Rules:**
- If ChatSession deleted → WhatsappMessages cascade delete
- If partner deleted → ChatSession.partner_id → NULL (set null)
- If agent deleted → ChatSession.assigned_agent → NULL (set null)

---

## 3. Service Layer Architecture

### Rate Limiter (`services/rate_limiter.py`)

```python
# Prevents spam/abuse

PURPOSE: Max 1 message per second per unique user

IMPLEMENTATION:
  - In-memory dictionary: { phone_number: last_request_timestamp }
  - On each request:
    - Calculate: time_since_last_request = now - last_timestamp
    - If time_since_last_request < 1 second:
      - REJECT request, raise RateLimitExceeded
    - Else:
      - UPDATE last_timestamp
      - ALLOW request

BENEFITS:
  - Prevents webhook retry storms (Meta retries up to 5x)
  - Prevents customer spamming messages to trigger free AI
  - Protects Gemini API quota
```

**File:** `services/rate_limiter.py` (84 lines)

---

### Retry Logic (`services/retry_logic.py`)

```python
# Handles transient API failures

EXPONENTIAL BACKOFF STRATEGY:
  Attempt 1: Immediate
  Attempt 2: Wait 2 seconds
  Attempt 3: Wait 4 seconds
  Attempt 4: Wait 8 seconds (give up after this)

WHEN TO RETRY:
  - HTTP 429 (Rate Limited - Gemini API)
  - HTTP 500 (Internal Server Error)
  - HTTP 503 (Service Unavailable)
  - NOT HTTP 401 (Authentication Failed - don't retry, log alert)
  - NOT HTTP 404 (Not Found - don't retry)

EXAMPLE:
  try:
    response = gemini_api.generate(prompt)
  except RateLimitError:
    sleep(2 ** attempt_number)
    retry()

BENEFITS:
  - Handles temporary API downtime gracefully
  - Spreads load during traffic spikes
  - Reduces cascading failures
```

**File:** `services/retry_logic.py` (112 lines)

---

### Keyword Matcher (`services/keyword_matcher.py`)

```python
# Pattern matching for intent detection

ESCALATION KEYWORDS (Configurable):
  - "hablar con un humano"
  - "hablar con un agente"
  - "quiero un humano"
  - "contacto directo"
  - "problema urgente"
  - "error crítico"
  - "escalación"
  - ...

MATCHING LOGIC:
  1. Normalize message (lowercase, remove accents, etc)
  2. For each keyword in ESCALATION_KEYWORDS:
     - If keyword in normalized_message:
       - MATCH FOUND → return intent="escalate"
  3. If no keyword found:
     - return intent="continue_ai"

BYPASS MECHANISM (FIX #1):
  - Keyword matching is instant (< 50ms)
  - No need to call Gemini API for escalation detection
  - Prevents Gemini from misclassifying escalations
  - Result: Escalation time < 1.5 seconds (was 15s with full AI)

BENEFITS:
  - Fast escalation detection
  - Reduces API calls
  - Predictable behavior (keywords > AI for this use case)
```

**File:** `services/keyword_matcher.py` (108 lines)

---

## 4. Webhook Processing Flow (Complete Example)

```
┌─ Customer sends "necesito un humano!" to WhatsApp
│
├─► webhook.py receives POST from Meta
│   - Verify signature
│   - Extract: phone="1234567890", channel="whatsapp", message="necesito un humano!"
│   - Create WhatsappMessage record (direction=incoming, processed=False)
│   - Log: "Message from 1234567890 on whatsapp: necesito un humano!"
│   │
│   └─► Call intent_detection.should_escalate(message)
│       │
│       └─► keyword_matcher.match_keywords("necesito un humano!")
│           - Match found: ESCALATION_KEYWORDS contains "humano"
│           - Return: should_escalate = True
│           - Time: < 50ms ✓
│       │
│       └─► Return: should_escalate = True
│   │
│   ├─ YES ─► chat_session.pause_for_human()
│   │   │
│   │   ├─ Update ChatSession:
│   │   │  - status = "awaiting_human"
│   │   │  - has_escalation_trigger = True
│   │   │  - escalation_reason = "Customer requested human agent"
│   │   │  - escalation_message = "necesito un humano!"
│   │   │  - paused_at = NOW
│   │   │
│   │   ├─ Generate summary:
│   │   │  "Conversation Summary
│   │   │   Client: John Doe (1234567890)
│   │   │   Messages: 3
│   │   │   Started: 2026-03-31 23:53:18
│   │   │   CHAT HISTORY:
│   │   │   [23:50] Customer: Hi, I have a question
│   │   │   [23:51] Bot: Sure, how can I help?
│   │   │   [23:53] Customer: necesito un humano!
│   │   │   Warning: ESCALATION REASON: Customer requested human agent"
│   │   │
│   │   ├─ Send alert to assigned_agent via Odoo Chatter:
│   │   │  "Alert: Se requiere asistencia humana urgente!"
│   │   │  "@[agent_name] has been notified"
│   │   │
│   │   └─ Send reply to customer:
│   │      "Connected with human agent. One moment..."
│   │      (via meta_service.send_message)
│   │
│   └─ NO ─► gemini_service.generate_response()
│       │
│       ├─ Build context:
│       │  - System: "You are a helpful sales assistant for [Company]"
│       │  - History: [previous 10 messages]
│       │  - Customer: John Doe, first time contact
│       │
│       ├─ Call Gemini API:
│       │  POST https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent
│       │  {
│       │    "contents": [{ "parts": [{ "text": "[full prompt]" }] }],
│       │    "generationConfig": {
│       │      "temperature": 0.7,
│       │      "maxOutputTokens": 500
│       │    }
│       │  }
│       │
│       ├─ Handle response:
│       │  If 200 OK:
│       │    - Extract: response_text = "Thanks for reaching out..."
│       │    - Call meta_service.send_message(phone, response_text, channel="whatsapp")
│       │    - Create WhatsappMessage (direction=outgoing, processed=True)
│       │    - Update ChatSession.message_count += 1
│       │
│       └─ Handle errors:
│          If 429 (Rate Limited):
│            - Call retry_logic.exponential_backoff(attempt=1)
│            - Sleep 2 seconds
│            - Retry gemini_service.generate_response()
│          
│          If 500+ error:
│            - Log error
│            - Send apology message to customer
│            - Alert agent: "AI service failed, manual intervention needed"
│
└─ End: WhatsappMessage record created, ChatSession updated

Total Processing Time: 10-15 seconds (normal) or <1.5 seconds (escalation)
```

---

## 5. State Machine: ChatSession Status

```
                    ┌─────────────────────────────────────┐
                    │                                     │
                    ▼                                     │
              ┌──────────────┐                            │
              │ active_bot   │◄────────────┐              │
              │ (AI handles) │             │              │
              └──────┬───────┘             │              │
                     │                     │              │
          ┌──────────┴──────────┐          │              │
          │                     │          │              │
   (Escalation detected)  (Timeout 24h)   │              │
          │                     │          │              │
          ▼                     ▼          │              │
    ┌──────────────┐      ┌──────────────┐│              │
    │awaiting_human│      │ (auto-resume)││              │
    │(paused)      │      │              │└──────────────┘
    └──────┬───────┘      │              │
           │              └──────────────┘
    (Agent assigned)
           │
           ▼
    ┌──────────────┐
    │human_active  │
    │ (Agent talks)│
    └──────┬───────┘
           │
    (marked resolved)
           │
           ▼
    ┌──────────────┐
    │  resolved    │
    │   (done)     │
    └──────────────┘
```

---

## 6. API Integration Points

### Meta Graph API (WhatsApp/Instagram/Facebook Messenger)

```
WEBHOOK RECEIVE:
  POST /webhook
  • Incoming messages from WhatsApp, Instagram, Facebook
  • Read receipts
  • Delivery confirmations

MESSAGE SEND:
  POST /v18.0/{phone_number_id}/messages
  {
    "messaging_product": "whatsapp" or "instagram" or "facebook",
    "to": "1234567890",
    "type": "text",
    "text": { "body": "Your message" }
  }

AUTHENTICATION:
  • Webhook: Verify signature (X-Hub-Signature header)
  • API calls: Bearer token in Authorization header
```

### Google Gemini API

```
REQUEST:
  POST https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=YOUR_API_KEY
  {
    "contents": [
      {
        "role": "user",
        "parts": [{ "text": "prompt here" }]
      }
    ],
    "generationConfig": {
      "temperature": 0.7,
      "maxOutputTokens": 500,
      "responseMimeType": "application/json",
      "responseSchema": { ... }
    }
  }

RESPONSE:
  {
    "candidates": [
      {
        "content": {
          "parts": [
            { "text": "{\"response\": \"...\", \"sentiment\": \"positive\"}" }
          ]
        }
      }
    ]
  }

ERROR CODES:
  • 401: Invalid API key (requires token renewal)
  • 429: Rate limited (use exponential backoff)
  • 503: Service unavailable (use exponential backoff)
```

---

## 7. Security Considerations

### Input Validation

- **Webhook signature verification:** Meta provides X-Hub-Signature, verify before processing
- **Rate limiting:** 1 message/second per user prevents injection attacks
- **Message length:** Limit to prevent buffer overflow

### Data Protection

- **Never log sensitive data:** Phone numbers stored but API keys never logged
- **Database encryption:** PostgreSQL connection uses SSL/TLS in production
- **Access control:** Odoo row-level security via ir.model.access.csv

### External API Security

- **Token rotation:** Meta tokens expire, automated alerts on 401 errors
- **Gemini credentials:** Store in environment variables, never hardcode
- **HTTPS only:** All external API calls use HTTPS

---

## 8. Scalability & Performance

### Current Limitations

- **Synchronous processing:** Webhooks processed in real-time (blocking)
- **In-memory rate limiter:** Not suitable for multi-server deployments
- **No message queue:** High traffic could cause timeouts

### Future Improvements

1. **Async Processing:** Use Celery for long-running tasks (Gemini calls)
2. **Distributed Rate Limiting:** Redis-backed rate limiter
3. **Message Queue:** RabbitMQ for webhook processing
4. **Caching:** Redis cache for customer profiles, conversation summaries

---

## Conclusion

The architecture is **production-ready** for single-server deployments with typical support team traffic (< 1000 messages/day). For higher volumes, async processing and distributed components are recommended.
