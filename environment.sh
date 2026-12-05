#!/usr/bin/env bash
# ============================================================================
# ContextShip — Environment Setup Script
# ============================================================================
# Usage: source environment.sh
#
# This script:
#   1. Loads variables from .env if it exists
#   2. Sets sensible defaults for any missing variables
#   3. Exports all variables needed by the Python service
#   4. Prints a summary of the configured environment
#
# IMPORTANT: Use `source` (not `./`) so variables persist in your shell.
# ============================================================================

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}🔧 ContextShip Environment Setup${NC}"
echo "======================================"

# ----------------------------------------------------------------------------
# Load .env file if it exists
# ----------------------------------------------------------------------------
if [ -f .env ]; then
    echo -e "${GREEN}✓${NC} Loading variables from .env"
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
else
    echo -e "${YELLOW}⚠${NC}  .env file not found. Using defaults."
    echo -e "${YELLOW}   Run: cp .env.example .env${NC}"
    echo -e "${YELLOW}   Then edit .env with your actual API keys.${NC}"
    echo ""
fi

# ----------------------------------------------------------------------------
# Core Configuration (with defaults)
# ----------------------------------------------------------------------------
export CONTEXTSHIP_API_KEY="${CONTEXTSHIP_API_KEY:-dev-test-key}"
export STORAGE_BACKEND="${STORAGE_BACKEND:-sqlite}"
export DATABASE_URL="${DATABASE_URL:-sqlite:///./contextship.db}"

# ----------------------------------------------------------------------------
# AI Provider API Keys (warn if missing)
# ----------------------------------------------------------------------------
if [ -z "$GROQ_API_KEY" ]; then
    echo -e "${YELLOW}⚠${NC}  GROQ_API_KEY not set — fast LLM preprocessor will fail"
fi
if [ -z "$OPENAI_API_KEY" ]; then
    echo -e "${YELLOW}⚠${NC}  OPENAI_API_KEY not set — vision/action engine will fail"
fi

# ----------------------------------------------------------------------------
# Vector Database
# ----------------------------------------------------------------------------
export PINECONE_API_KEY="${PINECONE_API_KEY:-}"
export PINECONE_ENVIRONMENT="${PINECONE_ENVIRONMENT:-us-east-1}"
export PINECONE_INDEX_NAME="${PINECONE_INDEX_NAME:-contextship}"

# ----------------------------------------------------------------------------
# Cache
# ----------------------------------------------------------------------------
export UPSTASH_REDIS_REST_URL="${UPSTASH_REDIS_REST_URL:-}"
export UPSTASH_REDIS_REST_TOKEN="${UPSTASH_REDIS_REST_TOKEN:-}"

# ----------------------------------------------------------------------------
# Smart Notifications
# ----------------------------------------------------------------------------
export SLACK_WEBHOOK_URL="${SLACK_WEBHOOK_URL:-}"
export DEFAULT_DELIVERY_MODE="${DEFAULT_DELIVERY_MODE:-immediate}"
export DEFAULT_DIGEST_TIME="${DEFAULT_DIGEST_TIME:-09:00}"
export DEFAULT_TIMEZONE="${DEFAULT_TIMEZONE:-UTC}"

# ----------------------------------------------------------------------------
# Security & Compliance
# ----------------------------------------------------------------------------
export PII_DETECTION_ENABLED="${PII_DETECTION_ENABLED:-true}"
export PII_REDACTION_STRATEGY="${PII_REDACTION_STRATEGY:-placeholder}"
export AUDIT_LOGGING_ENABLED="${AUDIT_LOGGING_ENABLED:-true}"
export AUDIT_RETENTION_DAYS="${AUDIT_RETENTION_DAYS:-90}"
export AUDIT_HASH_CHAIN_ENABLED="${AUDIT_HASH_CHAIN_ENABLED:-true}"

# ----------------------------------------------------------------------------
# Analytics & ROI
# ----------------------------------------------------------------------------
export AVG_DEVELOPER_HOURLY_RATE_USD="${AVG_DEVELOPER_HOURLY_RATE_USD:-75.00}"
export HIGH_QUALITY_THRESHOLD="${HIGH_QUALITY_THRESHOLD:-0.7}"
export MEDIUM_QUALITY_THRESHOLD="${MEDIUM_QUALITY_THRESHOLD:-0.4}"

# ----------------------------------------------------------------------------
# Automation
# ----------------------------------------------------------------------------
export AUTOMATION_CONFIDENCE_THRESHOLD="${AUTOMATION_CONFIDENCE_THRESHOLD:-0.80}"

# ----------------------------------------------------------------------------
# Evaluation Framework
# ----------------------------------------------------------------------------
export JUDGE_MODEL="${JUDGE_MODEL:-gpt-4o}"
export JUDGE_API_KEY="${JUDGE_API_KEY:-$OPENAI_API_KEY}"
export JUDGE_BASE_URL="${JUDGE_BASE_URL:-https://api.openai.com/v1}"

# ----------------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------------
export LOG_LEVEL="${LOG_LEVEL:-INFO}"

# ----------------------------------------------------------------------------
# Server
# ----------------------------------------------------------------------------
export HOST="${HOST:-0.0.0.0}"
export PORT="${PORT:-8000}"

# ----------------------------------------------------------------------------
# Print summary
# ----------------------------------------------------------------------------
echo ""
echo -e "${BLUE}📋 Environment Summary${NC}"
echo "----------------------"
echo -e "  Storage Backend:    ${GREEN}${STORAGE_BACKEND}${NC}"
echo -e "  Database URL:       ${GREEN}${DATABASE_URL}${NC}"
echo -e "  API Key:            ${GREEN}${CONTEXTSHIP_API_KEY:0:8}...${NC} (masked)"
echo -e "  Groq API:           $([ -n "$GROQ_API_KEY" ] && echo "${GREEN}✓ set${NC}" || echo "${RED}✗ missing${NC}")"
echo -e "  OpenAI API:         $([ -n "$OPENAI_API_KEY" ] && echo "${GREEN}✓ set${NC}" || echo "${RED}✗ missing${NC}")"
echo -e "  Pinecone:           $([ -n "$PINECONE_API_KEY" ] && echo "${GREEN}✓ set${NC}" || echo "${YELLOW}⚠ not set${NC}")"
echo -e "  Upstash Redis:      $([ -n "$UPSTASH_REDIS_REST_URL" ] && echo "${GREEN}✓ set${NC}" || echo "${YELLOW}⚠ not set${NC}")"
echo -e "  Slack Webhook:      $([ -n "$SLACK_WEBHOOK_URL" ] && echo "${GREEN}✓ set${NC}" || echo "${YELLOW}⚠ not set${NC}")"
echo -e "  PII Detection:      ${GREEN}${PII_DETECTION_ENABLED}${NC}"
echo -e "  Audit Logging:      ${GREEN}${AUDIT_LOGGING_ENABLED}${NC}"
echo -e "  Log Level:          ${GREEN}${LOG_LEVEL}${NC}"
echo -e "  Server:             ${GREEN}http://${HOST}:${PORT}${NC}"
echo ""
echo -e "${GREEN}✅ Environment ready!${NC}"
echo -e "   Run ${BLUE}make serve${NC} to start the service."
echo -e "   Run ${BLUE}make test${NC} to run the test suite."
echo ""