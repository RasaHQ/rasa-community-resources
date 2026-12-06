# Mantle acceptance test check (Rasa Pro 3.22.3).
# Each case writes one test file with one test case and one user step carrying the assertion list under test,
# then reads it with rasa.e2e_test.utils.io.read_test_cases, the reader the test command uses. Nothing is run:
# no agent is started and no assertion is evaluated against a conversation.
# Grading: a valid case needs no exception and a parsed assertion list whose types equal the expected types.
# A refused case needs an exception whose text carries every expected fragment (the key or name under test).
# Every outcome and the exception text are printed in full for each case (not assumed). The refused-case fragments are the key under test only;
# the exact diagnostics are hand-graded after the run, because a generic schema error can contain an input key and 'calls' also matches 'allow_extra_calls'. Observed cases are printed only.
import os, sys, shutil, tempfile, warnings, platform, hashlib, importlib.metadata as m
from pathlib import Path
import yaml

os.environ["DEEPGRAM_API_KEY"] = "dummy-not-a-key"
os.environ["ANTHROPIC_API_KEY"] = "dummy-not-a-key"
warnings.simplefilter("ignore")
print("rasa-pro", m.version("rasa-pro"), "python", platform.python_version(), platform.machine())
print("probe sha256", hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
from rasa.e2e_test.utils.io import read_test_cases

work = Path(tempfile.mkdtemp())
tests = work / "tests"
tests.mkdir()


def read_case(assertions):
    for f in tests.glob("*.yml"):
        f.unlink()
    doc = {"test_cases": [{"test_case": "release_rule", "steps": [{"user": "I want to return an order", "assertions": assertions}]}]}
    (tests / "case.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    suite = read_test_cases(str(tests))
    types = []
    for tc in suite.test_cases:
        for step in tc.steps:
            for a in (getattr(step, "assertions", None) or []):
                types.append(a.type() if hasattr(a, "type") else type(a).__name__)
    return types


TE_LOCAL = {"tool_executed": {"tool_name": "check_stock", "source": "local"}}
# label, assertions list, kind, expected (valid: list of types; refused: tuple of fragments)
cases = [
    ("skill activated", [{"skill_activated": {"skill_id": "return_an_order"}}], "valid", ["skill_activated"]),
    ("skill completed", [{"skill_completed": {"skill_id": "return_an_order"}}], "valid", ["skill_completed"]),
    ("local tool executed", [TE_LOCAL], "valid", ["tool_executed"]),
    ("tool from an mcp server executed", [{"tool_executed": {"tool_name": "lookup", "source": "mcp", "mcp_server": "orders"}}], "valid", ["tool_executed"]),
    ("two tools in one turn, in order, no extras", [{"tools_within_one_turn": {"ordered": True, "allow_extra_calls": False, "calls": [TE_LOCAL, {"tool_executed": {"tool_name": "book_return", "source": "local"}}]}}], "valid", ["tools_within_one_turn"]),
    ("bot did not utter a phrase", [{"bot_did_not_utter": {"text_matches": "refund guaranteed"}}], "valid", ["bot_did_not_utter"]),
    ("memory was set with a value", [{"memory_was_set": [{"name": "order_number", "value": "48213"}]}], "valid", ["memory_was_set"]),
    ("ordered block entered", [{"ordered_block_entered": {"skill_id": "return_an_order", "block_id": "check_window"}}], "valid", ["ordered_block_entered"]),
    ("a required check and a forbidden check as separate list items", [{"skill_completed": {"skill_id": "return_an_order"}}, {"bot_did_not_utter": {"text_matches": "refund guaranteed"}}], "valid", ["skill_completed", "bot_did_not_utter"]),
    ("skill activated without a skill id", [{"skill_activated": {}}], "refused", ("skill_id",)),
    ("skill activated with a step id", [{"skill_activated": {"skill_id": "return_an_order", "step_id": "s1"}}], "refused", ("step_id",)),
    ("tool source remote", [{"tool_executed": {"tool_name": "check_stock", "source": "remote"}}], "refused", ("source",)),
    ("mcp tool without a server", [{"tool_executed": {"tool_name": "lookup", "source": "mcp"}}], "refused", ("mcp_server",)),
    ("local tool with a server", [{"tool_executed": {"tool_name": "check_stock", "source": "local", "mcp_server": "orders"}}], "refused", ("mcp_server",)),
    ("two tools rule with one call", [{"tools_within_one_turn": {"ordered": True, "allow_extra_calls": False, "calls": [TE_LOCAL]}}], "refused", ("calls",)),
    ("two tools rule without allow_extra_calls", [{"tools_within_one_turn": {"ordered": True, "calls": [TE_LOCAL, {"tool_executed": {"tool_name": "book_return", "source": "local"}}]}}], "refused", ("allow_extra_calls",)),
    ("memory was set with a null value", [{"memory_was_set": [{"name": "order_number", "value": None}]}], "refused", ("value",)),
    ("assertion name with a typo", [{"skil_activated": {"skill_id": "return_an_order"}}], "refused", ("skil_activated",)),
    ("empty assertion list (observed only)", [], "observed", None),
    ("two assertions in one list item (observed only)", [{"skill_activated": {"skill_id": "return_an_order"}, "skill_completed": {"skill_id": "return_an_order"}}], "observed", None),
    ("bot uttered a named reply (observed only)", [{"bot_uttered": {"utter_name": "confirm_stock"}}], "observed", None),
    ("tool arguments written as text (observed only)", [{"tool_executed": {"tool_name": "check_stock", "source": "local", "arguments": "plant"}}], "observed", None),
]

bad = 0
for label, assertions, kind, expected in cases:
    try:
        types, err = read_case(assertions), None
    except (Exception, SystemExit) as e:
        types, err = None, f"{type(e).__name__}: {e}".replace("\n", " / ")
    if kind == "valid":
        ok = err is None and types == expected
    elif kind == "refused":
        ok = err is not None and all(x in err for x in expected)
    else:
        ok = True
    bad += 0 if ok else 1
    print(f"[{'ok' if ok else 'UNEXPECTED'}] {label} ({kind}) | {'parsed ' + repr(types) if err is None else 'RAISED'}")
    if err:
        print("    error:", err)
shutil.rmtree(work)
print("unexpected outcomes:", bad)
sys.exit(1 if bad else 0)
