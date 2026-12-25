"""Allow running with `python -m anamol_wlgen`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
