import glob

import pytest
from fakes import FakeLgpio


@pytest.fixture
def lgpio(monkeypatch):
    """A fake lgpio plus one /dev/gpiochip for it."""
    real_glob = glob.glob
    monkeypatch.setattr(
        glob,
        "glob",
        lambda pattern: ["/dev/gpiochip0"] if "gpiochip" in pattern else real_glob(pattern),
    )
    return FakeLgpio()
