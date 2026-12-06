# Mantle confirmation gate check (Rasa Pro 3.22.3).
# Each case rewrites the quickstart's skills/check_stock/skill.md frontmatter (a tool_constraints entry for the
# check_stock tool) and, where named, a project-level responses.yml, then runs
# rasa.mantle.validation.collect_project_findings on the whole project.
# Grading: a valid case needs the baseline finding count and no new finding. A refused case needs more findings
# than the baseline and at least one finding whose text carries BOTH the expected key or name and the expected reason.
# Every new finding is printed in full for each case (not assumed). Cases marked observed are printed, not graded.
# Environment values are assigned, never inherited.
import os, sys, shutil, tarfile, tempfile, warnings, platform, hashlib, importlib.metadata as m
from pathlib import Path
import yaml

os.environ["DEEPGRAM_API_KEY"] = "dummy-not-a-key"
os.environ["ANTHROPIC_API_KEY"] = "dummy-not-a-key"
warnings.simplefilter("ignore")
print("rasa-pro", m.version("rasa-pro"), "python", platform.python_version(), platform.machine())
print("archive sha256", hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest())
work = Path(tempfile.mkdtemp())
tarfile.open(sys.argv[1]).extractall(work)
proj = work / "quickstart"
skill_path = proj / "skills" / "check_stock" / "skill.md"
original = skill_path.read_text()
print("skill.md sha256", hashlib.sha256(original.encode()).hexdigest())
print("agent.yml sha256", hashlib.sha256((proj / "agent.yml").read_bytes()).hexdigest())
_, fm_text, body = original.split("---\n", 2)
base_fm = yaml.safe_load(fm_text)
from rasa.mantle.validation import collect_project_findings


def write_case(constraints_yaml, responses):
    skill_path.write_text("---\n" + fm_text.rstrip("\n") + "\n" + constraints_yaml + "---\n" + body)
    rp = proj / "responses.yml"
    if rp.exists():
        rp.unlink()
    if responses is not None:
        rp.write_text(yaml.safe_dump({"responses": responses}))


def gate(inner):
    return "tool_constraints:\n  - check_stock:\n" + "".join("      " + line + "\n" for line in inner.strip("\n").split("\n"))


def reset():
    skill_path.write_text(original)
    rp = proj / "responses.yml"
    if rp.exists():
        rp.unlink()


reset()
from collections import Counter
before = Counter(str(f) for f in collect_project_findings(proj))
N0 = sum(before.values())
print("baseline findings:", N0)
OK_RESP = {"confirm_stock": [{"text": "Shall I check the stock?"}], "stock_denied": [{"text": "Fine, I will not check."}]}

# label, constraints yaml, responses, kind, expected (key or name, reason)
cases = [
    ("gate on, no response names", gate("requires_confirmation:\n  enabled: true"), None, "valid", None),
    ("gate on, both response names defined", gate("requires_confirmation:\n  enabled: true\n  utter_for_confirmation: confirm_stock\n  utter_on_user_denial: stock_denied"), OK_RESP, "valid", None),
    ("enabled as the quoted text true", gate("requires_confirmation:\n  enabled: 'true'"), None, "refused", ("enabled", "must be a boolean")),
    ("gate written with a blank value (null), not an empty mapping", gate("requires_confirmation:"), None, "refused", ("requires_confirmation", "must be a mapping")),
    ("made up key under the gate", gate("requires_confirmation:\n  enabled: true\n  ask_twice: true"), None, "refused", ("ask_twice", "Unknown key(s)")),
    ("made up key beside the gate", gate("needs_confirmation:\n  enabled: true"), None, "refused", ("needs_confirmation", "Unknown key(s)")),
    ("confirmation response not defined anywhere", gate("requires_confirmation:\n  enabled: true\n  utter_for_confirmation: confirm_missing"), OK_RESP, "refused", ("confirm_missing", "defined in any responses.yml")),
    ("denial response not defined anywhere", gate("requires_confirmation:\n  enabled: true\n  utter_on_user_denial: denied_missing"), OK_RESP, "refused", ("denied_missing", "defined in any responses.yml")),
    ("confirmation response is a number", gate("requires_confirmation:\n  enabled: true\n  utter_for_confirmation: 5"), None, "refused", ("utter_for_confirmation", "must be a string")),
    ("a response named by the gate has blank text", gate("requires_confirmation:\n  enabled: true\n  utter_for_confirmation: confirm_stock"), {"confirm_stock": [{"text": "   "}]}, "refused", ("confirm_stock", "empty")),
    ("blank response defined but not referenced by any gate (control, observed only)", gate("requires_confirmation:\n  enabled: true"), {"confirm_stock": [{"text": "   "}]}, "observed", None),
    ("enabled as the bare word yes (observed only)", gate("requires_confirmation:\n  enabled: yes"), None, "observed", None),
    ("enabled false with response names (observed only)", gate("requires_confirmation:\n  enabled: false\n  utter_for_confirmation: confirm_missing"), None, "observed", None),
    ("gate for a tool the skill does not have (observed only)", "tool_constraints:\n  - no_such_tool:\n      requires_confirmation:\n        enabled: true\n", None, "observed", None),
    ("gate written as true instead of a mapping (observed only)", gate("requires_confirmation: true"), None, "observed", None),
]

bad = 0
for label, constraints, responses, kind, frag in cases:
    write_case(constraints, responses)
    try:
        findings = collect_project_findings(proj)
        after = Counter(str(f) for f in findings)
        new = sorted((after - before).elements())
        total, err = len(findings), None
    except Exception as e:
        new, total, err = [], -1, f"{type(e).__name__}: {e}".replace("\n", " / ")
    if kind == "valid":
        ok = err is None and total == N0 and not new
    elif kind == "refused":
        ok = err is None and total > N0 and any(all(x in s for x in frag) and "severity='error'" in s for s in new)
    else:
        ok = True
    bad += 0 if ok else 1
    print(f"[{'ok' if ok else 'UNEXPECTED'}] {label} ({kind}) | total {total} (baseline {N0}) | new {len(new)}")
    for s in new:
        print("    new finding:", s.replace("\n", " / "))
    if err:
        print("    project RAISED:", err)
reset()
print("unexpected outcomes:", bad)
shutil.rmtree(work)
sys.exit(1 if bad else 0)
