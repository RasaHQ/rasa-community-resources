# Mantle responses.yml reply check (Rasa Pro 3.22.3).
# Each case writes a project-level responses.yml (reply variants) into the quickstart, then runs
# rasa.mantle.validation.collect_project_findings on the whole project.
# Grading: a valid case needs the baseline finding count and no new finding. A refused case needs more findings
# than the baseline and at least one error-severity new finding whose text carries BOTH the response name and the offending key or word.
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


def write_case(responses):
    (proj / "responses.yml").write_text(yaml.safe_dump({"responses": responses}))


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
# label, responses mapping, kind, expected (response name, key or word)
cases = [
    ("one text reply", {"r_text": [{"text": "Hello"}]}, "valid", None),
    ("two wordings, no conditions", {"r_two": [{"text": "Hello"}, {"text": "Hi there"}]}, "valid", None),
    ("two buttons, one without a payload", {"r_buttons": [{"text": "Pick one", "buttons": [{"title": "Yes", "payload": "yes"}, {"title": "No"}]}]}, "valid", None),
    ("a custom object and empty text", {"r_custom": [{"text": "", "custom": {"kind": "card"}}]}, "valid", None),
    ("rephrase set to true in metadata", {"r_rephrase": [{"text": "Hello", "metadata": {"rephrase": True}}]}, "valid", None),
    ("blank text and no custom object (control for the custom-object row)", {"reply_f": [{"text": "  "}]}, "refused", ("reply_f", "empty")),
    ("variant with an unknown key image", {"reply_a": [{"text": "Hello", "image": "x.png"}]}, "refused", ("reply_a", "image")),
    ("button with a blank title", {"reply_b": [{"text": "Pick", "buttons": [{"title": "  ", "payload": "x"}]}]}, "refused", ("reply_b", "title")),
    ("button with an unknown key url", {"reply_c": [{"text": "Pick", "buttons": [{"title": "Go", "url": "x"}]}]}, "refused", ("reply_c", "url")),
    ("custom written as text", {"reply_d": [{"text": "x", "custom": "card"}]}, "refused", ("reply_d", "custom")),
    ("condition written as an empty string", {"reply_e": [{"text": "Hi", "condition": ""}, {"text": "Hello"}]}, "refused", ("reply_e", "condition")),
    ("buttons beside a button source (observed only)", {"r_both": [{"text": "Pick", "buttons": [{"title": "Go"}], "button_source": "lookup"}]}, "observed", None),
    ("reply written as a number (observed only)", {"r_number": 5}, "observed", None),
    ("every variant has a condition, no default (observed only)", {"r_nodefault": [{"text": "A", "condition": "session.user.known == true"}, {"text": "B", "condition": "session.user.known == false"}]}, "observed", None),
    ("condition on memory the project does not declare (observed only)", {"r_undeclared": [{"text": "A", "condition": "session.nothing.here == true"}, {"text": "B"}]}, "observed", None),
    ("rephrase written as the text yes (observed only)", {"r_rephrase_text": [{"text": "Hello", "metadata": {"rephrase": "yes"}}]}, "observed", None),
]

bad = 0
for label, responses, kind, frag in cases:
    write_case(responses)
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
