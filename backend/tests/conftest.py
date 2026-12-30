"""
conftest.py — Phase J shared pytest fixtures and test configuration.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
from app.models.schemas import ItemPayload


@pytest.fixture
def sample_items():
    """Returns a list of sample ItemPayload objects across supported platforms."""
    return [
        ItemPayload(
            id="item_001",
            platform="reddit",
            username="science_enthusiast",
            text="This is an authentic discussion regarding recent advancements in science.",
            followers=150,
            following=120,
            timestamp="2026-08-13T20:00:00Z"
        ),
        ItemPayload(
            id="item_002",
            platform="twitter",
            username="auto_crypto_bot_99",
            text="Furthermore, in conclusion this tapestry of innovation is vital. DM me on telegram +1234567890",
            followers=10,
            following=800,
            timestamp="2026-08-13T20:00:05Z"
        ),
        ItemPayload(
            id="item_003",
            platform="youtube",
            username="viewer_8899",
            text="Great explanation! Really helped me understand the topic.",
            followers=0,
            following=0,
            timestamp="2026-08-13T20:00:10Z"
        ),
        ItemPayload(
            id="item_004",
            platform="instagram",
            username="bot_promoter_2026",
            text="Free followers free crypto check my bio now!",
            followers=5,
            following=2500,
            timestamp="2026-08-13T20:00:15Z"
        )
    ]
