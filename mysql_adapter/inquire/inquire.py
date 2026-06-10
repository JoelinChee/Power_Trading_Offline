from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, List, Optional, Sequence, Tuple

from mysql.connector import MySQLConnection


def _quote_identifier(identifier: str) -> str:
    """Return a safe MySQL identifier wrapped in backticks."""
    if not identifier or "`" in identifier:
        raise ValueError(f"Invalid MySQL identifier: {identifier!r}")
    return f"`{identifier}`"


class BaseInquireOperation(ABC):
    """Base class for read-only database operations."""

    def __init__(self, conn: MySQLConnection) -> None:
        """Store the live MySQL connection used by the operation."""
        self.conn = conn

    @abstractmethod
    def execute(self) -> Any:
        """Run the query operation and return fetched data."""
        raise NotImplementedError


class FetchAllInquire(BaseInquireOperation):
    """Fetch all rows returned by one query."""

    def __init__(self, conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> None:
        """Store the query and optional positional parameters."""
        super().__init__(conn)
        self.sql = sql
        self.params = params

    def execute(self) -> List[Tuple[Any, ...]]:
        """Execute the query and return all rows as tuples."""
        cursor = self.conn.cursor()
        if self.params is None:
            cursor.execute(self.sql)
        else:
            cursor.execute(self.sql, self.params)
        rows = cursor.fetchall()
        cursor.close()
        return rows


class FetchOneInquire(BaseInquireOperation):
    """Fetch at most one row returned by one query."""

    def __init__(self, conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> None:
        """Store the query and optional positional parameters."""
        super().__init__(conn)
        self.sql = sql
        self.params = params

    def execute(self) -> Optional[Tuple[Any, ...]]:
        """Execute the query and return one row, or None when empty."""
        cursor = self.conn.cursor()
        if self.params is None:
            cursor.execute(self.sql)
        else:
            cursor.execute(self.sql, self.params)
        row = cursor.fetchone()
        cursor.close()
        return row


class ListTablesLikeInquire(BaseInquireOperation):
    """List table names matching a MySQL LIKE pattern."""

    def __init__(self, conn: MySQLConnection, pattern: str) -> None:
        """Store the table-name pattern to search for."""
        super().__init__(conn)
        self.pattern = pattern

    def execute(self) -> List[str]:
        """Return all table names matching the configured LIKE pattern."""
        cursor = self.conn.cursor()
        cursor.execute("SHOW TABLES LIKE %s", (self.pattern,))
        rows = cursor.fetchall()
        cursor.close()
        return [row[0] for row in rows]


class FetchRowsForHourInquire(BaseInquireOperation):
    """Fetch rows from one table where the time column has a specific hour."""

    def __init__(
        self,
        conn: MySQLConnection,
        table_name: str,
        hour_value: int,
        time_column: str = "hour_time",
        columns: Sequence[str] = ("hour_time", "weather", "wind_speed_kmh", "humidity_pct"),
    ) -> None:
        """Store table, hour, time-column, and selected-column metadata."""
        super().__init__(conn)
        self.table_name = table_name
        self.hour_value = hour_value
        self.time_column = time_column
        self.columns = list(columns)

    def execute(self) -> List[Tuple[Any, ...]]:
        """Return rows whose time column falls on the configured hour."""
        column_sql = ", ".join(_quote_identifier(column) for column in self.columns)
        cursor = self.conn.cursor()
        cursor.execute(
            f"SELECT {column_sql} FROM {_quote_identifier(self.table_name)} "
            f"WHERE HOUR({_quote_identifier(self.time_column)}) = %s "
            f"ORDER BY {_quote_identifier(self.time_column)}",
            (self.hour_value,),
        )
        rows = cursor.fetchall()
        cursor.close()
        return rows


class InquireFactory:
    """Factory for creating read-only database operations."""

    @staticmethod
    def fetch_all(conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> FetchAllInquire:
        """Create a custom query operation that fetches all rows."""
        return FetchAllInquire(conn, sql, params)

    @staticmethod
    def fetch_one(conn: MySQLConnection, sql: str, params: Optional[Sequence[Any]] = None) -> FetchOneInquire:
        """Create a custom query operation that fetches one row."""
        return FetchOneInquire(conn, sql, params)

    @staticmethod
    def list_tables_like(conn: MySQLConnection, pattern: str) -> ListTablesLikeInquire:
        """Create a structured table-name lookup operation."""
        return ListTablesLikeInquire(conn, pattern)

    @staticmethod
    def fetch_rows_for_hour(
        conn: MySQLConnection,
        table_name: str,
        hour_value: int,
        time_column: str = "hour_time",
        columns: Sequence[str] = ("hour_time", "weather", "wind_speed_kmh", "humidity_pct"),
    ) -> FetchRowsForHourInquire:
        """Create a structured hour-filtered row lookup operation."""
        return FetchRowsForHourInquire(conn, table_name, hour_value, time_column=time_column, columns=columns)
