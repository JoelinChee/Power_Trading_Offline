# Power_Trading_Offline

Power_Trading_Offline is a small Python/MySQL demonstration project. It builds a weather database, creates one table per day, writes 24 hourly weather rows for each day, enriches the rows with humidity, updates wind speed, deletes an old date range, and finally queries the remaining 01:00 rows.

The current design separates business workflow code from database operation code:

- `weather_mysql.py` owns the weather workflow and mock data generation.
- `mysql_adapter/add/` owns create/insert/update-style factory operations.
- `mysql_adapter/change/` owns update/increment factory operations.
- `mysql_adapter/delete/` owns delete/drop factory operations.
- `mysql_adapter/inquire/` owns read/query factory operations.
- `mysql_adapter/login/` owns connection open/close factory operations.
- `main.py` is the command-line entrypoint.

## Requirements

- Python 3.8 or newer.
- A running MySQL server.
- A MySQL user with permission to create databases and tables.
- `mysql-connector-python` installed in the active Python environment.

Install the Python dependency if needed:

```bash
python3 -m pip install mysql-connector-python
```

## Environment Setup

The project includes a setup script that redirects Python bytecode cache files into `generated/` instead of scattering `__pycache__` directories through the source tree.

From the project root:

```bash
source scripts/setup.sh
```

After sourcing the script, Python uses:

```text
PYTHONPYCACHEPREFIX=/home/joelin/Power_Trading_Offline/generated
```

## Running the Demo

The default demo currently connects with these values in `weather_mysql.py`:

```python
WeatherMySQLClient(host="localhost", user="joelin", password="1")
```

Run the project from the repository root:

```bash
python3 main.py
```

or directly:

```bash
python3 weather_mysql.py
```

## Demo Workflow

The demo performs the following steps:

1. Logs in to the MySQL server.
2. Creates the `weather` database if it does not exist.
3. Selects the `weather` database.
4. Creates one daily table for each date from `2026-01-01` through today.
5. Inserts 24 hourly rows per table with timestamp, weather state, and wind speed.
6. Adds humidity values to every hourly row.
7. Increases every wind speed value by `0.1`.
8. Deletes daily tables from `2026-01-01` through `2026-05-31`.
9. Queries the 01:00 row from every remaining daily table.
10. Closes the MySQL connection.

## Table Design

Each day is stored in a separate table named:

```text
weather_YYYYMMDD
```

Each table contains:

| Column | Type | Meaning |
| --- | --- | --- |
| `hour_time` | `DATETIME NOT NULL` | Hour timestamp and primary key. |
| `weather` | `VARCHAR(20) NOT NULL` | Mock weather state. |
| `wind_speed_kmh` | `DECIMAL(5,2) NOT NULL` | Mock wind speed. |
| `humidity_pct` | `TINYINT UNSIGNED DEFAULT NULL` | Humidity added after base insertion. |

## Architecture

The project uses a factory pattern for database operations. Each adapter subpackage has:

- A base operation class with an `execute()` method.
- One or more concrete operation classes.
- A factory class that creates operation instances.

This keeps the workflow layer expressive while keeping SQL construction inside the adapter layer.

### Add Factory

`mysql_adapter/add/add.py` provides operations for:

- Creating databases.
- Selecting a database.
- Creating tables from structured metadata.
- Running custom single or batch write statements.
- Batch inserting/upserting rows.
- Batch updating columns by key.

### Change Factory

`mysql_adapter/change/change.py` provides operations for:

- Running custom update statements.
- Running batch update statements.
- Incrementing a numeric column for many key-matched rows.

### Delete Factory

`mysql_adapter/delete/delete.py` provides operations for:

- Running custom delete/drop statements.
- Running batch delete statements.
- Dropping a table if it exists.

### Inquire Factory

`mysql_adapter/inquire/inquire.py` provides operations for:

- Fetching all rows from a query.
- Fetching one row from a query.
- Listing table names by pattern.
- Fetching rows by hour from a table.

### Login Factory

`mysql_adapter/login/login.py` provides operations for:

- Creating a MySQL connection from immutable login config.
- Closing an optional active connection.

## Code Style Notes

- The workflow layer avoids raw database command strings such as `SELECT`, `UPDATE`, or `SHOW TABLES`.
- Factory modules own SQL construction and execution.
- Dynamic MySQL identifiers are backtick-quoted after basic validation.
- Public functions include docstrings explaining intent, arguments, and return values.
- The demo uses deterministic mock data so repeated runs are predictable.

## Project Layout

```text
Power_Trading_Offline/
├── main.py
├── weather_mysql.py
├── README.md
├── scripts/
│   └── setup.sh
├── generated/
└── mysql_adapter/
	├── add/
	│   └── add.py
	├── change/
	│   └── change.py
	├── delete/
	│   └── delete.py
	├── inquire/
	│   └── inquire.py
	├── login/
	│   └── login.py
	└── weather_mysql.py
```

## Customizing Connection Settings

For quick local testing, edit the client construction in `run_demo()`:

```python
client = WeatherMySQLClient(host="localhost", user="joelin", password="1")
```

For production-style use, prefer reading credentials from environment variables or a secret manager instead of hardcoding them.

## Troubleshooting

If Python cannot import `mysql.connector`, install the connector package:

```bash
python3 -m pip install mysql-connector-python
```

If MySQL refuses the connection, verify:

- MySQL server is running.
- Host and port are correct.
- User and password are correct.
- The user has permissions to create databases and tables.

If generated bytecode appears in source folders, source the setup script before running Python:

```bash
source scripts/setup.sh
```