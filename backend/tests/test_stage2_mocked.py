"""
test_stage2_mocked.py — Phase J tests for Stage 2 Binoculars engine.

Tests evaluate_text and evaluate_batch, bucketed token processing, and heuristic fallback.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from app.services.stage2_binoculars import Stage2TextEngine


class TestStage2BinocularsMocked:

    @pytest.fixture(autouse=True)
    def setup_engine(self):
        self.engine = Stage2TextEngine()

    def test_heuristic_fallback_short_text(self):
        """Very short text (<5 words) should be skipped cleanly."""
        score, flags, method = self.engine.evaluate_text("hi there")
        assert score == 0.0
        assert len(flags) == 0
        assert method == "skipped"

    def test_heuristic_fallback_formulaic_text(self):
        """Heuristic fallback flags AI boilerplate when models are not loaded."""
        self.engine.models_loaded = False
        self.engine.load_attempted = True
        text = "Furthermore, in conclusion, it is important to note the vital role of technology in fostering innovation."
        score, flags, method = self.engine._heuristic_fallback(text)
        assert score >= 0.50
        assert method == "heuristic_fallback"
        assert len(flags) > 0

    def test_evaluate_batch_handles_empty_list(self):
        """Batch evaluation handles empty input cleanly."""
        results = self.engine.evaluate_batch([])
        assert results == []

    def test_evaluate_batch_fallback_when_unloaded(self):
        """evaluate_batch falls back gracefully to heuristic mode when models not loaded."""
        self.engine.models_loaded = False
        self.engine.load_attempted = True
        texts = [
            "This is a standard human sentence.",
            "In conclusion, it is vital to note that this tapestry of words is significant."
        ]
        results = self.engine.evaluate_batch(texts)
        assert len(results) == 2
        for ai_score, flags, method in results:
            assert isinstance(ai_score, float)
            assert 0.0 <= ai_score <= 1.0
            assert method in ("heuristic_fallback", "skipped")
