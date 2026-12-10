"""Writes the database structure as SQL files you can show or import.

Run:  python export_schema.py
Creates schema_mysql.sql (the SRS target database) and schema_sqlite.sql.
"""
from sqlalchemy.dialects import mysql, sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from models import db

for filename, dialect in (("schema_mysql.sql", mysql.dialect()), ("schema_sqlite.sql", sqlite.dialect())):
    parts = []
    for table in db.metadata.sorted_tables:
        parts.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        for index in sorted(table.indexes, key=lambda i: i.name):
            parts.append(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
    with open(filename, "w", encoding="utf-8") as f:
        f.write("-- Campus Appointment Booking System: database structure\n\n")
        f.write("\n\n".join(parts) + "\n")
    print("written", filename)