from datetime import date
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
THU = date(2026, 12, 17)  # a Thursday


@pytest.fixture
def examples():
    return EXAMPLES
