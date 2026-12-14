"""Old name of the dependency check: it now runs tools/depcheck.py (docs/DEPENDENCIES.md), with the same arguments."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import depcheck

if __name__ == '__main__':
    sys.exit(depcheck.main(sys.argv[1:]))
