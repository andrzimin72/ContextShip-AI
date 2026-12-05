"""
ContextShip HTTP Handlers

This package contains the handler functions that FastAPI routes call.
Each handler adapts between the HTTP request/response contract and the
pure logic in the sibling packages (collaboration/, analytics/, etc.).

Separation of concerns:
  - handlers/*_handlers.py  → HTTP adapter layer (this package)
  - collaboration/          → annotations, discussions, templates logic
  - analytics/              → usage, ROI, predictive logic
  - smart_notifications/    → change detection, digest, webhooks logic
  - security/               → PII detection, audit logging logic
  - evaluation/             → quality assurance logic
"""