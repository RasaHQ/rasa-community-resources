# Mantle speech model group structure check (Rasa Pro 3.22.3).
# Each case enters the Mantle fixture as a speech model group, then runs through
#  (a) rasa.mantle.config.speech_model_group.resolve_speech_model_group (direct), and
#  (b) rasa.mantle.validation.collect_project_findings on the whole project, with the channel naming the group.
# Grading: a valid case needs direct VALID and the baseline finding count with no finding naming the group;
# a refused case needs direct REFUSED with the expected fragment and, in the project, at least one finding naming
# the group whose message carries the fragment. The number and codes of project findings are printed per case
# (not assumed). Environment values are assigned, never inherited.
import hashlib
import importlib.metadata
import os
import platform
import shutil
import sys
import tempfile
import warnings
from pathlib import Path
import yaml

os.environ["DEEPGRAM_API_KEY"] = "dummy-not-a-key"
os.environ["ANTHROPIC_API_KEY"] = "dummy-not-a-key"
warnings.simplefilter("ignore")
print("rasa-pro", importlib.metadata.version("rasa-pro"), "python", platform.python_version(), platform.machine())
fixture = Path(__file__).resolve().parent / "fixture"
workspace = tempfile.TemporaryDirectory(prefix="mantle-speech-config-")
proj = Path(workspace.name) / "project"
shutil.copytree(fixture, proj)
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
cases = [
    ("one Nova model for asr", "asr", [NOVA], "valid", None),
    ("one Flux model for asr", "asr", [FLUX], "valid", None),
    ("one text to speech model for tts", "tts", [TTS], "valid", None),
    ("two models in one group (asr)", "asr", [NOVA, NOVA], "refused", "must list exactly one model"),
    ("two models in one group (tts)", "tts", [TTS, TTS], "refused", "must list exactly one model"),
    ("no models in the group (asr)", "asr", [], "refused", "must list at least one model"),
    ("model without a provider (asr)", "asr", [{k: v for k, v in NOVA.items() if k != "provider"}], "refused", "is missing a provider"),
    ("unknown provider acme (asr)", "asr", [{**NOVA, "provider": "acme"}], "refused", "engine 'acme' cannot be used as asr"),
    ("flux provider used for tts", "tts", [{**TTS, "provider": "deepgram_flux"}], "refused", "requires a model starting with 'flux-'"),
    ("language model provider used for asr", "asr", [LLM], "refused", "engine 'anthropic' cannot be used as asr"),
    ("language model provider used for tts", "tts", [LLM], "refused", "engine 'anthropic' cannot be used as tts"),
    ("tts settings used for asr (observed only)", "asr", [{**TTS}], "observed", None),
    ("asr settings used for tts (observed only)", "tts", [{**NOVA}], "observed", None),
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
        ok = (direct == "REFUSED" and frag in msg and err is None and len(mine) >= 1 and any(frag in s for s in mine))
    else:
        ok = True
    bad += 0 if ok else 1
    print(f"[{'ok' if ok else 'UNEXPECTED'}] {label} ({kind}) | direct {direct} | total {total} (baseline {N0}) | {msg}")
    for s in mine:
        print("    project finding naming group:", s)
    if err:
        print("    project RAISED:", err)
print("unexpected outcomes:", bad)
workspace.cleanup()
sys.exit(1 if bad else 0)
