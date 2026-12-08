# Mantle speech model group language map check (Rasa Pro 3.22.3).
# Each case is a speech model group written into the Mantle quickstart's integrations.yml and run through
#  (a) rasa.mantle.config.speech_model_group.resolve_speech_model_group (direct), and
#  (b) rasa.mantle.validation.collect_project_findings on the whole project, with the channel naming the group.
# Grading: a valid case needs direct VALID and the baseline finding count with no finding naming the group;
# a refused case needs direct REFUSED with BOTH the expected field name and reason in the message and, in the project, at least one finding naming
# the group whose message carries the fragment. The number and codes of project findings are printed per case
# (not assumed). Environment values are assigned, never inherited.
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
print("agent.yml sha256", hashlib.sha256((proj / "agent.yml").read_bytes()).hexdigest())
from rasa.mantle.validation import collect_project_findings
from rasa.mantle.config.speech_model_group import resolve_speech_model_group

base = yaml.safe_load((proj / "integrations.yml").read_text())
KEY = "${DEEPGRAM_API_KEY}"
NOVA = {"provider": "deepgram", "api_key": KEY, "language_map": {"en": {"language": "en", "model": "nova-3"}}}
FLUX = {"provider": "deepgram_flux", "api_key": KEY, "language_map": {"en": {"language": "en", "model": "flux-general-en"}}}
TTS = {"provider": "deepgram", "api_key": KEY, "language_map": {"en": {"model": "aura-2-thalia-en"}}}
LLM = {"provider": "anthropic", "model": "claude-haiku-4-5", "api_key": "${ANTHROPIC_API_KEY}"}

# label, slot, models list, kind, expected (field or entry text, reason); both must appear in the direct message and in a project finding
EXTRA = "Extra inputs are not permitted"
def with_map(base, entries):
    return {**{k: v for k, v in base.items() if k != "language_map"}, "language_map": entries}


cases = [
    ("nova with english and spanish entries", "asr", [with_map(NOVA, {"en": {"language": "en", "model": "nova-3"}, "es": {"language": "es", "model": "nova-3"}})], "valid", None),
    ("nova with three language entries", "asr", [with_map(NOVA, {"en": {"language": "en", "model": "nova-3"}, "es": {"language": "es", "model": "nova-3"}, "fr": {"language": "fr", "model": "nova-3"}})], "valid", None),
    ("flux with english and a second entry", "asr", [with_map(FLUX, {"en": {"language": "en", "model": "flux-general-en"}, "es": {"language": "es", "model": "flux-general-en"}})], "valid", None),
    ("text to speech with english and spanish entries", "tts", [with_map(TTS, {"en": {"model": "aura-2-thalia-en"}, "es": {"model": "aura-2-celeste-es"}})], "valid", None),
    ("nova second entry without a language", "asr", [with_map(NOVA, {"en": {"language": "en", "model": "nova-3"}, "es": {"model": "nova-3"}})], "refused", ("entry for 'es'", "missing a 'language' value")),
    ("nova entry with a flux model and no language", "asr", [with_map(NOVA, {"en": {"model": "flux-general-en"}})], "refused", ("entry for 'en'", "uses the Flux model")),
    ("nova entry with a made up key", "asr", [with_map(NOVA, {"en": {"language": "en", "model": "nova-3", "speed": 2}})], "refused", ("speed", EXTRA)),
    ("flux entry with a made up key", "asr", [with_map(FLUX, {"en": {"language": "en", "model": "flux-general-en", "speed": 2}})], "refused", ("speed", EXTRA)),
    ("text to speech entry with a made up key", "tts", [with_map(TTS, {"en": {"model": "aura-2-thalia-en", "pitch": 3}})], "refused", ("pitch", EXTRA)),
    ("nova language map as a list", "asr", [{**{k: v for k, v in NOVA.items() if k != "language_map"}, "language_map": [{"language": "en", "model": "nova-3"}]}], "refused", ("language_map", "Input should be a valid dictionary")),
    ("nova entry language as a number", "asr", [with_map(NOVA, {"en": {"language": 5, "model": "nova-3"}})], "refused", ("language", "Input should be a valid string")),
    ("text to speech entry with a voice", "tts", [with_map(TTS, {"en": {"model": "aura-2-thalia-en", "voice": "thalia"}})], "observed", None),
    ("text to speech entry with only a language", "tts", [with_map(TTS, {"en": {"language": "en"}})], "observed", None),
    ("nova empty language map (observed only)", "asr", [with_map(NOVA, {})], "observed", None),
    ("nova entry key in capitals (observed only)", "asr", [with_map(NOVA, {"EN": {"language": "en", "model": "nova-3"}})], "observed", None),
    ("nova entry key that is not a language (observed only)", "asr", [with_map(NOVA, {"klingon": {"language": "en", "model": "nova-3"}})], "observed", None),
    ("nova entry language differs from its key (observed only)", "asr", [with_map(NOVA, {"en": {"language": "de", "model": "nova-3"}})], "observed", None),
]


def run_project(gid, group, slot):
    d = yaml.safe_load(yaml.safe_dump(base))
    d.setdefault("model_groups", []).append(group)
    d["channels"]["inspector"][slot] = gid
    (proj / "integrations.yml").write_text(yaml.safe_dump(d))
    return collect_project_findings(proj)


(proj / "integrations.yml").write_text(yaml.safe_dump(base))
N0 = len(collect_project_findings(proj))
print("baseline findings without any speech group:", N0)
bad = 0
for i, (label, slot, models, kind, frag) in enumerate(cases):
    gid = f"shape_{i}"
    group = {"id": gid, "models": models}
    try:
        resolve_speech_model_group(gid, [group], slot=slot)
        direct, msg = "VALID", ""
    except Exception as e:
        direct, msg = "REFUSED", str(e).replace("\n", " / ")
    try:
        f = run_project(gid, group, slot)
        mine = [str(x) for x in f if f"'{gid}'" in str(x)]
        total, err = len(f), None
    except Exception as e:
        mine, total, err = [], -1, f"{type(e).__name__}: {e}".replace("\n", " / ")
    if kind == "valid":
        ok = direct == "VALID" and err is None and total == N0 and not mine
    elif kind == "refused":
        ok = (direct == "REFUSED" and all(x in msg for x in frag) and err is None and len(mine) >= 1 and any(all(x in s for x in frag) for s in mine))
    else:
        ok = True
    bad += 0 if ok else 1
    print(f"[{'ok' if ok else 'UNEXPECTED'}] {label} ({kind}) | direct {direct} | total {total} (baseline {N0}) | {msg}")
    for s in mine:
        print("    project finding naming group:", s)
    if err:
        print("    project RAISED:", err)
print("unexpected outcomes:", bad)
shutil.rmtree(work)
sys.exit(1 if bad else 0)
