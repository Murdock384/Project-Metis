"""Small in-place upgrades for existing development databases.

The project has no migration framework and `create_all` never alters existing
tables. Replace this with Alembic before running a shared database.
"""

from sqlalchemy import Engine, inspect

# table -> column -> SQL type. Every column here must be nullable.
NEW_COLUMNS = {
    "tasks": {
        "deadline": "DATETIME",
        "earliest_start": "DATETIME",
        "preferred_time": "VARCHAR(20)",
    },
}


def add_missing_columns(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    for table, columns in NEW_COLUMNS.items():
        if table not in existing_tables:
            continue
        present = {column["name"] for column in inspector.get_columns(table)}
        with engine.begin() as connection:
            for name, sql_type in columns.items():
                if name not in present:
                    connection.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}")
