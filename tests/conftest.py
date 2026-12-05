"""Build the warehouse once from data/raw (synthetic, committed) into a temp folder."""

from __future__ import annotations

import pytest

from meal_assistant.config import PROJECT_ROOT
from meal_assistant.tools import Toolbox
from meal_assistant.warehouse import build, connect

RAW = PROJECT_ROOT / "data" / "raw"


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    path = tmp_path_factory.mktemp("wh") / "warehouse.duckdb"
    build(path, RAW)
    return path


@pytest.fixture
def con(db_path):
    c = connect(db_path)
    yield c
    c.close()


@pytest.fixture
def toolbox(con):
    return Toolbox(con)
