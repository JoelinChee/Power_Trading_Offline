from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Iterable, Optional, Sequence

from mysql.connector import MySQLConnection


def _quote_identifier(identifier: str) -> str:
    """Return a safe MySQL identifier wrapped in backticks."""
    if not identifier or "`" in identifier:
        raise ValueError(f"Invalid MySQL identifier: {identifier!r}")
    return f"`{identifier}`"


class BaseChangeOperation(ABC):
    """Base class for update-oriented database operations."""

    def __init__(self, conn: MySQLConnection) -> None:
        """Store the live MySQL connection used by the operation."""
        self.conn = conn

    @abstractmethod
    def execute(self) -> Any:
        """Run the change operation and return its result."""
        raise NotImplementedError


class ExecuteSqlChange(BaseChangeOperation):
    """Execute one custom update statement."""

    def __init__(self, conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> None:
        """Store a statement and optional positional parameters."""
        super().__init__(conn)
        self.sql = sql
        self.params = params

    def execute(self) -> int:
        """Execute the statement, commit it, and return MySQL rowcount."""
        cursor = self.conn.cursor()
        if self.params is None:
            cursor.execute(self.sql)
        else:
            cursor.execute(self.sql, self.params)
        affected = cursor.rowcount
        cursor.close()
        self.conn.commit()
        return affected


class ExecuteManySqlChange(BaseChangeOperation):
    """Execute one custom update statement for many parameter rows."""

    def __init__(self, conn: MySQLConnection, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        """Store the statement and materialize all parameter rows."""
        super().__init__(conn)
        self.sql = sql
        self.rows = list(rows)

    def execute(self) -> int:
        """Run executemany, commit it, and return affected rowcount."""
        cursor = self.conn.cursor()
        cursor.executemany(self.sql, self.rows)
        affected = cursor.rowcount
        cursor.close()
        self.conn.commit()
        return affected


class IncrementManyChange(BaseChangeOperation):
    """Increment one numeric column for many key-matched rows."""

    def __init__(
        self,
        conn: MySQLConnection,
        table_name: str,
        column_name: str,
        key_column: str,
        rows: Iterable[Sequence[Any]],
    ) -> None:
        """Capture table, target column, key column, and increment rows."""
        super().__init__(conn)
        self.table_name = table_name
        self.column_name = column_name
        self.key_column = key_column
        self.rows = list(rows)

    def execute(self) -> int:
        """Execute a parameterized batch numeric increment."""
        column = _quote_identifier(self.column_name)
        sql = (
            f"UPDATE {_quote_identifier(self.table_name)} "
            f"SET {column} = {column} + %s WHERE {_quote_identifier(self.key_column)} = %s"
        )
        cursor = self.conn.cursor()
        cursor.executemany(sql, self.rows)
        affected = cursor.rowcount
        cursor.close()
        self.conn.commit()
        return affected


class ChangeFactory:
    """Factory for creating change-side database operations."""

    @staticmethod
    def execute_sql(conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> ExecuteSqlChange:
        """Create a custom single-statement change operation."""
        return ExecuteSqlChange(conn, sql, params)

    @staticmethod
    def execute_many_sql(conn: MySQLConnection, sql: str, rows: Iterable[Sequence[Any]]) -> ExecuteManySqlChange:
        """Create a custom batch change operation."""
        return ExecuteManySqlChange(conn, sql, rows)

    @staticmethod
    def increment_many(
        conn: MySQLConnection,
        table_name: str,
        column_name: str,
        key_column: str,
        rows: Iterable[Sequence[Any]],
    ) -> IncrementManyChange:
        """Create a structured batch increment operation."""
        return IncrementManyChange(conn, table_name, column_name, key_column, rows)
