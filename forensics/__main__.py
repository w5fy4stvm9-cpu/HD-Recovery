"""`py -m forensics` runs the command line in `forensics/cli.py`."""
import sys

from forensics.cli import main

if __name__ == '__main__':
    sys.exit(main())
