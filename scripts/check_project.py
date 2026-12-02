#!/usr/bin/env python3
"""Smoke-check (and optionally train) one Rasa Pro community resource project.

Usage:
    python scripts/check_project.py examples/mantle-voice-agent
    python scripts/check_project.py examples/mantle-voice-agent --train
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from rasa_projects import (  # noqa: E402
    REPO_ROOT,
    Project,
    read_expected_version,
    release_profile_version,
    read_pyproject_pin,
    read_training_secrets,
    uv_prerelease_args,
)


def _c(code: str) -> str:
    return code if sys.stdout.isatty() else ""


GREEN = _c("\033[92m")
YELLOW = _c("\033[93m")
RED = _c("\033[91m")
BLUE = _c("\033[94m")
RESET = _c("\033[0m")


def ok(msg: str) -> None:
    print(f"{GREEN}  ✓  {msg}{RESET}")


def warn(msg: str) -> None:
    print(f"{YELLOW}  ⚠  {msg}{RESET}")


def fail(msg: str) -> None:
    print(f"{RED}  ✗  {msg}{RESET}")


def info(msg: str) -> None:
    print(f"{BLUE}  ℹ  {msg}{RESET}")


def _load_env_file(env_path: Path) -> int:
    """Fill gaps in os.environ from a dotenv file. Never overrides an export."""
    if not env_path.is_file():
        return 0
    loaded = 0
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if key and key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded


def _load_dotenv(project: Path) -> None:
    """Load the project's .env, then fall back to the repo-root .env.

    Precedence is exported vars > project .env > repo-root .env. The root file
    is what lets a maintainer keep one RASA_LICENSE / provider key set for the
    whole catalog instead of copying credentials into all seven projects.
    """
    _load_env_file(project / ".env")
    root_env = REPO_ROOT / ".env"
    if root_env.is_file() and root_env != (project / ".env"):
        count = _load_env_file(root_env)
        if count:
            info(f"loaded {count} var(s) from repo-root .env")


def _run(cmd: list[str], *, cwd: Path) -> None:
    subprocess.run(cmd, cwd=cwd, check=True)


# Validation-only embedder swap. Mantle builds its references index with the
# model group named by the embedding settings in agent.yml, or the built-in OpenAI
# default when that is empty. Setting this trains a temporary copy whose
# references point at a local model instead, so a runner without an OpenAI key
# still proves the project trains. Project files are never modified; readers
# keep the provider the resource documents.
LOCAL_EMBEDDINGS_GROUP = "catalog-local-embeddings"
_LOCAL_EMBEDDINGS_EDIT = """
import sys, yaml
provider, model = sys.argv[1].split('/', 1)
base = sys.argv[2]
with open('agent.yml') as f:
    agent = yaml.safe_load(f) or {}
from importlib.metadata import version
from packaging.version import Version
key = 'knowledge_answering' if Version(version('rasa-pro')) >= Version('3.22.0') else 'references'
agent.setdefault(key, {})['embeddings'] = sys.argv[3]
with open('agent.yml', 'w') as f:
    yaml.safe_dump(agent, f, sort_keys=False)
with open('integrations.yml') as f:
    integrations = yaml.safe_load(f) or {}
integrations.setdefault('model_groups', []).append(
    {'id': sys.argv[3], 'models': [{'provider': provider, 'model': model, 'api_base': base}]}
)
with open('integrations.yml', 'w') as f:
    yaml.safe_dump(integrations, f, sort_keys=False)
"""


def _uses_references(project: Path) -> bool:
    """Mantle builds a references index from references/ or a references: block."""
    agent = project / "agent.yml"
    if not agent.is_file():
        return False
    return (project / "references").is_dir() or any(
        line.startswith(("knowledge_answering:", "references:")) for line in agent.read_text().splitlines()
    )


def _train_with_local_embeddings(uv: str, project: Path, spec: str) -> None:
    base = os.environ.get("RASA_CATALOG_LOCAL_EMBEDDINGS_BASE", "http://localhost:11434")
    with tempfile.TemporaryDirectory(prefix="rcr-train-") as tmp:
        work = Path(tmp) / project.name
        shutil.copytree(
            project,
            work,
            ignore=shutil.ignore_patterns(".venv", "models", ".rasa", "__pycache__"),
        )
        locked = [uv, "run", "--locked", "--project", str(project)]
        _run(
            [*locked, "python", "-c", _LOCAL_EMBEDDINGS_EDIT, spec, base, LOCAL_EMBEDDINGS_GROUP],
            cwd=work,
        )
        _run([*locked, "rasa", "train"], cwd=work)


def _has_license() -> bool:
    value = os.environ.get("RASA_LICENSE", "").strip()
    return bool(value) and not value.startswith("your-") and value.count(".") == 2


def runtime_probes(expected: str) -> tuple[str, str]:
    """Use the namespace shipped by the pinned engine, with no newer-pin fallback.

    The 3.20.0.dev1 rename left frozen 3.19 projects on rasa.calm_v2.
    """
    engine = 'rasa.calm_v2' if expected.startswith('3.19.') or expected == '3.20.0.dev0' else 'rasa.mantle'
    version_probe = f"""
import importlib.metadata
import importlib.util
import sys
expected = {expected!r}
actual = importlib.metadata.version("rasa-pro")
if actual != expected:
    print(f"rasa-pro {{actual}} != expected {{expected}}", file=sys.stderr)
    sys.exit(2)
if importlib.util.find_spec("{engine}") is None:
    print("{engine} is not importable", file=sys.stderr)
    sys.exit(3)
print(actual)
"""
    validate_probe = f"""
import logging
logging.disable(logging.WARNING)
from pathlib import Path
from {engine}.validation import validate_project
validate_project(Path("."))
print("validate_project: ok")
"""
    return version_probe, validate_probe


def check_project(
    project: Path,
    expected: str,
    *,
    train: bool,
    skip_sync: bool,
    require_license: bool = False,
    require_secrets: bool = False,
) -> int:
    rel = project.relative_to(REPO_ROOT).as_posix() if project.is_relative_to(REPO_ROOT) else str(project)
    print(f"\n{BLUE}═══ {rel} ═══{RESET}")

    uv = shutil.which("uv")
    if not uv:
        fail("uv not found on PATH")
        return 1

    if not (project / "pyproject.toml").is_file():
        fail(f"No pyproject.toml in {project}")
        return 1

    _load_dotenv(project)

    env = os.environ.copy()
    # Keep check-all readable; Rasa validation is otherwise very chatty at DEBUG.
    env.setdefault("LOG_LEVEL", "ERROR")
    env.setdefault("RASA_LOG_LEVEL", "ERROR")

    if not skip_sync:
        # Only allow prereleases when the pin itself is one; a stable pin should
        # not license every other dependency to resolve to a prerelease.
        sync_cmd = [uv, "sync", "--locked", *uv_prerelease_args(expected), "--quiet"]
        info(" ".join(["uv", "sync", *uv_prerelease_args(expected)]))
        try:
            subprocess.run(
                sync_cmd,
                cwd=project,
                check=True,
                capture_output=True,
                text=True,
                env=env,
            )
            ok("dependencies synced")
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or exc.stdout or "").strip()
            fail("uv sync failed")
            if detail:
                print(detail, file=sys.stderr)
            return 1

    # Assert the exact installed version and that version's engine namespace.
    version_probe, validate_probe = runtime_probes(expected)
    try:
        proc = subprocess.run(
            [uv, "run", "--locked", "python", "-c", version_probe],
            cwd=project,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        ok(f"rasa-pro=={proc.stdout.strip()} (matches expected)")
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip() or "version check failed"
        fail(detail)
        return 1

    try:
        info("validate_project")
        subprocess.run(
            [uv, "run", "--locked", "python", "-c", validate_probe],
            cwd=project,
            check=True,
            capture_output=True,
            text=True,
            env=env,
        )
        ok("validate_project passed")
    except subprocess.CalledProcessError as exc:
        fail("validate_project failed")
        detail = (exc.stderr or exc.stdout or "").strip()
        if detail:
            print(detail, file=sys.stderr)
        return 1

    if train:
        if not _has_license():
            if require_license:
                fail(
                    "RASA_LICENSE missing or placeholder — cannot run rasa train. "
                    "Set it in the environment, the project .env, or the repo-root "
                    ".env (or drop --require-license to skip training)."
                )
                return 1
            # Best-effort by default, but say so loudly: a skipped train must not
            # be mistaken for a passing one.
            warn("RASA_LICENSE missing or placeholder — SKIPPING rasa train (not verified)")
            return 0

        # Provider keys this resource declares beyond the catalog defaults.
        # Without them `rasa train` dies expanding an environment variable in
        # endpoints.yml, which reads as a broken resource when it is really an
        # unconfigured runner. Naming the missing key is the whole point.
        missing = [
            name for name in read_training_secrets(Project(project))
            if not os.environ.get(name, "").strip()
        ]
        if missing:
            names = ", ".join(missing)
            if require_secrets:
                fail(
                    f"{names} missing — this resource declares it in "
                    f"[tool.rasa-catalog] training/required-secrets and cannot train "
                    f"without it."
                )
                return 1
            warn(
                f"{names} not set — SKIPPING rasa train (not verified). This "
                f"resource runs on a provider the default key set does not "
                f"cover; see [tool.rasa-catalog] training/required-secrets."
            )
            return 0

        local = os.environ.get("RASA_CATALOG_LOCAL_EMBEDDINGS", "").strip()
        try:
            if local and _uses_references(project):
                info(f"rasa train (references embedded locally with {local})")
                _train_with_local_embeddings(uv, project, local)
            elif rel == "tutorials/speech-week/silverlake-deepgram":
                info("rasa train (assembled SilverLake profile)")
                _run([uv, "run", "--locked", "python", "train_profile.py", "train", "--licensed"],
                     cwd=project)
            else:
                info("rasa train")
                _run([uv, "run", "--locked", "rasa", "train"], cwd=project)
            ok("rasa train passed")
        except subprocess.CalledProcessError:
            fail("rasa train failed")
            return 1

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "project",
        help="Repo-relative or absolute path to a resource project",
    )
    parser.add_argument(
        "--version",
        default=None,
        help="Expected rasa-pro version (default: RASA_PRO_VERSION)",
    )
    parser.add_argument(
        "--train",
        action="store_true",
        help="Also run rasa train when RASA_LICENSE is available",
    )
    parser.add_argument(
        "--require-license",
        action="store_true",
        help="Fail instead of skipping when RASA_LICENSE is missing (CI)",
    )
    parser.add_argument(
        "--skip-sync",
        action="store_true",
        help="Skip uv sync (assume install-all already ran)",
    )
    parser.add_argument(
        "--require-secrets",
        action="store_true",
        help=(
            "Fail instead of skipping when a secret named in "
            "[tool.rasa-catalog] training/required-secrets is missing"
        ),
    )
    parser.add_argument(
        "--local-embeddings",
        metavar="PROVIDER/MODEL",
        default=None,
        help=(
            "Train a temporary copy whose references index uses this local "
            "embedder (e.g. ollama/all-minilm) instead of the documented "
            "provider. Validation only; project files are not modified"
        ),
    )
    parser.add_argument(
        "--use-project-pin",
        action="store_true",
        help=(
            "Assert the version the project itself pins, not RASA_PRO_VERSION. "
            "This is how frozen snapshots under community/ and heroes/ are "
            "checked (see docs/SNAPSHOTS.md)"
        ),
    )
    args = parser.parse_args()

    if args.use_project_pin and args.version:
        parser.error("--use-project-pin and --version select different targets")

    project = Path(args.project)
    if not project.is_absolute():
        project = (REPO_ROOT / project).resolve()
    else:
        project = project.resolve()

    if args.use_project_pin:
        expected = read_pyproject_pin(Project(project))
        if not expected:
            print(
                f"{args.project} declares no rasa-pro==<version> pin, so there "
                f"is nothing to assert against",
                file=sys.stderr,
            )
            return 2
    else:
        expected = read_expected_version(args.version) if args.version else (release_profile_version(project) or read_expected_version())

    if args.local_embeddings:
        os.environ["RASA_CATALOG_LOCAL_EMBEDDINGS"] = args.local_embeddings
    return check_project(
        project,
        expected,
        train=args.train,
        skip_sync=args.skip_sync,
        require_license=args.require_license,
        require_secrets=args.require_secrets,
    )


if __name__ == "__main__":
    raise SystemExit(main())
