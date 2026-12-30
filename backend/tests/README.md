# Dead Internet Detector — Test Suite (Phase J)
#
# Purpose: mocked-model tests that run fast in CI without loading real
# PyTorch/SBERT weights.  Each file corresponds to one system boundary:
#
#   test_stage1_unit.py     — Stage 1 heuristic scorer (pure Python, no model)
#   test_stage2_mocked.py   — Stage 2 Binoculars engine with patched torch models
#   test_stage3_mocked.py   — Stage 3 SBERT+HDBSCAN engine with numpy mocks
#   test_api_contract.py    — FastAPI endpoints (TestClient, mocked services)
#   test_mongodb_mocked.py  — MongoDB service in resilient-fallback / mock mode
#   conftest.py             — shared fixtures & model patches
#
# Run all tests:
#   cd backend && python -m pytest tests/ -v
#
# Run fast subset (no model load):
#   cd backend && python -m pytest tests/ -v -m "not slow"
