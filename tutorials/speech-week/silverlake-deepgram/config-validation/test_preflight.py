"""Check exit codes and output from the launch preflight with synthetic values."""

import json
import subprocess
import sys
from pathlib import Path

PREFLIGHT = Path(__file__).with_name("preflight.py")
SPEECH = "DEEPGRAM_API_KEY"
MODEL = "ANTHROPIC_API_KEY"
SYNTHETIC = "synthetic-test-value"
CASES = (
    ("unset", (SPEECH,), {}, (SPEECH,)),
    ("empty", (SPEECH,), {SPEECH: ""}, (SPEECH,)),
    ("spaces-only", (SPEECH,), {SPEECH: "   "}, (SPEECH,)),
    ("tab-plus-space", (SPEECH,), {SPEECH: "\t "}, (SPEECH,)),
    ("set", (SPEECH,), {SPEECH: SYNTHETIC}, ()),
    ("mixed", (SPEECH, MODEL), {SPEECH: SYNTHETIC}, (MODEL,)),
    ("both-missing", (SPEECH, MODEL), {}, (SPEECH, MODEL)),
    ("both-set", (SPEECH, MODEL), {SPEECH: SYNTHETIC, MODEL: SYNTHETIC}, ()),
)

for case, variables, env, missing in CASES:
    result = subprocess.run(
        [sys.executable, "-B", str(PREFLIGHT), *variables],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    row = {
        "case": case,
        "argv": [PREFLIGHT.name, *variables],
        "exit": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }
    expected_stderr = "".join(f"{name}\n" for name in missing)
    if (row["exit"], row["stdout"], row["stderr"]) != (
        int(bool(missing)), "", expected_stderr
    ):
        sys.exit(f"{case}: preflight exit status or output differed")
    print(json.dumps(row))
