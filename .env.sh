# ============================================================================
# ContextShip — Local Environment Variables
# ============================================================================
# This file is for LOCAL DEVELOPMENT ONLY and should NOT be committed to git.
# Copy .env.example to .env and fill in your actual values.

# ----------------------------------------------------------------------------
# Core Configuration
# ----------------------------------------------------------------------------
CONTEXTSHIP_API_KEY=dev-test-key-change-in-production
STORAGE_BACKEND=sqlite
DATABASE_URL=sqlite:///./contextship.db

# For PostgreSQL (production):
# STORAGE_BACKEND=postgres
# DATABASE_URL=postgresql://user:password@localhost:5432/contextship

# ----------------------------------------------------------------------------
# AI Provider API Keys
# ----------------------------------------------------------------------------
GROQ_API_KEY=your_groq_api_key_here
OPENAI_API_KEY=your_openai_api_key_here

# Optional AI providers (uncomment if using):
# ANTHROPIC_API_KEY=your_anthropic_api_key_here
# COHERE_API_KEY=your_cohere_api_key_here
# VOYAGE_API_KEY=your_voyage_api_key_here

# ----------------------------------------------------------------------------
# Vector Database (Pinecone)
# ----------------------------------------------------------------------------
PINECONE_API_KEY=your_pinecone_api_key_here
PINECONE_ENVIRONMENT=us-east-1
PINECONE_INDEX_NAME=contextship

# ----------------------------------------------------------------------------
# Cache (Upstash Redis)
# ----------------------------------------------------------------------------
UPSTASH_REDIS_REST_URL=https://your-instance.upstash.io
UPSTASH_REDIS_REST_TOKEN=your_upstash_token_here

# ----------------------------------------------------------------------------
# Smart Notifications
# ----------------------------------------------------------------------------
# Slack webhook URL (optional, for Slack notifications)
SLACK_WEBHOOK_URL=

# Digest mode defaults
DEFAULT_DELIVERY_MODE=immediate
DEFAULT_DIGEST_TIME=09:00
DEFAULT_TIMEZONE=UTC

# ----------------------------------------------------------------------------
# Security & Compliance
# ----------------------------------------------------------------------------
PII_DETECTION_ENABLED=true
PII_REDACTION_STRATEGY=placeholder
AUDIT_LOGGING_ENABLED=true
AUDIT_RETENTION_DAYS=90
AUDIT_HASH_CHAIN_ENABLED=true

# ----------------------------------------------------------------------------
# Analytics & ROI
# ----------------------------------------------------------------------------
AVG_DEVELOPER_HOURLY_RATE_USD=75.00
HIGH_QUALITY_THRESHOLD=0.7
MEDIUM_QUALITY_THRESHOLD=0.4

# ----------------------------------------------------------------------------
# Automation
# ----------------------------------------------------------------------------
AUTOMATION_CONFIDENCE_THRESHOLD=0.80

# ----------------------------------------------------------------------------
# Evaluation Framework
# ----------------------------------------------------------------------------
JUDGE_MODEL=gpt-4o
JUDGE_API_KEY=your_openai_api_key_here
JUDGE_BASE_URL=https://api.openai.com/v1

# ----------------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------------
LOG_LEVEL=INFO