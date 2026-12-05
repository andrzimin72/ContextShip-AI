## ContextShip Load Tests

Performance validation suite using Locust.

### Quick Start

```bash
cd load_tests
pip install -r requirements.txt

# Smoke test (no real LLM calls)
MOCK_MODE=true locust -f locustfile.py --users 5 --spawn-rate 1 --run-time 2m

# Open web UI at http://localhost:8089
