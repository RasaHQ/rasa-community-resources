# Each case enters the Mantle fixture as a speech model group, then runs through
#  (a) rasa.mantle.config.speech_model_group.resolve_speech_model_group (the model-group validator), and
#  (b) rasa.mantle.validation.collect_project_findings on the whole project, with the channel
#      pointing at the group id.
# Negative controls must be refused with the quoted messages, so a pass is not vacuous.
import hashlib
import importlib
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
print("rasa-pro", importlib.metadata.version("rasa-pro"), "python", platform.python_version(), platform.machine())
legacy_engine = "rasa.core.channels.voice_stream.asr.deepgram.engine"
try:
    importlib.import_module(legacy_engine)
except ModuleNotFoundError as error:
    if error.name != legacy_engine:
        raise
    print("Legacy Deepgram engine import is absent.")
else:
    raise SystemExit("Expected the legacy Deepgram engine import to fail.")

for module in ("rasa.api.voice.asr.v1.deepgram", "rasa.api.voice.tts.v1.deepgram"):
    importlib.import_module(module)
    print(f"Imported {module}.")

fixture = Path(__file__).resolve().parent / "fixture"
workspace = tempfile.TemporaryDirectory(prefix="mantle-speech-config-")
proj = Path(workspace.name) / "project"
shutil.copytree(fixture, proj)
print("agent.yml sha256", hashlib.sha256((proj / "agent.yml").read_bytes()).hexdigest())
from rasa.mantle.validation import collect_project_findings
from rasa.mantle.config.speech_model_group import resolve_speech_model_group, _config_class
base = yaml.safe_load((proj / "integrations.yml").read_text())
KEY = "${DEEPGRAM_API_KEY}"
def group(gid, provider, **settings):
    return {"id": gid, "models": [{"provider": provider, "api_key": KEY, **settings}]}
NOVA = {"language_map": {"en": {"language": "en", "model": "nova-3"}}}
FLUX = {"language_map": {"en": {"language": "en", "model": "flux-general-en"}}}
TTS = {"language_map": {"en": {"model": "aura-2-thalia-en"}}}
cases = [  # label, slot, provider, settings, expect_valid
 ("nova map-only [guide example: nova language_map]", "asr", "deepgram", NOVA, True),
 ("nova map entry without language", "asr", "deepgram", {"language_map": {"en": {"model": "nova-3"}}}, False),
 ("nova top-level model plus map", "asr", "deepgram", {"model": "nova-3", **NOVA}, False),
 ("nova top-level model only", "asr", "deepgram", {"model": "nova-3", "language": "en"}, True),
 ("nova flux model name in entry", "asr", "deepgram", {"language_map": {"en": {"language": "en", "model": "flux-general-en"}}}, True),
 ("flux map-only", "asr", "deepgram_flux", FLUX, True),
 ("flux map entry without language", "asr", "deepgram_flux", {"language_map": {"en": {"model": "flux-general-en"}}}, True),
 ("flux top-level model plus map", "asr", "deepgram_flux", {"model": "flux-general-en", **FLUX}, False),
 ("tts map-only", "tts", "deepgram", TTS, True),
]
for slot, provider, s in (("asr", "deepgram", NOVA), ("asr", "deepgram_flux", FLUX), ("tts", "deepgram", TTS)):
    for tag, rc, ok in (("reconnect omitted", None, True), ("reconnect max_attempts 0", {"max_attempts": 0}, True),
                        ("reconnect max_attempts 5", {"max_attempts": 5}, True),
                        ("reconnect max_attempts -1", {"max_attempts": -1}, False),
                        ("reconnect unknown key retries", {"retries": 5}, False)):
        cases.append((f"{provider} {slot} {tag}", slot, provider, ({**s, "reconnect": rc} if rc is not None else dict(s)), ok))
EXPECT = {
 "nova map entry without language": "missing a 'language' value",
 "nova top-level model plus map": "Cannot specify both",
 "flux top-level model plus map": "Cannot specify both",
 "reconnect max_attempts -1": "greater than or equal to 0",
 "reconnect unknown key retries": "Extra inputs are not permitted",
}
def expected_fragment(label):
    for k, v in EXPECT.items():
        if k in label: return v
    return None
bad = 0
for i, (label, slot, provider, settings, expect) in enumerate(cases):
    gid = f"probe_{i}"
    g = group(gid, provider, **settings)
    caught = []
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            resolve_speech_model_group(gid, [g], slot=slot); direct = "VALID"; msg = ""
        except Exception as e:
            direct = "REFUSED"; msg = str(e).replace("\n", " / ")
        caught = [str(x.message)[:140] for x in w if issubclass(x.category, FutureWarning)]
    d = yaml.safe_load(yaml.safe_dump(base)); d.setdefault("model_groups", []).append(g)
    d["channels"]["inspector"][slot] = gid
    (proj / "integrations.yml").write_text(yaml.safe_dump(d))
    try:
        f = collect_project_findings(proj)
        mine = [str(x) for x in f if gid in str(x)]
        proj_res = f"{len(f)} findings total, {len(mine)} naming {gid}" + ("" if not mine else ": " + " ## ".join(mine))
    except Exception as e:
        mine = [str(e)]; proj_res = "RAISED " + type(e).__name__ + " " + str(e).replace("\n", " / ")
    frag = expected_fragment(label)
    direct_ok = (direct == "VALID") == expect and (expect or (frag is not None and frag in msg))
    project_ok = (not mine) == expect
    flag = "ok" if direct_ok else "UNEXPECTED-DIRECT"
    if not project_ok: flag += " UNEXPECTED-PROJECT(validator ignores or flags differently: resolver-only evidence)"

    bad += flag != "ok"
    print(f"[{flag}] {label} | direct {direct} | project {proj_res} | {msg} {('warnings: ' + ' ## '.join(caught)) if caught else ''}")
print("--- engine config classes and reconnect defaults through the Mantle registry")
for provider, slot, s in (("deepgram", "asr", NOVA), ("deepgram_flux", "asr", FLUX), ("deepgram", "tts", TTS)):
    cls = _config_class(provider, slot)
    r = cls.model_validate({k: v for k, v in s.items()}).reconnect
    print(provider, slot, cls.__module__ + "." + cls.__name__, r.model_dump())
print("unexpected outcomes:", bad)
workspace.cleanup()
sys.exit(1 if bad else 0)
