from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable, List, Optional, Tuple

from mysql.connector import MySQLConnection

from mysql_adapter.add.add import AddFactory
from mysql_adapter.change.change import ChangeFactory
from mysql_adapter.delete.delete import DeleteFactory
from mysql_adapter.inquire.inquire import InquireFactory
from mysql_adapter.login.login import LoginFactory


WEATHER_TABLE_PREFIX = "weather"
WEATHER_STATES = ("sunny", "cloudy", "rainy", "windy", "foggy")
HOURS_PER_DAY = 24


class WeatherMySQLClient:
    """High-level workflow client for generating and managing weather tables.

    The class owns the weather-specific workflow: deterministic mock data,
    date-range iteration, and orchestration of database operation factories.
    SQL construction stays inside `mysql_adapter` factories.
    """

    def __init__(self, host: str, user: str, password: str, port: int = 3306) -> None:
        """Create a client with connection settings but do not connect yet.

        Args:
            host: MySQL host name or IP address.
            user: MySQL user name.
            password: MySQL password for the user.
            port: MySQL server port, defaulting to 3306.
        """
        self.host = host
        self.user = user
        self.password = password
        self.port = port
        self.conn: Optional[MySQLConnection] = None

    def _require_connection(self) -> MySQLConnection:
        """Return the active connection or raise a clear lifecycle error.

        Returns:
            The live MySQL connection created by `login_server`.

        Raises:
            RuntimeError: If the client has not connected yet or was closed.
        """
        if self.conn is None:
            raise RuntimeError("Not connected to MySQL server. Please call login_server() first.")
        return self.conn

    @staticmethod
    def _normalize_day(value: datetime) -> datetime:
        """Convert a datetime to midnight on the same calendar day.

        Args:
            value: Any datetime inside the desired day.

        Returns:
            A datetime at 00:00:00 for the same year, month, and day.
        """
        return datetime(value.year, value.month, value.day)

    @classmethod
    def _iter_days(cls, start_dt: datetime, end_dt: datetime) -> Iterable[datetime]:
        """Yield every calendar day between two datetimes, inclusive.

        Args:
            start_dt: First datetime in the requested date range.
            end_dt: Last datetime in the requested date range.

        Yields:
            Midnight datetime values for each included day.

        Raises:
            ValueError: If `start_dt` is later than `end_dt`.
        """
        if start_dt > end_dt:
            raise ValueError("start_dt must be earlier than or equal to end_dt")

        current_day = cls._normalize_day(start_dt)
        end_day = cls._normalize_day(end_dt)
        while current_day <= end_day:
            yield current_day
            current_day += timedelta(days=1)

    @staticmethod
    def _table_name_for_day(day: datetime) -> str:
        """Build the daily table name for a given day.

        Args:
            day: Date used to suffix the table name.

        Returns:
            A table name in the form `weather_YYYYMMDD`.
        """
        return f"{WEATHER_TABLE_PREFIX}_{day.strftime('%Y%m%d')}"

    @staticmethod
    def _mock_weather_base_row(hour_dt: datetime) -> Tuple[datetime, str, float]:
        """Generate deterministic hourly weather and wind-speed values.

        Args:
            hour_dt: Exact hour represented by the row.

        Returns:
            A tuple containing hour time, weather state, and wind speed.
        """
        weather = WEATHER_STATES[hour_dt.hour % len(WEATHER_STATES)]
        wind_speed = round(5.0 + (hour_dt.hour * 1.35) % 25, 2)
        return (hour_dt, weather, wind_speed)

    @staticmethod
    def _mock_humidity(hour_dt: datetime) -> int:
        """Generate a deterministic humidity value for one hour.

        Args:
            hour_dt: Exact hour represented by the humidity value.

        Returns:
            A pseudo-random but repeatable humidity percentage.
        """
        return 35 + ((hour_dt.timetuple().tm_yday + hour_dt.hour * 3) % 60)

    @classmethod
    def _day_hours(cls, day: datetime) -> Iterable[datetime]:
        """Yield the 24 hourly timestamps for a day.

        Args:
            day: Any datetime inside the target day.

        Yields:
            Datetimes from 00:00 through 23:00 for that day.
        """
        day_start = cls._normalize_day(day)
        for offset in range(HOURS_PER_DAY):
            yield day_start + timedelta(hours=offset)

    def login_server(self) -> None:
        """Open the MySQL connection configured for this client."""
        self.conn = LoginFactory.connect(self.host, self.user, self.password, self.port).execute()
        print("[1] MySQL server login successful.")

    def create_weather_database(self, database_name: str = "weather") -> None:
        """Create the target database when it does not already exist.

        Args:
            database_name: Database name used by the weather workflow.
        """
        conn = self._require_connection()
        AddFactory.create_database(conn, database_name).execute()
        print(f"[2] Database `{database_name}` is ready.")

    def use_database(self, database_name: str = "weather") -> None:
        """Select the active database for all subsequent operations.

        Args:
            database_name: Database name to make active on the connection.
        """
        conn = self._require_connection()
        AddFactory.use_database(conn, database_name).execute()
        print(f"Using database `{database_name}`.")

    def create_daily_table(self, day: datetime) -> str:
        """Create the table for one day of hourly weather data.

        Args:
            day: Date used to determine the daily table name.

        Returns:
            The daily table name that was created or already existed.
        """
        conn = self._require_connection()
        table_name = self._table_name_for_day(day)
        AddFactory.create_table(
            conn,
            table_name,
            [
                ("hour_time", "DATETIME NOT NULL"),
                ("weather", "VARCHAR(20) NOT NULL"),
                ("wind_speed_kmh", "DECIMAL(5,2) NOT NULL"),
                ("humidity_pct", "TINYINT UNSIGNED DEFAULT NULL"),
            ],
            primary_key="hour_time",
        ).execute()
        return table_name

    def insert_day_weather_without_humidity(self, day: datetime) -> int:
        """Insert 24 hourly rows for one day without humidity values.

        Args:
            day: Date to populate.

        Returns:
            Connector-reported affected row count for the insert/upsert.
        """
        conn = self._require_connection()
        table_name = self.create_daily_table(day)
        rows = [self._mock_weather_base_row(hour_dt) for hour_dt in self._day_hours(day)]

        return AddFactory.insert_many(
            conn,
            table_name,
            ["hour_time", "weather", "wind_speed_kmh"],
            rows,
            update_columns=["weather", "wind_speed_kmh"],
        ).execute()

    def add_humidity_to_day(self, day: datetime) -> int:
        """Fill humidity values for all 24 hourly rows in one daily table.

        Args:
            day: Date whose table should receive humidity values.

        Returns:
            Connector-reported affected row count for the batch update.
        """
        conn = self._require_connection()
        table_name = self._table_name_for_day(day)
        rows = [(self._mock_humidity(hour_dt), hour_dt) for hour_dt in self._day_hours(day)]
        return AddFactory.update_many(conn, table_name, ["humidity_pct"], "hour_time", rows).execute()

    def increase_wind_speed_to_day(self, day: datetime, increment: float = 0.1) -> int:
        """Increase all hourly wind-speed values in one daily table.

        Args:
            day: Date whose table should be updated.
            increment: Amount added to every hourly wind-speed value.

        Returns:
            Connector-reported affected row count for the batch update.
        """
        conn = self._require_connection()
        table_name = self._table_name_for_day(day)
        rows = [(increment, hour_dt) for hour_dt in self._day_hours(day)]
        return ChangeFactory.increment_many(conn, table_name, "wind_speed_kmh", "hour_time", rows).execute()

    def delete_daily_table(self, day: datetime) -> int:
        """Drop the daily table for a single date when present.

        Args:
            day: Date whose daily table should be removed.

        Returns:
            One logical operation count after the drop command is issued.
        """
        conn = self._require_connection()
        table_name = self._table_name_for_day(day)
        return DeleteFactory.drop_table_if_exists(conn, table_name).execute()

    def fetch_daily_one_am_data(self) -> List[Tuple[Any, ...]]:
        """Fetch the 01:00 row from every existing daily weather table.

        Returns:
            A list of tuples prefixed with table name, followed by row values.
        """
        conn = self._require_connection()
        table_names = InquireFactory.list_tables_like(conn, f"{WEATHER_TABLE_PREFIX}_%").execute()

        results: List[Tuple[Any, ...]] = []
        for table_name in table_names:
            rows = InquireFactory.fetch_rows_for_hour(conn, table_name, 1).execute()
            for item in rows:
                results.append((table_name,) + tuple(item))

        return results

    def populate_weather_range(self, start_dt: datetime, end_dt: datetime) -> Tuple[int, int]:
        """Insert base weather rows for every day in an inclusive range.

        Args:
            start_dt: First datetime in the range.
            end_dt: Last datetime in the range.

        Returns:
            A tuple of created/visited table count and generated row count.
        """
        self._require_connection()
        table_count = 0
        total_rows = 0

        for current_day in self._iter_days(start_dt, end_dt):
            self.insert_day_weather_without_humidity(current_day)
            table_count += 1
            total_rows += HOURS_PER_DAY

        return table_count, total_rows

    def add_humidity_range(self, start_dt: datetime, end_dt: datetime) -> int:
        """Fill humidity values for every day in an inclusive range.

        Args:
            start_dt: First datetime in the range.
            end_dt: Last datetime in the range.

        Returns:
            Total connector-reported affected rows across all daily tables.
        """
        self._require_connection()
        total_affected = 0
        for current_day in self._iter_days(start_dt, end_dt):
            total_affected += self.add_humidity_to_day(current_day)
        return total_affected

    def increase_wind_speed_range(self, start_dt: datetime, end_dt: datetime, increment: float = 0.1) -> int:
        """Increase wind-speed values for every day in an inclusive range.

        Args:
            start_dt: First datetime in the range.
            end_dt: Last datetime in the range.
            increment: Amount added to each wind-speed value.

        Returns:
            Total connector-reported affected rows across all daily tables.
        """
        self._require_connection()
        total_affected = 0
        for current_day in self._iter_days(start_dt, end_dt):
            total_affected += self.increase_wind_speed_to_day(current_day, increment=increment)
        return total_affected

    def delete_weather_range(self, start_dt: datetime, end_dt: datetime) -> int:
        """Drop daily weather tables for every day in an inclusive range.

        Args:
            start_dt: First datetime in the deletion range.
            end_dt: Last datetime in the deletion range.

        Returns:
            Number of daily drop operations issued.
        """
        self._require_connection()
        total_affected = 0
        for current_day in self._iter_days(start_dt, end_dt):
            total_affected += self.delete_daily_table(current_day)
        return total_affected

    def close(self) -> None:
        """Close the active connection and reset client connection state."""
        LoginFactory.close(self.conn).execute()
        self.conn = None


def run_demo() -> None:
    """Run the full weather-database demonstration workflow.

    The workflow logs in, creates and selects a database, inserts base weather
    data from 2026-01-01 through today, fills humidity, increases wind speeds,
    deletes January through May 2026 tables, queries remaining 01:00 rows, and
    finally logs out.
    """
    client = WeatherMySQLClient(host="localhost", user="joelin", password="1")

    try:
        client.login_server()
        client.create_weather_database("weather")
        client.use_database("weather")

        start = datetime(2026, 1, 1, 0, 0, 0)
        today = datetime.now()
        end = datetime(today.year, today.month, today.day, 23, 0, 0)

        table_count, total_rows = client.populate_weather_range(start, end)
        print(f"[3] Base insert complete: {table_count} tables, {total_rows} hourly rows.")

        added_humidity = client.add_humidity_range(start, end)
        print(f"[4] Humidity update complete: {added_humidity} rows updated.")

        changed_wind = client.increase_wind_speed_range(start, end, increment=0.1)
        print(f"[5] Wind speed update complete: {changed_wind} rows updated.")

        deleted_tables = client.delete_weather_range(datetime(2026, 1, 1), datetime(2026, 5, 31, 23, 0, 0))
        print(f"[6] Delete complete: {deleted_tables} daily tables dropped.")

        one_am_rows = client.fetch_daily_one_am_data()
        print("[7] Daily 1AM rows:")
        for row in one_am_rows:
            print(row)

    finally:
        client.close()


if __name__ == "__main__":
    run_demo()
