"""Starts the app, or explains in one message why it cannot start."""

import sys


def main() -> None:
    try:
        # Settings are read during this import.
        from .app import serve
        serve()
    except RuntimeError as exc:
        if type(exc).__name__ != "SettingsError":
            raise
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
