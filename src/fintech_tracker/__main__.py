"""Allow running the sync module via python -m fintech_tracker."""

from fintech_tracker.sync import main
import sys

if __name__ == "__main__":
    sys.exit(main())
