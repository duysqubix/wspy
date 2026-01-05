import tempfile
import uuid
from pathlib import Path
from typing import Generator

import pytest

from wspy.utils.profile import ProfileManager


@pytest.fixture
def pm() -> Generator[ProfileManager, None, None]:
    profile_name = str(uuid.uuid4())
    # profile_name = "example"
    tmp_dir = tempfile.gettempdir()
    tmp_path = Path(tmp_dir) / f"{profile_name}.profile"
    ProfileManager.empty(tmp_path, format_json=True)
    with ProfileManager(tmp_path) as pm:
        yield pm
    tmp_path.unlink()
