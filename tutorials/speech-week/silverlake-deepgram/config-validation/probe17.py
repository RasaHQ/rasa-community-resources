# Where Rasa Pro notices a missing speech key (Rasa Pro 3.22.3, Mantle project).
# Part A calls DeepgramTTS.get_request_headers(DeepgramTTSConfig(...)), the static method that resolves the key
# before a text to speech connection is opened. It opens no connection and makes no network call. The environment
# is assigned or unset for every case; nothing is inherited. Values are synthetic markers and are never printed:
# a resolved key is compared in memory with the expected header "Token <marker>" and only the match result is
# printed; every message is redacted before printing, a marker found in a message fails the case, and every
# printed line is scanned for markers (the final line reports the count).
# Config construction and the header helper are separate steps, so an error is attributed to the right one.
# Part B runs rasa.mantle.validation.collect_project_findings on a copy of the quickstart with the key variables
# unset, empty and set, and prints the finding count and every finding (observed only).
# Scope: the offline text to speech header helper and the exact project validator fixture; the speech to text side
# and deployment timing are not measured.
import os, sys, shutil, tarfile, tempfile, warnings, platform, hashlib, importlib.metadata as m
from pathlib import Path
import yaml

warnings.simplefilter("ignore")
MARK1 = "synthetic-marker-one-12345"
MARK2 = "synthetic-marker-two-67890"
MARKERS = (MARK1, MARK2)
NAMES = ("DEEPGRAM_API_KEY", "ANTHROPIC_API_KEY", "OTHER_SPEECH_KEY")
for name in NAMES:
    os.environ.pop(name, None)
leaks = 0


def emit(text):
    global leaks
    if any(mk in text for mk in MARKERS):
        leaks += 1
        text = text.replace(MARK1, "<LEAK>").replace(MARK2, "<LEAK>")
    print(text)


def scrub(text):
    """Count marker hits in the original text, then return the redacted text. Every message goes through here."""
    global leaks
    if any(mk in text for mk in MARKERS):
        leaks += 1
    return text.replace(MARK1, "<value>").replace(MARK2, "<value>")


emit("rasa-pro " + m.version("rasa-pro") + " python " + platform.python_version() + " " + platform.machine())
emit("probe sha256 " + hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
emit("archive sha256 " + hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest())
from rasa.api.voice.tts.v1.deepgram import DeepgramTTS, DeepgramTTSConfig


def setenv(**kw):
    for name in NAMES:
        os.environ.pop(name, None)
    for k, v in kw.items():
        os.environ[k] = v


def run_case(api_key, expected_marker):
    """Return (stage, outcome, text): stage is construct or header; outcome is matched, mismatch, nokey or raised."""
    try:
        cfg = DeepgramTTSConfig(api_key=api_key) if api_key is not None else DeepgramTTSConfig()
    except Exception as e:
        return "construct", "raised", f"{type(e).__name__}: {e}".replace("\n", " / ")
    try:
        headers = DeepgramTTS.get_request_headers(cfg)
    except Exception as e:
        return "header", "raised", f"{type(e).__name__}: {e}".replace("\n", " / ")
    if expected_marker is None:
        auth = headers.get("Authorization")
        if auth is None:
            return "header", "header absent", ""
        cred = auth[len("Token "):] if auth.startswith("Token ") else None
        if cred is None:
            return "header", "other header", ""
        if cred == "":
            return "header", "empty credential", ""
        if cred.strip() == "":
            return "header", "whitespace-only credential, no error", ""
        return "header", "credential present", ""
    return "header", ("matched" if headers.get("Authorization") == f"Token {expected_marker}" else "mismatch"), ""


# label, env, api_key, kind, expected header marker (valid) or expected fragments (refused)
cases = [
    ("reference to the default variable, variable set", {"DEEPGRAM_API_KEY": MARK1}, "${DEEPGRAM_API_KEY}", "valid", MARK1),
    ("reference to another variable, both variables set to different values", {"DEEPGRAM_API_KEY": MARK1, "OTHER_SPEECH_KEY": MARK2}, "${OTHER_SPEECH_KEY}", "valid", MARK2),
    ("no api_key, default variable set", {"DEEPGRAM_API_KEY": MARK1}, None, "valid", MARK1),
    ("reference, variable not set", {}, "${DEEPGRAM_API_KEY}", "refused", ("DEEPGRAM_API_KEY", "is not set")),
    ("reference, variable set to an empty string", {"DEEPGRAM_API_KEY": ""}, "${DEEPGRAM_API_KEY}", "refused", ("DEEPGRAM_API_KEY", "is not set")),
    ("no api_key, default variable not set", {}, None, "refused", ("DEEPGRAM_API_KEY", "has no API key")),
    ("reference to another variable that is not set, default variable set", {"DEEPGRAM_API_KEY": MARK1}, "${OTHER_SPEECH_KEY}", "refused", ("OTHER_SPEECH_KEY", "is not set")),
    ("literal value in api_key", {"DEEPGRAM_API_KEY": MARK1}, MARK2, "refused", ("api_key", "literal")),
    ("reference, variable set to spaces only (observed only)", {"DEEPGRAM_API_KEY": "   "}, "${DEEPGRAM_API_KEY}", "observed", None),
]
bad = 0
for label, env, api_key, kind, exp in cases:
    setenv(**env)
    stage, outcome, text = run_case(api_key, exp if kind == "valid" else None)
    leak = any(mk in text for mk in MARKERS)
    if leak:
        leaks += 1
    if kind == "valid":
        ok = outcome == "matched" and not leak
    elif kind == "refused":
        ok = stage == "header" and outcome == "raised" and all(x in text for x in exp) and not leak
        if label.startswith("literal"):
            ok = ok or (outcome == "raised" and all(x in text for x in exp) and not leak)
    else:
        ok = not leak
    bad += 0 if ok else 1
    emit(f"[{'ok' if ok else 'UNEXPECTED'}] A: {label} ({kind}) | stage {stage} | {outcome} | marker in message: {'yes' if leak else 'no'}")
    if text:
        emit("    error: " + scrub(text))

# Part B: project check with the quickstart.
work = Path(tempfile.mkdtemp())
tarfile.open(sys.argv[1]).extractall(work)
proj = work / "quickstart"
from rasa.mantle.validation import collect_project_findings
base = yaml.safe_load((proj / "integrations.yml").read_text())


def with_speech(d):
    d = yaml.safe_load(yaml.safe_dump(d))
    d.setdefault("model_groups", []).append({"id": "speech_asr", "models": [{"provider": "deepgram", "api_key": "${DEEPGRAM_API_KEY}", "language_map": {"en": {"language": "en", "model": "nova-3"}}}]})
    d["channels"]["inspector"]["asr"] = "speech_asr"
    return d


part_b = [
    ("quickstart, both variables not set", {}, base),
    ("quickstart, anthropic variable set to an empty string", {"ANTHROPIC_API_KEY": ""}, base),
    ("quickstart, anthropic variable set", {"ANTHROPIC_API_KEY": MARK1}, base),
    ("quickstart plus a speech group, deepgram variable not set", {"ANTHROPIC_API_KEY": MARK1}, with_speech(base)),
    ("quickstart plus a speech group, deepgram variable set to an empty string", {"ANTHROPIC_API_KEY": MARK1, "DEEPGRAM_API_KEY": ""}, with_speech(base)),
    ("quickstart plus a speech group, deepgram variable set", {"ANTHROPIC_API_KEY": MARK1, "DEEPGRAM_API_KEY": MARK2}, with_speech(base)),
]
for label, env, doc in part_b:
    setenv(**env)
    (proj / "integrations.yml").write_text(yaml.safe_dump(doc))
    try:
        f = [str(x) for x in collect_project_findings(proj)]
        emit(f"[ok] B: {label} (observed) | findings {len(f)}")
        for s in f:
            emit("    finding: " + scrub(s.replace("\n", " / ")))
    except Exception as e:
        emit(f"[ok] B: {label} (observed) | RAISED {type(e).__name__}: " + scrub(str(e).replace("\n", " / ")))
shutil.rmtree(work)
bad += 1 if leaks else 0
emit("marker leaks in printed output: " + str(leaks))
emit("unexpected outcomes: " + str(bad))
sys.exit(1 if bad else 0)
