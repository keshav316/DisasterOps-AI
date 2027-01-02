import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, insert, text
from sqlalchemy.engine import make_url

from disasterops.hosting.schema_v2 import gate, metadata


@pytest.fixture
def database(tmp_path, request):
    postgres = os.environ.get("SIM_TEST_POSTGRES_URL")
    if postgres:
        url = make_url(postgres)
        assert url.host == "127.0.0.1", "Use a disposable loopback PostgreSQL server"
        name = f"simulator_test_{uuid4().hex}"
        admin = create_engine(url, isolation_level="AUTOCOMMIT")
        with admin.connect() as connection:
            connection.execute(text(f"CREATE DATABASE {name}"))
        admin.dispose()
        engine = create_engine(url.set(database=name))
        config = Config("alembic-hosted.ini")
        with engine.connect() as connection:
            config.attributes["connection"] = connection
            revision = getattr(request, "param", "head")
            command.upgrade(config, revision)
            command.upgrade(config, revision)
    else:
        if getattr(request, "param", None):
            pytest.skip("The shared workspace archive migration requires PostgreSQL")
        engine = create_engine(f"sqlite:///{tmp_path / 'hosted.db'}").execution_options(
            schema_translate_map={"simulator": None}
        )
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(insert(gate).values(id=1))
    try:
        yield engine
    finally:
        engine.dispose()
