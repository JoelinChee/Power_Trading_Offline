"""Compatibility exports for the project-level weather workflow.

Historically this package exposed a business-specific MySQL client. The current
implementation lives in the project-level `weather_mysql` module so that the
`mysql_adapter` package can remain focused on reusable factory operations.
"""

from weather_mysql import WeatherMySQLClient, run_demo

__all__ = ["WeatherMySQLClient", "run_demo"]
