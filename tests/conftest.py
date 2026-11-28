import shutil

import pytest

from lyra import config


@pytest.fixture
def ffmpeg_available():
    if shutil.which(config.FFMPEG) is None:
        pytest.skip("ffmpeg not installed")


@pytest.fixture
def tmp_data(monkeypatch, tmp_path):
    from lyra import store

    studio = tmp_path / "studio"
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "STUDIO_DIR", studio)
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    return tmp_path
