# Mantle credential check for Deepgram speech model groups (Rasa Pro 3.22.3).
# Compare each project result with the fixture baseline. A credential refusal
# appears as both a credentials finding and a speech model group finding.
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
os.environ["DEEPGRAM_API_KEY"] = "dummy-not-a-key"; os.environ["ANTHROPIC_API_KEY"] = "dummy-not-a-key"  # assigned, never inherited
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
LIT = "dg-literal-secret-marker-12345"
MAP = {"language_map": {"en": {"language": "en", "model": "nova-3"}}}
TTSMAP = {"language_map": {"en": {"model": "aura-2-thalia-en"}}}
ENVMSG = "must be set as an environment variable"
def case(label, slot, provider, extra, kind, frag=None):
    return dict(label=label, slot=slot, provider=provider, extra=extra, kind=kind, frag=frag)
cases = []
for slot, provider, mp in (("asr", "deepgram", MAP), ("asr", "deepgram_flux", {"language_map": {"en": {"language": "en", "model": "flux-general-en"}}}), ("tts", "deepgram", TTSMAP)):
    t = f"{provider} {slot}"
    cases += [
      case(f"{t} api_key env reference", slot, provider, {**mp, "api_key": "${DEEPGRAM_API_KEY}"}, "valid"),
      case(f"{t} api_key literal", slot, provider, {**mp, "api_key": LIT}, "refused", "You defined the 'api_key' in model group"),
      case(f"{t} api_key literal", slot, provider, {**mp, "api_key": LIT}, "refused", ENVMSG),
      case(f"{t} api_key prefix plus reference", slot, provider, {**mp, "api_key": "pre-${DEEPGRAM_API_KEY}"}, "refused", ENVMSG),
      case(f"{t} api_key reference plus suffix", slot, provider, {**mp, "api_key": "${DEEPGRAM_API_KEY}-x"}, "refused", ENVMSG),
      case(f"{t} api_key_env", slot, provider, {**mp, "api_key_env": "DEEPGRAM_API_KEY"}, "refused", "which is no longer supported. Replace it with 'api_key: ${ENV_VAR_NAME}'."),
      case(f"{t} api_key missing (observed only)", slot, provider, dict(mp), "observed"),
    ]
def project(gid, g, slot):
    d = yaml.safe_load(yaml.safe_dump(base)); d.setdefault("model_groups", []).append(g)
    d["channels"]["inspector"][slot] = gid
    (proj / "integrations.yml").write_text(yaml.safe_dump(d))
    return collect_project_findings(proj)
# baseline: project without any speech group
(proj / "integrations.yml").write_text(yaml.safe_dump(base)); N0 = len(collect_project_findings(proj))
print("baseline findings without any speech group:", N0)
bad = 0; seen = set()
for i, c in enumerate(cases):
    gid = f"cred_{i}"; g = {"id": gid, "models": [{"provider": c["provider"], **c["extra"]}]}
    try: resolve_speech_model_group(gid, [g], slot=c["slot"]); direct, msg = "VALID", ""
    except Exception as e: direct, msg = "REFUSED", str(e).replace("\n", " / ")
    try:
        f = project(gid, g, c["slot"]); mine = [str(x) for x in f if gid in str(x)]; total = len(f); err = None
    except Exception as e:
        f, mine, total, err = [], [], -1, f"{type(e).__name__}: {e}"
    ok = True; why = []
    if c["kind"] == "valid":
        ok = direct == "VALID" and total == N0 and not mine and err is None
    elif c["kind"] == "refused":
        # A credential refusal gives TWO project findings for the group: the model group
        # credential check (invalid_model_group_credentials) and the channel level speech check
        # (invalid_speech_model_group). Both must carry the fragment and name the group; neither may echo the key.
        codes = sorted(("invalid_model_group_credentials" if "mantle.validation.config.invalid_model_group_credentials" in s else
                        "invalid_speech_model_group" if "mantle.validation.config.invalid_speech_model_group" in s else "other") for s in mine)
        ok = (direct == "REFUSED" and c["frag"] in msg and LIT not in msg and err is None and total == N0 + 2
              and codes == ["invalid_model_group_credentials", "invalid_speech_model_group"]
              and all(c["frag"] in s and LIT not in s for s in mine))
    flag = "ok" if ok else "UNEXPECTED"; bad += (not ok) if c["kind"] != "observed" else 0
    print(f"[{flag}] {c['label']} ({c['kind']}) | direct {direct} | total {total} (baseline {N0}) | {msg} | project: {' ## '.join(mine) if mine else (err or 'none naming group')}")
print("--- inline legacy channel mapping with a literal key (observed only)")
for slot, name in (("asr", "deepgram"), ("tts", "deepgram")):
    d = yaml.safe_load(yaml.safe_dump(base)); d["channels"]["inspector"][slot] = {"name": name, "api_key": LIT, **(MAP if slot == "asr" else TTSMAP)}
    (proj / "integrations.yml").write_text(yaml.safe_dump(d))
    try: f = collect_project_findings(proj); print("OBSERVED", slot, len(f), "findings:", " ## ".join(str(x) for x in f if "inspector" in str(x) and "llm" not in str(x)) or "none beyond baseline")
    except Exception as e: print("OBSERVED", slot, "RAISED", type(e).__name__, str(e).replace(LIT, "<literal>"))
print("unexpected outcomes:", bad)
workspace.cleanup()
sys.exit(1 if bad else 0)
