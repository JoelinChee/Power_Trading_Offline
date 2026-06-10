from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Iterable, Optional, Sequence, Tuple

from mysql.connector import MySQLConnection


def _quote_identifier(identifier: str) -> str:
    """Return a backtick-quoted MySQL identifier after basic safety validation.

    The adapter receives table and column names from the application layer. MySQL
    placeholders cannot bind identifiers, so this helper rejects empty names and
    embedded backticks before the value is interpolated into SQL.
    """
    if not identifier or "`" in identifier:
        raise ValueError(f"Invalid MySQL identifier: {identifier!r}")
    return f"`{identifier}`"


class BaseAddOperation(ABC):
    """Base class for write-oriented operations that create or insert data."""

    def __init__(self, conn: MySQLConnection) -> None:
        """Store the live MySQL connection used by concrete operations."""
        self.conn = conn

    @abstractmethod
    def execute(self) -> Any:
        """Run the operation and return the operation-specific result."""
        raise NotImplementedError


class CreateDatabaseAdd(BaseAddOperation):
    """Create a database if it does not already exist."""

    def __init__(self, conn: MySQLConnection, database_name: str) -> None:
        """Initialize the operation with the target database name."""
        super().__init__(conn)
        self.database_name = database_name

    def execute(self) -> None:
        """Execute CREATE DATABASE IF NOT EXISTS and commit the statement."""
        cursor = self.conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {_quote_identifier(self.database_name)}")
        cursor.close()
        self.conn.commit()


class UseDatabaseAdd(BaseAddOperation):
    """Switch the active database for the current connection."""

    def __init__(self, conn: MySQLConnection, database_name: str) -> None:
        """Initialize the operation with the database to select."""
        super().__init__(conn)
        self.database_name = database_name

    def execute(self) -> None:
        """Execute USE for the configured database on the current connection."""
        cursor = self.conn.cursor()
        cursor.execute(f"USE {_quote_identifier(self.database_name)}")
        cursor.close()


class CreateTableAdd(BaseAddOperation):
    """Create a table from structured column metadata."""

    def __init__(
        self,
        conn: MySQLConnection,
        table_name: str,
        columns: Sequence[Tuple[str, str]],
        primary_key: Optional[str] = None,
        engine: str = "InnoDB",
        charset: str = "utf8mb4",
    ) -> None:
        """Initialize table metadata used to generate CREATE TABLE SQL."""
        super().__init__(conn)
        self.table_name = table_name
        self.columns = list(columns)
        self.primary_key = primary_key
        self.engine = engine
        self.charset = charset

    def execute(self) -> None:
        """Create the table when missing, preserving existing tables unchanged."""
        column_lines = [f"{_quote_identifier(name)} {definition}" for name, definition in self.columns]
        if self.primary_key is not None:
            column_lines.append(f"PRIMARY KEY ({_quote_identifier(self.primary_key)})")

        ddl = ",\n            ".join(column_lines)
        sql = f"""
        CREATE TABLE IF NOT EXISTS {_quote_identifier(self.table_name)} (
            {ddl}
        ) ENGINE={self.engine} DEFAULT CHARSET={self.charset}
        """

        cursor = self.conn.cursor()
        cursor.execute(sql)
        cursor.close()
        self.conn.commit()


class ExecuteSqlAdd(BaseAddOperation):
    """Execute one custom write SQL statement."""

    def __init__(self, conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> None:
        """Store a statement and optional positional parameters."""
        super().__init__(conn)
        self.sql = sql
        self.params = params

    def execute(self) -> int:
        """Execute the configured statement and return MySQL rowcount."""
        cursor = self.conn.cursor()
        if self.params is None:
            cursor.execute(self.sql)
        else:
            cursor.execute(self.sql, self.params)
        affected = cursor.rowcount
        cursor.close()
        self.conn.commit()
        return affected


class ExecuteManySqlAdd(BaseAddOperation):
    """Execute one custom write SQL statement for many parameter rows."""

    def __init__(self, conn: MySQLConnection, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        """Store a statement and materialize rows for reliable execution."""
        super().__init__(conn)
        self.sql = sql
        self.rows = list(rows)

    def execute(self) -> int:
        """Run executemany and return the connector-reported rowcount."""
        cursor = self.conn.cursor()
        cursor.executemany(self.sql, self.rows)
        affected = cursor.rowcount
        cursor.close()
        self.conn.commit()
        return affected


class InsertManyAdd(BaseAddOperation):
    """Insert many rows into a table, optionally updating duplicate keys."""

    def __init__(
        self,
        conn: MySQLConnection,
        table_name: str,
        columns: Sequence[str],
        rows: Iterable[Sequence[Any]],
        update_columns: Optional[Sequence[str]] = None,
    ) -> None:
        """Capture table, column, row, and upsert-column metadata."""
        super().__init__(conn)
        self.table_name = table_name
        self.columns = list(columns)
        self.rows = list(rows)
        self.update_columns = list(update_columns) if update_columns is not None else None

    def execute(self) -> int:
        """Build and execute an INSERT or INSERT ... ON DUPLICATE KEY UPDATE."""
        placeholders = ", ".join(["%s"] * len(self.columns))
        column_sql = ", ".join(_quote_identifier(column) for column in self.columns)
        sql = f"INSERT INTO {_quote_identifier(self.table_name)} ({column_sql}) VALUES ({placeholders})"

        if self.update_columns:
            updates = ", ".join(
                f"{_quote_identifier(column)} = VALUES({_quote_identifier(column)})" for column in self.update_columns
            )
            sql = f"{sql} ON DUPLICATE KEY UPDATE {updates}"

        return ExecuteManySqlAdd(self.conn, sql, self.rows).execute()


class UpdateManyAdd(BaseAddOperation):
    """Update one or more columns for many rows matched by a key column."""

    def __init__(
        self,
        conn: MySQLConnection,
        table_name: str,
        set_columns: Sequence[str],
        key_column: str,
        rows: Iterable[Sequence[Any]],
    ) -> None:
        """Capture table, assignment columns, lookup column, and row values."""
        super().__init__(conn)
        self.table_name = table_name
        self.set_columns = list(set_columns)
        self.key_column = key_column
        self.rows = list(rows)

    def execute(self) -> int:
        """Execute a parameterized batch UPDATE and return affected rowcount."""
        assignments = ", ".join(f"{_quote_identifier(column)} = %s" for column in self.set_columns)
        sql = (
            f"UPDATE {_quote_identifier(self.table_name)} "
            f"SET {assignments} WHERE {_quote_identifier(self.key_column)} = %s"
        )
        return ExecuteManySqlAdd(self.conn, sql, self.rows).execute()


class AddFactory:
    """Factory for creating add-side database operations."""

    @staticmethod
    def create_database(conn: MySQLConnection, database_name: str) -> CreateDatabaseAdd:
        """Create a database operation for the given database name."""
        return CreateDatabaseAdd(conn, database_name)

    @staticmethod
    def use_database(conn: MySQLConnection, database_name: str) -> UseDatabaseAdd:
        """Create an operation that selects the active database."""
        return UseDatabaseAdd(conn, database_name)

    @staticmethod
    def create_table(
        conn: MySQLConnection,
        table_name: str,
        columns: Sequence[Tuple[str, str]],
        primary_key: Optional[str] = None,
        engine: str = "InnoDB",
        charset: str = "utf8mb4",
    ) -> CreateTableAdd:
        """Create a structured table-creation operation."""
        return CreateTableAdd(conn, table_name, columns, primary_key=primary_key, engine=engine, charset=charset)

    @staticmethod
    def execute_sql(conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> ExecuteSqlAdd:
        """Create a custom single-statement write operation."""
        return ExecuteSqlAdd(conn, sql, params)

    @staticmethod
    def execute_many_sql(conn: MySQLConnection, sql: str, rows: Iterable[Sequence[Any]]) -> ExecuteManySqlAdd:
        """Create a custom batch write operation."""
        return ExecuteManySqlAdd(conn, sql, rows)

    @staticmethod
    def insert_many(
        conn: MySQLConnection,
        table_name: str,
        columns: Sequence[str],
        rows: Iterable[Sequence[Any]],
        update_columns: Optional[Sequence[str]] = None,
    ) -> InsertManyAdd:
        """Create a structured batch insert/upsert operation."""
        return InsertManyAdd(conn, table_name, columns, rows, update_columns=update_columns)

    @staticmethod
    def update_many(
        conn: MySQLConnection,
        table_name: str,
        set_columns: Sequence[str],
        key_column: str,
        rows: Iterable[Sequence[Any]],
    ) -> UpdateManyAdd:
        """Create a structured batch update operation."""
        return UpdateManyAdd(conn, table_name, set_columns, key_column, rows)
