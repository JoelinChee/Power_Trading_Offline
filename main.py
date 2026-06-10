"""Command-line entrypoint for the weather MySQL demonstration."""

from weather_mysql import run_demo


def main() -> None:
    """Run the complete weather database demo workflow."""
    run_demo()


if __name__ == "__main__":
    main()
