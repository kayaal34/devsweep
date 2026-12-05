import pytest


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Keep test logs and settings out of the user's real DevSweep folder."""
    monkeypatch.setenv("DEVSWEEP_DATA", str(tmp_path / "devsweep-data"))
