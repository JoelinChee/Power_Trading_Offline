from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Iterable, Optional, Sequence

from mysql.connector import MySQLConnection


def _quote_identifier(identifier: str) -> str:
    """Return a safe MySQL identifier wrapped in backticks."""
    if not identifier or "`" in identifier:
        raise ValueError(f"Invalid MySQL identifier: {identifier!r}")
    return f"`{identifier}`"


class BaseDeleteOperation(ABC):
    """Base class for delete-side database operations."""

    def __init__(self, conn: MySQLConnection) -> None:
        """Store the live MySQL connection used by the operation."""
        self.conn = conn

    @abstractmethod
    def execute(self) -> Any:
        """Run the delete operation and return its result."""
        raise NotImplementedError


class ExecuteSqlDelete(BaseDeleteOperation):
    """Execute one custom delete-side SQL statement."""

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


class ExecuteManySqlDelete(BaseDeleteOperation):
    """Execute one delete-side SQL statement for many parameter rows."""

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


class DropTableIfExistsDelete(BaseDeleteOperation):
    """Drop one table when it exists."""

    def __init__(self, conn: MySQLConnection, table_name: str) -> None:
        """Store the table name to drop."""
        super().__init__(conn)
        self.table_name = table_name

    def execute(self) -> int:
        """Execute DROP TABLE IF EXISTS and return one logical operation."""
        cursor = self.conn.cursor()
        cursor.execute(f"DROP TABLE IF EXISTS {_quote_identifier(self.table_name)}")
        cursor.close()
        self.conn.commit()
        return 1


class DeleteFactory:
    """Factory for creating delete-side database operations."""

    @staticmethod
    def execute_sql(conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> ExecuteSqlDelete:
        """Create a custom single-statement delete operation."""
        return ExecuteSqlDelete(conn, sql, params)

    @staticmethod
    def execute_many_sql(conn: MySQLConnection, sql: str, rows: Iterable[Sequence[Any]]) -> ExecuteManySqlDelete:
        """Create a custom batch delete operation."""
        return ExecuteManySqlDelete(conn, sql, rows)

    @staticmethod
    def drop_table_if_exists(conn: MySQLConnection, table_name: str) -> DropTableIfExistsDelete:
        """Create a structured table-drop operation."""
        return DropTableIfExistsDelete(conn, table_name)
