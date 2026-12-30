"""
test_stage1_unit.py — Phase J unit tests for Stage 1 Profile Engine.

Tests handle structure analysis, follower/following ratios, and platform heuristics.
Stage 1 is pure Python/regex heuristic scoring, so it runs instantaneously with zero external model dependencies.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from app.models.schemas import ItemPayload
from app.services.stage1_profile import evaluate_profile_score


class TestStage1ProfileScoring:

    def test_organic_user_scores_zero(self):
        """Standard human account with balanced profile metrics scores 0.0."""
        item = ItemPayload(
            id="t1",
            platform="reddit",
            username="science_enthusiast",
            text="Very interesting discussion on quantum computing.",
            followers=250,
            following=180
        )
        score, flags = evaluate_profile_score(item)
        assert score == 0.0
        assert len(flags) == 0

    def test_generic_handle_with_trailing_digits(self):
        """Handle with 5+ trailing digits (e.g. user883921) triggers generic handle flag."""
        item = ItemPayload(
            id="t2",
            platform="reddit",
            username="alex994821",
            text="Check this out now!",
            followers=10,
            following=50
        )
        score, flags = evaluate_profile_score(item)
        assert score >= 0.35
        assert any("trailing numbers" in f.lower() for f in flags)

    def test_explicit_bot_keyword_in_handle(self):
        """Handles containing explicit 'bot' keywords are heavily penalized."""
        item = ItemPayload(
            id="t3",
            platform="twitter",
            username="auto_crypto_bot_99",
            text="Daily updates on market movements.",
            followers=100,
            following=100
        )
        score, flags = evaluate_profile_score(item)
        assert score >= 0.45
        assert any("explicit bot keyword" in f.lower() for f in flags)

    def test_high_numeric_density_handle(self):
        """Handles with >50% digits trigger numeric density flag."""
        item = ItemPayload(
            id="t4",
            platform="instagram",
            username="a1b2c3d4e5",
            text="Great picture!",
            followers=5,
            following=10
        )
        score, flags = evaluate_profile_score(item)
        assert score >= 0.30
        assert any("numeric handle density" in f.lower() for f in flags)

    def test_abnormal_follower_following_ratio(self):
        """Following 600 accounts with only 10 followers triggers abnormal ratio flag."""
        item = ItemPayload(
            id="t5",
            platform="twitter",
            username="normalname",
            text="Follow for follow!",
            followers=10,
            following=600
        )
        score, flags = evaluate_profile_score(item)
        assert score >= 0.40
        assert any("follower/following ratio" in f.lower() for f in flags)

    def test_mass_following_account(self):
        """Mass-following behavior (>2000 following, <50 followers) flagged."""
        item = ItemPayload(
            id="t6",
            platform="twitter",
            username="randomuser",
            text="Hello everyone",
            followers=25,
            following=3000
        )
        score, flags = evaluate_profile_score(item)
        assert score >= 0.45
        assert any("mass-following" in f.lower() for f in flags)
