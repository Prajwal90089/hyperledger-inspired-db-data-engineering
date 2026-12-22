"""Fails when the models and the migrations have drifted apart."""
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from enhancex.db import Base, engine

with engine.connect() as c:
    diff = compare_metadata(MigrationContext.configure(c), Base.metadata)
if diff:
    raise SystemExit(f"Missing migration: {diff}")
print("Tables match the code")
