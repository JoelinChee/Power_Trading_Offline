from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional

import mysql.connector
from mysql.connector import MySQLConnection


@dataclass(frozen=True)
class MySQLLoginConfig:
    """Immutable connection settings required to open a MySQL connection."""

    host: str
    user: str
    password: str
    port: int = 3306


class BaseLoginOperation(ABC):
    """Base class for connection lifecycle operations."""

    @abstractmethod
    def execute(self) -> Optional[MySQLConnection]:
        """Run the lifecycle operation and return a connection when relevant."""
        raise NotImplementedError


class ConnectLogin(BaseLoginOperation):
    """Open a MySQL connection from a login configuration."""

    def __init__(self, config: MySQLLoginConfig) -> None:
        """Store connection settings until execute is called."""
        self.config = config

    def execute(self) -> MySQLConnection:
        """Create and return a live mysql-connector connection."""
        return mysql.connector.connect(
            host=self.config.host,
            user=self.config.user,
            password=self.config.password,
            port=self.config.port,
        )


class CloseLogin(BaseLoginOperation):
    """Close a MySQL connection when one is available."""

    def __init__(self, conn: Optional[MySQLConnection]) -> None:
        """Store the optional connection to close."""
        self.conn = conn

    def execute(self) -> None:
        """Close the connection if it is not None."""
        if self.conn is not None:
            self.conn.close()


class LoginFactory:
    """Factory for creating connection lifecycle operations."""

    @staticmethod
    def connect(host: str, user: str, password: str, port: int = 3306) -> ConnectLogin:
        """Create a connect operation from raw connection settings."""
        return ConnectLogin(MySQLLoginConfig(host=host, user=user, password=password, port=port))

    @staticmethod
    def connect_with_config(config: MySQLLoginConfig) -> ConnectLogin:
        """Create a connect operation from a prebuilt login config."""
        return ConnectLogin(config)

    @staticmethod
    def close(conn: Optional[MySQLConnection]) -> CloseLogin:
        """Create a close operation for an optional active connection."""
        return CloseLogin(conn)
