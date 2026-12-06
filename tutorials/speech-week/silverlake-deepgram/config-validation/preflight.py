import os
import sys

missing = [name for name in sys.argv[1:] if not os.environ.get(name, "").strip()]
for name in missing:
    print(name, file=sys.stderr)
sys.exit(1 if missing else 0)
