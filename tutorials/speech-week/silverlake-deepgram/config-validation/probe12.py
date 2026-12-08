# Mantle speech model group tuning settings check (Rasa Pro 3.22.3).
# Each case is a speech model group written into the Mantle quickstart's integrations.yml and run through
#  (a) rasa.mantle.config.speech_model_group.resolve_speech_model_group (direct), and
#  (b) rasa.mantle.validation.collect_project_findings on the whole project, with the channel naming the group.
# Grading: a valid case needs direct VALID and exactly the baseline findings, compared as a multiset;
# a refused case needs direct REFUSED with BOTH the expected field name and reason in the message and, in the project, at least one finding naming
# the group whose message carries the fragment. The number and codes of project findings are printed per case
# (not assumed). Observed cases print OBSERVED and assert no outcome. In every case an exception other than
# the speech group refusal is printed as ERROR and fails the run. Environment values are assigned, never inherited.
import os, sys, shutil, tarfile, tempfile, warnings, platform, hashlib, importlib.metadata as m
from collections import Counter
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
print("agent.yml sha256", hashlib.sha256((proj / "agent.yml").read_bytes()).hexdigest())
from rasa.mantle.validation import collect_project_findings
from rasa.mantle.config.speech_model_group import resolve_speech_model_group

base = yaml.safe_load((proj / "integrations.yml").read_text())
KEY = "${DEEPGRAM_API_KEY}"
NOVA = {"provider": "deepgram", "api_key": KEY, "language_map": {"en": {"language": "en", "model": "nova-3"}}}
FLUX = {"provider": "deepgram_flux", "api_key": KEY, "language_map": {"en": {"language": "en", "model": "flux-general-en"}}}
TTS = {"provider": "deepgram", "api_key": KEY, "language_map": {"en": {"model": "aura-2-thalia-en"}}}
LLM = {"provider": "anthropic", "model": "claude-haiku-4-5", "api_key": "${ANTHROPIC_API_KEY}"}

# label, slot, models list, kind, expected fragment
EXTRA = "Extra inputs are not permitted"
cases = [
    ("nova with endpointing, smart_format, utterance_end_ms", "asr", [{**NOVA, "endpointing": 300, "smart_format": False, "utterance_end_ms": 1500}], "valid", None),
    ("nova with keep_alive_interval", "asr", [{**NOVA, "keep_alive_interval": 10}], "valid", None),
    ("flux with eot_threshold and eot_timeout_ms", "asr", [{**FLUX, "eot_threshold": 0.7, "eot_timeout_ms": 3000}], "valid", None),
    ("flux with keep_alive_interval", "asr", [{**FLUX, "keep_alive_interval": 10}], "valid", None),
    ("nova with eot_threshold", "asr", [{**NOVA, "eot_threshold": 0.7}], "refused", ("eot_threshold", EXTRA)),
    ("nova with eot_timeout_ms", "asr", [{**NOVA, "eot_timeout_ms": 3000}], "refused", ("eot_timeout_ms", EXTRA)),
    ("flux with endpointing", "asr", [{**FLUX, "endpointing": 300}], "refused", ("endpointing", EXTRA)),
    ("flux with smart_format", "asr", [{**FLUX, "smart_format": False}], "refused", ("smart_format", EXTRA)),
    ("flux with utterance_end_ms", "asr", [{**FLUX, "utterance_end_ms": 1500}], "refused", ("utterance_end_ms", EXTRA)),
    ("nova with a made up setting", "asr", [{**NOVA, "endpointing_ms": 300}], "refused", ("endpointing_ms", EXTRA)),
    ("flux with a made up setting", "asr", [{**FLUX, "eot_limit": 0.7}], "refused", ("eot_limit", EXTRA)),
    ("nova endpointing as text", "asr", [{**NOVA, "endpointing": "fast"}], "refused", ("endpointing", "Input should be")),
    ("flux eot_threshold as text", "asr", [{**FLUX, "eot_threshold": "high"}], "refused", ("eot_threshold", "Input should be")),
    ("text to speech with endpointing", "tts", [{**TTS, "endpointing": 300}], "observed", None),
    ("text to speech with a made up setting", "tts", [{**TTS, "pitch": 3}], "observed", None),
    ("nova endpointing as numeric text (observed only)", "asr", [{**NOVA, "endpointing": "300"}], "observed", None),
    ("nova endpointing as a fractional number (observed only)", "asr", [{**NOVA, "endpointing": 300.5}], "observed", None),
    ("nova smart_format as the text yes (observed only)", "asr", [{**NOVA, "smart_format": "yes"}], "observed", None),
    ("flux eot_threshold as numeric text (observed only)", "asr", [{**FLUX, "eot_threshold": "0.7"}], "observed", None),
    ("nova endpointing negative (boundary observation only)", "asr", [{**NOVA, "endpointing": -1}], "observed", None),
    ("flux eot_threshold above one (boundary observation only)", "asr", [{**FLUX, "eot_threshold": 5}], "observed", None),
]


def run_project(gid, group, slot):
    d = yaml.safe_load(yaml.safe_dump(base))
    d.setdefault("model_groups", []).append(group)
    d["channels"]["inspector"][slot] = gid
    (proj / "integrations.yml").write_text(yaml.safe_dump(d))
    return collect_project_findings(proj)


(proj / "integrations.yml").write_text(yaml.safe_dump(base))
BASELINE = Counter(str(x) for x in collect_project_findings(proj))
N0 = sum(BASELINE.values())
print("baseline findings without any speech group:", N0)
bad = 0
for i, (label, slot, models, kind, frag) in enumerate(cases):
    gid = f"shape_{i}"
    group = {"id": gid, "models": models}
    try:
        resolve_speech_model_group(gid, [group], slot=slot)
        direct, msg = "VALID", ""
    except Exception as e:
        msg = str(e).replace("\n", " / ")
        direct = "REFUSED" if f"cannot be used as {slot}" in msg else "ERROR"
        if direct == "ERROR":
            msg = f"{type(e).__name__}: {msg}"
    try:
        f = run_project(gid, group, slot)
        mine = [str(x) for x in f if f"'{gid}'" in str(x)]
        found = Counter(str(x) for x in f)
        total, err = len(f), None
    except Exception as e:
        found, mine, total, err = Counter(), [], -1, f"{type(e).__name__}: {e}".replace("\n", " / ")
    broken = direct == "ERROR" or err is not None
    if kind == "valid":
        ok = direct == "VALID" and err is None and found == BASELINE
    elif kind == "refused":
        ok = (direct == "REFUSED" and all(x in msg for x in frag) and err is None and len(mine) >= 1 and any(all(x in s for x in frag) for s in mine))
    else:
        ok = True
    ok = ok and not broken
    bad += 0 if ok else 1
    status = "ERROR" if broken else "OBSERVED" if kind == "observed" else "ok" if ok else "UNEXPECTED"
    print(f"[{status}] {label} ({kind}) | direct {direct} | total {total} (baseline {N0}) | {msg}")
    for s in mine:
        print("    project finding naming group:", s)
    if err:
        print("    project RAISED:", err)
print("unexpected outcomes:", bad)
shutil.rmtree(work)
sys.exit(1 if bad else 0)
