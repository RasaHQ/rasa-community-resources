#!/usr/bin/env python3
"""Static correctness checks for the whole catalog.

Fast and offline: no network, no virtualenvs, no `uv`. This is the layer that
answers "is the repository internally consistent?" — `check_project.py` answers
the separate question "does it actually install and validate?".

Every check here encodes a failure this repository has actually hit.

Usage:
    python scripts/lint_repo.py
    python scripts/lint_repo.py --json
    python scripts/lint_repo.py --check skill-prose --check lock-sync
    python scripts/lint_repo.py --list
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from rasa_projects import (
    REQUIRED_ENGINE_MODULE,
    COMMUNITY_ROOT,
    HEROES_ROOT,
    NOTES_HEADING_RE,
    PROSE_EQ_RE,
    PROSE_SPACE_RE,
    REPO_ROOT,
    VERIFIED_WITH_RE,
    VERSION_IGNORE_MARKER,
    is_historical_version_line,
    VERSION_LINE_FILE,
    WAVE_DIR,
    WAVE_SLUG_RE,
    Project,
    discover_projects,
    discover_waves,
    is_prerelease,
    is_historical_version_path,
    read_expected_version,
    release_profile_version,
    read_lock_version,
    read_pyproject_pin,
    read_readme_verified,
    read_required_secrets,
    read_uv_prerelease_setting,
    read_version_line,
    _version_sort_key,
)

# The engine package name to show in messages. Follows the rename in
# rasa_projects rather than restating it here.
ENGINE_NAME = REQUIRED_ENGINE_MODULE.rstrip("/").replace("/", ".")

# Packages whose *entire* release history is pre-release-numbered, so a
# prerelease pin in a lock is normal rather than a leftover.
PRERELEASE_DEP_ALLOWLIST = {"opentelemetry-semantic-conventions"}

# Rasa SDK 3.22.1 requires the OpenTelemetry 1.45 exporter line.
# Its stable exporters pin these companion releases. Strands also uses
# the matching OpenTelemetry instrumentation release.
OPENTELEMETRY_COMPANIONS = {
    (name, version)
    for name in (
        "opentelemetry-exporter-http-transport",
        "opentelemetry-exporter-otlp-common",
        "opentelemetry-instrumentation",
        "opentelemetry-instrumentation-threading",
    )
    for version in ("0.66b1", "0.66b3")
}

# These isolated workers explicitly require the bundled native Agents wheel.
# They do not install the catalog Rasa Pro runtime.
NATIVE_AGENT_WORKERS = {
    "examples/mantle-flight-briefing-openai-agents/live-worker/uv.lock",
    "workshops/software-factories-masterclass/book/ready/ch00/demo/live-worker/uv.lock",
}

SEVERITY_ERROR = "error"
SEVERITY_WARNING = "warning"


@dataclass
class Finding:
    check: str
    path: str
    line: int | None
    message: str
    severity: str = SEVERITY_ERROR

    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line else self.path


# ------------------------------------------------------------------------------
# helpers
# ------------------------------------------------------------------------------


def _rel(path: Path) -> str:
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _tracked_files(*globs: str) -> list[Path]:
    """Only lint what git actually tracks — never .venv, models, or caches."""
    cmd = ["git", "-C", str(REPO_ROOT), "ls-files", "-z", *globs]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return [REPO_ROOT / p for p in out.split("\0") if p]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def _numbered(text: str):
    return enumerate(text.splitlines(), start=1)


# ------------------------------------------------------------------------------
# checks
# ------------------------------------------------------------------------------


def check_version_consistency(expected: str) -> list[Finding]:
    """Every rasa-pro version string in committed prose matches the pin."""
    findings: list[Finding] = []
    patterns = (PROSE_EQ_RE, PROSE_SPACE_RE, VERIFIED_WITH_RE, NOTES_HEADING_RE)
    targets = _tracked_files("*.md", "*.toml", "Makefile", "*/Makefile", "**/Makefile")
    for path in targets:
        if path.name == "uv.lock":
            continue
        # Frozen snapshots record the version they were verified against, which
        # is deliberately not the catalog pin. Holding them to it would either
        # rewrite a contributor's verified claim into a lie, or fail the build
        # for every past cohort on every bump. Their own internal consistency
        # is checked by `snapshot-pin` instead.
        if is_historical_version_path(_rel(path)):
            continue
        for lineno, line in _numbered(_read(path)):
            # A migration doc legitimately shows the version you are coming
            # *from*, which is not the pin and must not be rewritten to it.
            # Marking those lines explicitly keeps the check strict everywhere
            # else — the alternative is authors phrasing around the gate, which
            # is how a gate quietly stops working.
            if is_historical_version_line(line):
                continue
            for pattern in patterns:
                for match in pattern.finditer(line):
                    found = match.group("version")
                    if found != (release_profile_version(_rel(path)) or expected):
                        findings.append(
                            Finding(
                                "version-consistency",
                                _rel(path),
                                lineno,
                                f"mentions rasa-pro {found}, expected {expected}",
                            )
                        )
    return findings


def check_version_line(expected: str) -> list[Finding]:
    """The pin stays on the release line this catalog is known to work on."""
    prefix = read_version_line()
    if not prefix:
        return []
    if not expected.startswith(prefix):
        return [
            Finding(
                "version-line",
                _rel(VERSION_LINE_FILE),
                None,
                f"RASA_PRO_VERSION is {expected}, which is not on the required "
                f"line {prefix!r}. The Mantle engine ({ENGINE_NAME}) ships only "
                f"on that line; widen or remove this file if that has changed.",
            )
        ]
    return []


def check_lock_sync(projects: list[Project], expected: str) -> list[Finding]:
    """pyproject pin and uv.lock both resolve to the pinned version."""
    findings: list[Finding] = []
    for project in projects:
        target = release_profile_version(project.path) or expected
        pin = read_pyproject_pin(project)
        if pin != target:
            findings.append(
                Finding(
                    "lock-sync",
                    _rel(project.pyproject),
                    None,
                    f"pins rasa-pro=={pin}, expected {target}",
                )
            )
        if not project.lockfile.is_file():
            findings.append(
                Finding("lock-sync", _rel(project.path), None, "missing uv.lock")
            )
            continue
        locked = read_lock_version(project)
        if locked != target:
            findings.append(
                Finding(
                    "lock-sync",
                    _rel(project.lockfile),
                    None,
                    f"resolved rasa-pro=={locked}, expected {target} "
                    f"(run: make migrate)",
                )
            )
    return findings


def check_prerelease_consistency(projects: list[Project], expected: str) -> list[Finding]:
    """uv prerelease opt-in matches whether the pin is actually a prerelease."""
    findings: list[Finding] = []

    for project in projects:
        target = release_profile_version(project.path) or expected
        want = is_prerelease(target)
        setting = read_uv_prerelease_setting(project)
        if want and setting != "allow":
            findings.append(
                Finding(
                    "prerelease-consistency",
                    _rel(project.pyproject),
                    None,
                    f'pin {target} is a prerelease but [tool.uv] prerelease is '
                    f"{setting!r}; resolution will fail",
                )
            )
        elif not want and setting == "allow":
            findings.append(
                Finding(
                    "prerelease-consistency",
                    _rel(project.pyproject),
                    None,
                    f'pin {target} is stable but [tool.uv] prerelease = "allow" '
                    f"remains; that lets every other dependency resolve to a "
                    f"prerelease too",
                )
            )

    # The same switch as written into per-project Makefiles and install docs.
    flag_re = re.compile(r"(?:\$\(UV\)|uv)[ \t]+(?:sync|lock)(?P<flag>[ \t]+--prerelease=allow)?")
    for project in projects:
        target = release_profile_version(project.path) or expected
        want = is_prerelease(target)
        for name in ("Makefile", "README.md", "AGENTS.md"):
            path = project.path / name
            if not path.is_file():
                continue
            for lineno, line in _numbered(_read(path)):
                for match in flag_re.finditer(line):
                    has = bool(match.group("flag"))
                    if has != want:
                        verb = "is missing" if want else "still carries"
                        findings.append(
                            Finding(
                                "prerelease-consistency",
                                _rel(path),
                                lineno,
                                f"install command {verb} --prerelease=allow for "
                                f"pin {target} (run: make migrate)",
                            )
                        )
    return findings


def check_lock_prereleases(expected: str) -> list[Finding]:
    """Stable pins should not carry prerelease dependencies left over from a bump.

    A plain `uv lock` keeps any existing pin that still satisfies constraints, so
    prereleases locked under a previous `--prerelease=allow` survive the move to
    a stable pin; `uv lock --upgrade` is what clears them.

    Only meaningful for a stable pin. When the pin is itself a prerelease the
    allowance is deliberately on, and prerelease dependencies (rasa-sdk tracking
    the rasa-pro dev line, for instance) are the correct resolution.
    """
    if is_prerelease(expected):
        return []
    findings: list[Finding] = []
    package_re = re.compile(r'(?ms)^name = "(?P<name>[^"]+)"\nversion = "(?P<version>[^"]+)"')
    for lock in _tracked_files("*/uv.lock", "**/uv.lock"):
        # A frozen lock is a record of what the author installed, not something
        # `make migrate ARGS=--upgrade` is ever going to be run against.
        if is_historical_version_path(_rel(lock)):
            continue
        for match in package_re.finditer(_read(lock)):
            name, version = match.group("name"), match.group("version")
            if name in PRERELEASE_DEP_ALLOWLIST or name == "rasa-pro":
                continue
            if (name, version) in OPENTELEMETRY_COMPANIONS:
                continue
            if (name, version) == ("zeocore", "0.27.3.dev20") and _rel(lock) in NATIVE_AGENT_WORKERS:
                continue
            if is_prerelease(version):
                findings.append(
                    Finding(
                        "lock-prereleases",
                        _rel(lock),
                        None,
                        f"{name}=={version} is a prerelease "
                        f"(run: make migrate ARGS=--upgrade)",
                        SEVERITY_WARNING,
                    )
                )
    return findings


# --- skill authoring rules ----------------------------------------------------

SESSION_REF_RE = re.compile(r"(?<![\w.])session\.([\w-]+)\.([\w-]+)")
MEMORY_TOKEN_RE = re.compile(r"@memory(?:\.[\w-]+)*")
def _prose_lines(text: str):
    """Yield (lineno, line) for text an LLM will read as instruction prose.

    A skill.md is three different languages stacked:

      * YAML frontmatter                      -> structured, never prose
      * markdown body                         -> prose, except top-level `if:`
      * `:::block ... :::` regions            -> YAML; only the bodies of
                                                 `instructions:` scalars are prose

    Modelling the block regions as YAML is what keeps `complete_when: >`
    continuation lines and `parameters:` bindings from being mistaken for prose,
    while still catching an `if:` nested inside an `instructions:` scalar — which
    the engine does treat as prose.
    """
    lines = text.splitlines()
    i = 0
    if lines and lines[0].strip() == "---":  # skip YAML frontmatter
        for j in range(1, len(lines)):
            if lines[j].strip() == "---":
                i = j + 1
                break

    in_block = False
    instr_indent: int | None = None

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        indent = len(line) - len(line.lstrip())

        if instr_indent is not None:
            # Inside an instructions scalar: prose until indentation unwinds.
            if stripped and indent <= instr_indent:
                instr_indent = None
            else:
                yield i + 1, line
                i += 1
                continue

        if stripped.startswith(":::"):
            in_block = stripped != ":::"
            i += 1
            continue

        if re.match(r"^\s*instructions:\s*[|>]", line):
            instr_indent = indent
            i += 1
            continue

        if in_block:
            # Everything else inside a block region is evaluated YAML.
            i += 1
            continue

        # Markdown body: `if:` at the top level is a real condition.
        if stripped.startswith("if:") and indent == 0:
            i += 1
            continue

        yield i + 1, line
        i += 1


def check_skill_prose() -> list[Finding]:
    """Skill instructions must not contain raw `session.*` or partial @memory."""
    findings: list[Finding] = []
    for skill in _tracked_files("**/skill.md"):
        text = _read(skill)
        for lineno, line in _prose_lines(text):
            for match in SESSION_REF_RE.finditer(line):
                ref = f"session.{match.group(1)}.{match.group(2)}"
                findings.append(
                    Finding(
                        "skill-prose",
                        _rel(skill),
                        lineno,
                        f"{ref} appears in instruction prose; it is not "
                        f"substituted there. Use @memory.{match.group(1)}."
                        f"{match.group(2)} or move it into a top-level 'if:'.",
                    )
                )
            for match in MEMORY_TOKEN_RE.finditer(line):
                token = match.group(0)
                if len(token.split(".")) != 3:
                    findings.append(
                        Finding(
                            "skill-prose",
                            _rel(skill),
                            lineno,
                            f"{token!r} is not a substitutable token; live values "
                            f"require @memory.<namespace>.<entry>",
                        )
                    )
    return findings


def check_nested_if() -> list[Finding]:
    """`if:` only works at the top level of a skill body, never nested."""
    findings: list[Finding] = []
    for skill in _tracked_files("**/skill.md"):
        for lineno, line in _numbered(_read(skill)):
            if re.match(r"^[ \t]+if:\s*\S", line):
                findings.append(
                    Finding(
                        "nested-if",
                        _rel(skill),
                        lineno,
                        "indented 'if:' is not parsed as a condition; it stays "
                        "instruction prose. Move the branch to the top level of "
                        "the skill body, or express it in natural language.",
                    )
                )
    return findings


# --- repository hygiene -------------------------------------------------------

METADATA_KEYS = ("Author:", "Assessed on:", "Assessed by:", "Verified with:")
# `community/` is flat on purpose, so the resource states in metadata which
# category folder it would otherwise have lived in.
COMMUNITY_METADATA_KEYS = METADATA_KEYS + ("Kind:",)
# A wave project is a cohort deliverable, so it also records which cohort. That
# keeps it self-describing if it is ever moved, archived, or linked from outside.
HEROES_METADATA_KEYS = METADATA_KEYS + ("Wave:",)
ASSESSED_ON_RE = re.compile(r"Assessed on:\s*(\d{4}-\d{2}-\d{2})")


def check_resource_metadata(projects: list[Project]) -> list[Finding]:
    """Each runnable resource states who verified it, when, and against what."""
    findings: list[Finding] = []
    today = date.today()
    for project in projects:
        readme = project.path / "README.md"
        if not readme.is_file():
            findings.append(
                Finding("resource-metadata", _rel(project.path), None, "missing README.md")
            )
            continue
        text = _read(readme)
        head = "\n".join(text.splitlines()[:40])
        # _rel rather than project.rel: this runs against synthetic Projects in
        # the unit tests, whose paths are not under REPO_ROOT.
        rel = _rel(project.path)
        keys = METADATA_KEYS
        if rel.startswith(f"{HEROES_ROOT}/"):
            keys = HEROES_METADATA_KEYS
        elif rel.startswith(f"{COMMUNITY_ROOT}/"):
            keys = COMMUNITY_METADATA_KEYS
        for key in keys:
            if key not in head:
                findings.append(
                    Finding(
                        "resource-metadata",
                        _rel(readme),
                        None,
                        f"metadata block is missing {key!r}",
                    )
                )
        if re.search(r"Assessed by:\*{0,2}[^\n]*\(Codex\)|maintainer review pending", text, re.I):
            findings.append(Finding(
                "resource-metadata", _rel(readme), None,
                "name the qualification checks, not a model assessor or pending review",
            ))
        match = ASSESSED_ON_RE.search(head)
        if match:
            try:
                assessed = date.fromisoformat(match.group(1))
            except ValueError:
                findings.append(
                    Finding(
                        "resource-metadata", _rel(readme), None,
                        f"'Assessed on: {match.group(1)}' is not a valid date",
                    )
                )
            else:
                # `Assessed on` is a bare date with no timezone, so "today"
                # depends on where the check runs. An author west-to-east of a
                # CI runner legitimately stamps a date the runner still calls
                # tomorrow — that is calendar skew, not a bad value. One day of
                # slack absorbs every real offset (max ±14h) while still
                # catching a genuinely wrong date.
                if assessed > today + timedelta(days=1):
                    findings.append(
                        Finding(
                            "resource-metadata", _rel(readme), None,
                            f"'Assessed on: {assessed}' is in the future "
                            f"(today is {today}; one day of timezone slack allowed)",
                        )
                    )
    return findings


SECRET_PATTERNS = (
    ("OpenAI key", re.compile(r"sk-[A-Za-z0-9_\-]{20,}")),
    ("JWT / licence", re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.")),
)


# ------------------------------------------------------------------------------
# Fictional-data policy (operator directive, 2026-09-02)
# ------------------------------------------------------------------------------
# Every person, company and institution in this catalog's content and fixtures
# must be INVENTED. This exists because the catalog's use cases are routinely
# inspired by real field conversations about real institutions, and one leaked
# name presented as data reads as a confidential disclosure whatever the intent.
# The policy is doctrine; these three rules are the part a machine can hold.

#: Real institutions that must never appear in catalog content. This list is
#: the risk class that has actually come up in field discussions, not an
#: attempt to enumerate the world — extend it when a new real name nearly
#: ships. Vendors this catalog INTEGRATES (Rasa, OpenAI, Deepgram, HubSpot,
#: Twilio, …) are deliberately absent: naming the product you integrate is not
#: naming a client.
REAL_ENTITY_RE = re.compile(
    r"\b(BNP\s+Paribas|\bBNP\b|JPMorgan|JP\s+Morgan|JPMC|Goldman\s+Sachs"
    r"|Morgan\s+Stanley|Bank\s+of\s+America|Merrill\s+Lynch|Wells\s+Fargo"
    r"|Citigroup|Citibank|HSBC|Barclays|Deutsche\s+Bank|Credit\s+Suisse"
    r"|Santander|Vanguard|BlackRock|Fidelity\s+Investments)\b",
    re.IGNORECASE,
)

#: Email domains that are safe by construction (RFC 2606 reserved) …
_RESERVED_EMAIL_RE = re.compile(
    r"@(?:[\w.-]*example\.(?:com|org|net)|[\w.-]+\.(?:example|test|invalid|localhost))$",
    re.IGNORECASE,
)
#: … plus domains this catalog has DECLARED fictional. Asimov-character
#: addresses predate this rule; they are unmistakably invented but their
#: domains are registrable, so new content should prefer example.* — these
#: stay allowlisted rather than churning shipped fixtures.
FICTIONAL_EMAIL_DOMAINS = frozenset(
    {"asimovbranch.com", "trantorbranch.com", "terminusbranch.com"}
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")

#: A fixture directory must SAY it is fictional where a reader will look.
FICTION_TOKEN_RE = re.compile(
    r"fixture|invented|fictional|synthetic|fake|mock", re.IGNORECASE
)


def check_fictional_data() -> list[Finding]:
    """Real entities never appear; fixture identities are declared invented.

    Three mechanical rules:
      1. No real-institution name anywhere in tracked catalog content.
      2. Every email address in tracked content uses an RFC 2606 reserved
         domain or one this file explicitly declares fictional.
      3. Every `data/source/` and `references/` directory (outside snippet
         mirrors) carries a README.md whose opening declares the contents
         fictional — because 42 of the catalog's 43 fixture JSONs are arrays
         and cannot carry a `_comment` of their own.
    """
    findings: list[Finding] = []

    content = _tracked_files("*.md", "*.py", "*.json", "*.yml", "*.toml")
    fixture_dirs: set[Path] = set()
    for path in content:
        rel = _rel(path)
        if rel.startswith(("docs/", "scripts/", ".github/")):
            continue  # repo tooling and policy docs may NAME the rule's targets
        text = _read(path)
        for lineno, line in _numbered(text):
            m = REAL_ENTITY_RE.search(line)
            if m:
                findings.append(
                    Finding(
                        "fictional-data",
                        rel,
                        lineno,
                        f"real institution {m.group(0)!r} in catalog content — "
                        "invent a business instead (fictional-data policy)",
                    )
                )
            for em in _EMAIL_RE.finditer(line):
                domain = em.group(1).lower()
                if _RESERVED_EMAIL_RE.search("@" + domain):
                    continue
                if domain in FICTIONAL_EMAIL_DOMAINS:
                    continue
                if domain.endswith(("github.com", "rasa.com", "astral.sh")):
                    continue  # real project/vendor contact points, not data
                findings.append(
                    Finding(
                        "fictional-data",
                        rel,
                        lineno,
                        f"email on unreserved domain {domain!r} — use "
                        "example.com/org/net or add the domain to "
                        "FICTIONAL_EMAIL_DOMAINS with a reason",
                    )
                )
        parent = path.parent
        rel_parent = _rel(parent)
        if "/snippets/" not in f"/{rel_parent}/" and (
            rel_parent.endswith("data/source") or rel_parent.endswith("references")
        ):
            fixture_dirs.add(parent)

    for directory in sorted(fixture_dirs):
        readme = directory / "README.md"
        head = _read(readme)[:600] if readme.is_file() else ""
        if not FICTION_TOKEN_RE.search(head):
            findings.append(
                Finding(
                    "fictional-data",
                    _rel(directory),
                    None,
                    "fixture directory lacks a README.md declaring its "
                    "contents fictional (fictional-data policy)",
                )
            )
    return findings


def check_secret_hygiene() -> list[Finding]:
    """No credentials committed, and no .env tracked."""
    findings: list[Finding] = []
    for path in _tracked_files(".env", "**/.env"):
        findings.append(
            Finding("secret-hygiene", _rel(path), None, ".env is tracked by git")
        )
    for path in _tracked_files("*.md", "*.toml", "*.yml", "*.py", "*.example", "Makefile"):
        if path.name == "uv.lock":
            continue
        for lineno, line in _numbered(_read(path)):
            for label, pattern in SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(
                        Finding(
                            "secret-hygiene",
                            _rel(path),
                            lineno,
                            f"looks like a committed {label}",
                        )
                    )
    return findings


USES_RE = re.compile(r"^\s*-?\s*uses:\s*(?P<ref>\S+)")
SHA_PINNED_RE = re.compile(r"^[^@]+@[0-9a-f]{40}$")


def check_workflow_pins() -> list[Finding]:
    """Every GitHub Action must be pinned to a full-length commit SHA.

    RasaHQ enforces this org-wide, so an unpinned `uses:` fails the run before
    a single step executes. Catching it here turns a red CI run into a local
    lint finding. It is also the correct supply-chain posture: a mutable tag
    like `@v4` can be repointed at arbitrary code after review.
    """
    findings: list[Finding] = []
    for workflow in _tracked_files(".github/workflows/*.yml", ".github/workflows/*.yaml"):
        for lineno, line in _numbered(_read(workflow)):
            match = USES_RE.match(line)
            if not match:
                continue
            ref = match.group("ref").strip("'\"")
            # Local (./path) and container (docker://) refs are not tag-pinned.
            if ref.startswith((".", "docker://")):
                continue
            if not SHA_PINNED_RE.match(ref):
                findings.append(
                    Finding(
                        "workflow-pins",
                        _rel(workflow),
                        lineno,
                        f"{ref!r} is not pinned to a full 40-character commit SHA; "
                        f"org policy rejects the run. Resolve with: "
                        f"gh api repos/<owner>/<repo>/git/ref/tags/<tag>",
                    )
                )
    return findings


# Keys `agent.yml` carries at the TOP level, as siblings of `agent:`.
# `rasa.mantle.config.agent_spec._agent_spec_payload` reads them from the root
# mapping, and `AgentSpec` is declared `extra="ignore"` — so nesting one inside
# `agent:` parses without error, is discarded, and nothing ever says so.
TOP_LEVEL_AGENT_KEYS = (
    "name",
    "description",
    "rules",
    "prompts",
    "conversation",
    "knowledge_answering",
    "skill_retrieval",
    "fillers",
    "before_end",
    # Added in 3.20.0.dev6. Caught by the agent_spec contract test rather than
    # by anyone reading release notes, which is what that test is for.
    "tool_timeout",
)


def check_agent_config_keys() -> list[Finding]:
    """Prompt-tuning keys must sit beside `agent:`, never inside it.

    Regression, and the most expensive kind: silent. Every resource in this
    catalog nested `rules:` under `agent:`, and most nested `references:` too.
    39 rules were declared across the catalog and the engine applied none of
    them — no warning at train time, no error at load, just an agent quietly
    running without its guardrails.

    Found independently by Samrudha Kelkar (#1) and Daksh Varshneya (#2).
    """
    findings: list[Finding] = []
    seen: set[Path] = set()
    for path in _tracked_files("agent.yml", "*/agent.yml", "**/agent.yml"):
        if path in seen:
            continue
        seen.add(path)
        lines = _read(path).splitlines()
        try:
            start = next(i for i, l in enumerate(lines) if l.rstrip() == "agent:")
        except StopIteration:
            continue

        # Derive the block's own indent rather than assuming two spaces, so a
        # four-space file cannot slip past the check that exists for it.
        child_indent = None
        for i in range(start + 1, len(lines)):
            line = lines[i]
            if not line.strip():
                continue
            indent = len(line) - len(line.lstrip())
            if indent == 0:
                break
            child_indent = indent
            break
        if child_indent is None:
            continue

        for i in range(start + 1, len(lines)):
            line = lines[i]
            if line.strip() and not line[0].isspace():
                break  # a column-0 key ends the agent block
            if ":" not in line:
                continue
            if len(line) - len(line.lstrip()) != child_indent:
                continue
            key = line.strip().split(":", 1)[0]
            if key in TOP_LEVEL_AGENT_KEYS:
                findings.append(
                    Finding(
                        "agent-config-keys",
                        _rel(path),
                        i + 1,
                        f"{key!r} is nested inside 'agent:', where the engine "
                        f"parses it and then discards it. Move it to the top "
                        f"level of agent.yml, as a sibling of 'agent:'.",
                    )
                )
    return findings


# Product names that have been retired, mapped to what replaces them. Spelled
# in parts so this file does not trip its own check — which also means the rule
# needs no path exemptions, and holds for the linter as much as the catalog.
RETIRED_TERMS = {
    "ma" + "estro": "Mantle",
}


def check_brand_terms() -> list[Finding]:
    """Retired product names appear nowhere in tracked content or paths.

    Not cosmetics. The engine was renamed before this check existed, and the
    old name was not only in prose: `rasa init --engine <old>` sat in six
    READMEs and AGENTS files as a copy-paste instruction, while the CLI had
    already narrowed to `--engine {calm,mantle}` and rejected it outright. A
    stale brand in a runnable command is a broken command.
    """
    findings: list[Finding] = []
    for retired, replacement in RETIRED_TERMS.items():
        pattern = re.compile(re.escape(retired), re.IGNORECASE)

        for path in _tracked_files(
            "*.md", "*.toml", "*.yml", "*.yaml", "*.py", "*.example",
            "Makefile", "**/Makefile", ".gitignore", "**/.gitignore",
        ):
            if path.name == "uv.lock":
                continue
            for lineno, line in _numbered(_read(path)):
                if pattern.search(line):
                    findings.append(
                        Finding(
                            "brand-terms",
                            _rel(path),
                            lineno,
                            f"{retired!r} is retired; use {replacement!r}",
                        )
                    )

        # Paths matter as much as content: a directory carrying the old name
        # keeps it alive in every link, clone URL and catalog row that points
        # at it.
        for path in _tracked_files():
            rel = _rel(path)
            if pattern.search(rel):
                findings.append(
                    Finding(
                        "brand-terms",
                        rel,
                        None,
                        f"path contains the retired name {retired!r}; "
                        f"rename it to use {replacement.lower()!r}",
                    )
                )
    return findings


# Keys that used to live inline under `llm:` in integrations.yml and were
# removed in rasa-pro 3.20.0.dev6, when the orchestrator LLM became a
# model-group reference.
INLINE_LLM_KEYS = ("provider", "model", "api_key_env", "api_key")


def _project_requires_rule(project: Project, introduced: str) -> bool:
    """Apply newer config rules to maintained projects and matching snapshots.

    Missing or unrecognised snapshot pins keep the strict rule. The separate
    snapshot-pin check reports the missing reproducibility information.
    """
    if not project.snapshot:
        return True
    try:
        version = read_pyproject_pin(project)
    except OSError:
        return True
    if not version or not _version_sort_key(version)[0]:
        return True
    return _version_sort_key(version) >= _version_sort_key(introduced)


def check_llm_model_group(projects: list[Project]) -> list[Finding]:
    """`llm:` names a model group; provider settings live on the group.

    Regression: 3.20.0.dev6 made `IntegrationLlmConfig` `extra="forbid"` with a
    required `model_group`, so every project in this catalog failed
    validate_project at once with `'provider': Extra inputs are not permitted`.
    The inline form is easy to reintroduce by copying an older example, and the
    failure only surfaces at validate/train time.
    """
    findings: list[Finding] = []
    for project in projects:
        if not _project_requires_rule(project, "3.20.0.dev6"):
            continue
        path = project.path / "integrations.yml"
        if not path.is_file():
            continue
        lines = _read(path).splitlines()
        try:
            start = next(i for i, l in enumerate(lines) if l.rstrip() == "llm:")
        except StopIteration:
            continue

        saw_model_group = False
        for i in range(start + 1, len(lines)):
            line = lines[i]
            if line.strip() and not line[0].isspace():
                break
            stripped = line.strip()
            if stripped.startswith("#") or ":" not in stripped:
                continue
            key = stripped.split(":", 1)[0]
            if key == "model_group":
                saw_model_group = True
            elif key in INLINE_LLM_KEYS:
                findings.append(
                    Finding(
                        "llm-model-group",
                        _rel(path),
                        i + 1,
                        f"{key!r} is set inline under 'llm:'. Since 3.20.0.dev6 the "
                        f"orchestrator LLM is a model-group reference: use "
                        f"'llm: {{model_group: <id>}}' and declare the provider "
                        f"under a matching 'model_groups' entry.",
                    )
                )
        if not saw_model_group:
            findings.append(
                Finding(
                    "llm-model-group",
                    _rel(path),
                    start + 1,
                    "'llm:' does not name a model_group; validate_project will "
                    "reject it with \"'model_group': Field required\"",
                )
            )
    return findings


# Model-group credentials, rasa-pro 3.21.0.dev2 onward (checked against the
# 3.21.0.dev3 wheel). `validate_model_group_credentials` in
# rasa/shared/providers/model_group_validation.py runs from validate_project,
# training and client construction, and:
#   * rejects `api_key_env` outright ("Model group '<id>' uses 'api_key_env',
#     which is no longer supported. Replace it with 'api_key: ${ENV_VAR_NAME}'.")
#   * requires every SENSITIVE_DATA value (rasa/shared/constants.py: api_key,
#     the AWS keys, client_id/client_secret, ...) to match `\${(\w+)}` exactly.
# The litellm provider client expands that reference from the environment at
# call time, so `api_key: ${OPENAI_API_KEY}` is the one accepted spelling.
#
# Through 3.20 both forms reached the provider as the real key: Mantle resolved
# `api_key_env: VAR`, and the client expanded `api_key: ${VAR}` at call time.
# This catalog advised `api_key_env` for 3.20 after a reproduction that stopped
# at the YAML loader, which defers sensitive values rather than dropping them.
# Copies of that advice are the likeliest way to reintroduce the removed key,
# which is why this check keeps rejecting it by name.
#
# Anchored at start-of-line (after indent, and after a YAML `- ` item dash) so
# it matches a real mapping entry, not prose that quotes a form in backticks.
API_KEY_ENV_RE = re.compile(r"^\s*(?:-\s+)?api_key_env\s*:")
API_KEY_ENTRY_RE = re.compile(r"^\s*(?:-\s+)?api_key\s*:(.*)$")
# The value the engine accepts: exactly `${NAME}`, optionally YAML-quoted, with
# an optional trailing comment. `$VAR`, `${VAR:-default}`, a literal and an
# empty value all fail validation.
API_KEY_VALUE_RE = re.compile(r"""^\s*(["']?)\$\{\w+\}\1\s*(?:#.*)?$""")

# Documentation sometimes has to QUOTE a rejected form as a mapping entry.
# Same rationale as VERSION_IGNORE_MARKER: mark those lines explicitly so
# the check stays strict everywhere else. The alternative is authors phrasing
# around the gate, which is how a gate quietly stops working.
API_KEY_IGNORE_MARKER = "api-key-env-ignore"

# Keys the voice engines never read from config. Deepgram ASR/TTS both take
# os.environ["DEEPGRAM_API_KEY"] directly (voice_stream/asr/deepgram/engine.py,
# voice_stream/tts/deepgram.py); Rime, Cartesia and Azure do the same with
# their own fixed variable names. ASR configs are extra="forbid" and reject
# both spellings; TTS configs are extra="allow" and warn "Unknown TTS config
# field(s) 'api_key' will be ignored". Either way the credential is dead config.
VOICE_BLOCK_KEYS = ("asr", "tts", "speech_to_text", "text_to_speech")
VOICE_BLOCK_RE = re.compile(
    r"^\s*(?:-\s*)?(" + "|".join(VOICE_BLOCK_KEYS) + r")\s*:\s*(?:#.*)?$"
)
ANY_API_KEY_RE = re.compile(r"^\s*(?:-\s*)?api_key(_env)?\s*:")


def check_api_key_env() -> list[Finding]:
    """Model-group credentials are `api_key: ${VAR}`; `api_key_env` is gone.

    Since rasa-pro 3.21.0.dev2 the engine rejects `api_key_env` in a model
    group and accepts a sensitive value only as exactly `${ENV_VAR_NAME}`
    (rasa/shared/providers/model_group_validation.py). The 3.21.0.dev3 release
    run failed validate_project 22 times on `api_key_env` alone. This check
    catches both shapes offline, before an install:

    * any `api_key_env:` entry;
    * any `api_key:` entry whose value is not exactly `${NAME}`.

    It also rejects any credential key inside an `asr:`/`tts:` block, where
    neither spelling works: the voice engines read a fixed environment variable
    and never consult the config.
    """
    findings: list[Finding] = []
    snapshots = discover_projects("snapshots")
    for path in _tracked_files("*.yml", "*.yaml", "*.md"):
        text = _read(path)
        # Cheap reject: most files mention no credential at all.
        if "api_key" not in text:
            continue
        rel = _rel(path)
        absolute = path if path.is_absolute() else REPO_ROOT / path
        snapshot = next(
            (project for project in snapshots
             if absolute.is_relative_to(project.path)), None
        )
        strict_model_credentials = (
            snapshot is None or _project_requires_rule(snapshot, "3.21.0.dev2")
        )
        voice_indent: int | None = None
        for lineno, line in _numbered(text):
            stripped = line.strip()
            if API_KEY_IGNORE_MARKER in line:
                continue

            # Track whether we are inside an asr:/tts: mapping. The block ends
            # at the first line indented no deeper than the block key itself.
            block = VOICE_BLOCK_RE.match(line)
            if block:
                voice_indent = len(line) - len(line.lstrip())
            elif voice_indent is not None and stripped and not stripped.startswith("#"):
                if len(line) - len(line.lstrip()) <= voice_indent:
                    voice_indent = None

            if stripped.startswith("#"):
                continue

            if voice_indent is not None and ANY_API_KEY_RE.match(line):
                key = stripped.split(":", 1)[0].lstrip("- ")
                findings.append(
                    Finding(
                        "api-key-env",
                        rel,
                        lineno,
                        f"{key!r} inside an asr:/tts: block is not read by the "
                        f"engine — voice providers take their credential from a "
                        f"fixed environment variable (DEEPGRAM_API_KEY, "
                        f"RIME_API_KEY, ...). ASR configs are extra='forbid' and "
                        f"reject it outright; TTS ignores it with a warning. "
                        f"Remove it and select the vendor with 'name:'.",
                    )
                )
                continue

            # Older frozen engines accept api_key_env. Exempt only that
            # syntax; literal api_key values remain forbidden in every tier.
            if strict_model_credentials and API_KEY_ENV_RE.match(line):
                findings.append(
                    Finding(
                        "api-key-env",
                        rel,
                        lineno,
                        "'api_key_env' was removed in rasa-pro 3.21.0.dev2: "
                        "validate_project rejects it with \"uses 'api_key_env', "
                        "which is no longer supported\". Write "
                        "'api_key: ${VAR}' with the same variable name instead.",
                    )
                )
                continue

            entry = API_KEY_ENTRY_RE.match(line)
            if entry and not API_KEY_VALUE_RE.match(entry.group(1)):
                findings.append(
                    Finding(
                        "api-key-env",
                        rel,
                        lineno,
                        "'api_key' must be exactly '${VAR}' — repository "
                        "credential hygiene forbids a literal, a bare $VAR, "
                        "a ${VAR:-default} or an empty value in every tier. "
                        "Name the environment "
                        "variable, for example 'api_key: ${OPENAI_API_KEY}'.",
                    )
                )
    return findings


def check_project_memory_writes(projects: list[Project]) -> list[Finding]:
    """Project-level memory is tool-written; the LLM may not set it.

    Regression: 3.20.0.dev6 began rejecting `llm_settable: true` on a root
    `memory.yml` field outright. Two tutorials carried the flag, where it had
    been inert — the fields were already written by tools — so nothing was
    lost, but validate_project failed until it was removed.

    Only the root `memory.yml` is checked. Skill-scoped memory
    (`skills/<id>/memory.yml`) is where `llm_settable` belongs.
    """
    findings: list[Finding] = []
    for project in projects:
        if not _project_requires_rule(project, "3.20.0.dev6"):
            continue
        path = project.path / "memory.yml"
        if not path.is_file():
            continue
        for lineno, line in _numbered(_read(path)):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.match(r"^llm_settable:\s*true\b", stripped):
                findings.append(
                    Finding(
                        "project-memory-writes",
                        _rel(path),
                        lineno,
                        "project memory cannot be llm_settable — the engine "
                        "rejects it. Have a tool write the field, or move the "
                        "field into skills/<id>/memory.yml.",
                    )
                )
    return findings


def check_env_examples(projects: list[Project]) -> list[Finding]:
    """Every resource ships a .env.example that names the keys it actually needs."""
    findings: list[Finding] = []
    for project in projects:
        example = project.path / ".env.example"
        if not example.is_file():
            findings.append(
                Finding(
                    "env-example",
                    _rel(project.path),
                    None,
                    "missing .env.example (make env cannot bootstrap credentials)",
                )
            )
            continue
        # A declared provider key that the template never mentions is one a
        # reader has no way to discover: `make env` writes them a .env that is
        # silently incomplete, and the failure surfaces later as a broken train.
        body = _read(example)
        for secret in read_required_secrets(project):
            if secret not in body:
                findings.append(
                    Finding(
                        "env-example",
                        _rel(example),
                        None,
                        f"does not mention {secret}, which this resource declares "
                        f"in [tool.rasa-catalog] required-secrets",
                    )
                )
    return findings


# --- frozen snapshots ---------------------------------------------------------


def check_snapshot_pins(snapshots: list[Project]) -> list[Finding]:
    """A frozen resource is internally consistent and actually reproducible.

    Nothing here compares a snapshot to RASA_PRO_VERSION — being exempt from
    that is the whole point of freezing it. What is checked is that the three
    places a project records its version agree with each other, and that a lock
    exists. A frozen project without a lock is not frozen; it is just a project
    with a date written on it, and `uv sync` will resolve it to something the
    author never ran.
    """
    findings: list[Finding] = []
    for project in snapshots:
        pin = read_pyproject_pin(project)
        if not pin:
            findings.append(
                Finding(
                    "snapshot-pin",
                    _rel(project.pyproject),
                    None,
                    "declares no rasa-pro==<version> pin; a frozen resource must "
                    "state the exact version it was verified against",
                )
            )
            continue

        if not project.lockfile.is_file():
            findings.append(
                Finding(
                    "snapshot-pin",
                    _rel(project.path),
                    None,
                    f"missing uv.lock; pinning rasa-pro=={pin} without one does "
                    f"not reproduce what was verified (run: uv lock"
                    f"{' --prerelease=allow' if is_prerelease(pin) else ''})",
                )
            )
        else:
            locked = read_lock_version(project)
            if locked != pin:
                findings.append(
                    Finding(
                        "snapshot-pin",
                        _rel(project.lockfile),
                        None,
                        f"resolved rasa-pro=={locked} but pyproject pins {pin}",
                    )
                )

        verified = read_readme_verified(project)
        if verified is None:
            findings.append(
                Finding(
                    "snapshot-pin",
                    _rel(project.path / "README.md"),
                    None,
                    "no 'Verified with: rasa-pro <version>' line; a frozen "
                    "resource is only as good as the claim it carries",
                )
            )
        elif verified != pin:
            findings.append(
                Finding(
                    "snapshot-pin",
                    _rel(project.path / "README.md"),
                    None,
                    f"claims it was verified with rasa-pro {verified} but pins "
                    f"{pin}; one of the two is wrong",
                )
            )

        setting = read_uv_prerelease_setting(project)
        if is_prerelease(pin) and setting != "allow":
            findings.append(
                Finding(
                    "snapshot-pin",
                    _rel(project.pyproject),
                    None,
                    f'pin {pin} is a prerelease but [tool.uv] prerelease is '
                    f"{setting!r}; resolution will fail on a clean clone",
                )
            )
    return findings


def _index_for(project: Project) -> Path:
    """The README that is supposed to list `project`.

    Community resources are indexed once, at the root of their tier. Wave
    projects are indexed by their own cohort, because a wave charter is the
    thing a reader arrives at — not a repo-wide list of every project ever.
    """
    parts = project.rel.split("/")
    if parts[0] == HEROES_ROOT:
        return REPO_ROOT / HEROES_ROOT / parts[1] / "README.md"
    return REPO_ROOT / parts[0] / "README.md"


def check_index_rows(projects: list[Project]) -> list[Finding]:
    """Every contributed resource is reachable from its index.

    An unlisted directory is invisible: nobody browsing the repository finds it,
    and the author gets no credit for work they did. The typed category folders
    keep their inventory by review convention, because a reader can at least
    guess where to look. `community/` is flat and `heroes/` is keyed by cohort,
    so there is nothing to guess from — enforced there.
    """
    findings: list[Finding] = []
    for project in projects:
        root = _rel(project.path).split("/", 1)[0]
        if root not in (COMMUNITY_ROOT, HEROES_ROOT):
            continue
        index = _index_for(project)
        if not index.is_file():
            findings.append(
                Finding(
                    "index-rows",
                    _rel(index),
                    None,
                    f"missing index README; {project.rel} has nowhere to be listed",
                )
            )
            continue
        if project.path.name not in _read(index):
            findings.append(
                Finding(
                    "index-rows",
                    _rel(index),
                    None,
                    f"does not mention {project.path.name!r}; add its catalog row "
                    f"in the same pull request that adds the directory",
                )
            )
    return findings


# The four direct bank examples share one README layout for junior developers:
# the same second-level headings, in the same order, and no others.
BANK_EXAMPLES = ("jack-henry-symitar", "jack-henry-silverlake", "fiserv-premier-11.0.0-prm",
                 "fiserv-banking-hub-11.0.0.2026.4.1")
BANK_README_HEADINGS = (
    "What this example shows",
    "What you need",
    "Start it",
    "Try these conversations",
    "What is happening",
    "Vendor files and versions",
    "Change it",
    "Troubleshooting",
    "Files",
)


def _level_two_headings(text: str) -> list[tuple[int, str]]:
    """(line, title) for each '## ' heading outside fenced code blocks."""
    headings, fence = [], None  # the open fence's character and length, if any
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.lstrip()
        marker = re.match(r"(`{3,}|~{3,})", stripped)
        if marker:
            run = marker.group(1)
            if fence is None:
                fence = (run[0], len(run))
                continue
            # Only a run of the same character, at least as long, and with nothing
            # after it closes the block; a shorter inner fence is block content.
            if run[0] == fence[0] and len(run) >= fence[1] and not stripped[len(run):].strip():
                fence = None
                continue
        if fence is None and line.startswith("## "):
            headings.append((number, line[3:].strip()))
    return headings


def check_bank_readmes() -> list[Finding]:
    """Each bank example README has exactly the shared headings, in order."""
    findings: list[Finding] = []
    for name in BANK_EXAMPLES:
        folder = REPO_ROOT / "examples" / name
        if not folder.is_dir():
            continue
        readme = folder / "README.md"
        rel = f"examples/{name}/README.md"
        if not readme.is_file():
            findings.append(Finding("bank-readme", rel, None, "missing README.md"))
            continue
        found = _level_two_headings(_read(readme))
        titles = [title for _, title in found]
        if titles == list(BANK_README_HEADINGS):
            continue
        for title in BANK_README_HEADINGS:
            if title not in titles:
                findings.append(Finding("bank-readme", rel, None,
                                        f"missing the heading '## {title}'"))
        for line, title in found:
            if title not in BANK_README_HEADINGS:
                findings.append(Finding("bank-readme", rel, line,
                                        f"'## {title}' is not one of the shared bank README headings; "
                                        f"make it a '###' under the closest one"))
        present = [title for title in titles if title in BANK_README_HEADINGS]
        expected = [title for title in BANK_README_HEADINGS if title in present]
        if present != expected or len(present) != len(set(present)):
            findings.append(Finding("bank-readme", rel, None,
                                    "headings are out of order or repeated; the order is: "
                                    + " > ".join(BANK_README_HEADINGS)))
    return findings


def check_heroes_layout() -> list[Finding]:
    """Rasa Heroes cohorts follow one shape, so a wave is never half-filed."""
    findings: list[Finding] = []
    programme = REPO_ROOT / HEROES_ROOT / "README.md"
    waves = discover_waves()
    if waves and not programme.is_file():
        return [
            Finding(
                "heroes-layout",
                f"{HEROES_ROOT}/README.md",
                None,
                "missing programme README; it is the index every wave links from",
            )
        ]

    programme_text = _read(programme) if programme.is_file() else ""
    for wave in waves:
        rel = _rel(wave)
        if not WAVE_SLUG_RE.match(wave.name):
            findings.append(
                Finding(
                    "heroes-layout",
                    rel,
                    None,
                    f"{wave.name!r} is not a wave slug; use wave-NN-<theme>, "
                    f"zero-padded so directory order is cohort order "
                    f"(e.g. wave-01-voice)",
                )
            )
        if not (wave / "README.md").is_file():
            findings.append(
                Finding(
                    "heroes-layout",
                    f"{rel}/README.md",
                    None,
                    "missing wave charter (dates, theme, stewards, participants)",
                )
            )
        elif wave.name not in programme_text:
            findings.append(
                Finding(
                    "heroes-layout",
                    f"{HEROES_ROOT}/README.md",
                    None,
                    f"does not list the {wave.name!r} wave",
                )
            )

        # Projects belong under `projects/`. A pyproject anywhere else in the
        # wave is invisible to discovery, so it would silently skip every check.
        # Installation creates third-party pyprojects inside virtualenvs.
        # Prune those trees before walking: their contents are dependencies,
        # not contributed projects, and may contain many thousands of files.
        for directory, directories, filenames in os.walk(wave):
            directory = Path(directory)
            location = directory.relative_to(wave).parts
            project_root = (
                len(location) == 2
                and location[0] == WAVE_DIR
                and "pyproject.toml" in filenames
            )
            directories[:] = sorted(
                name for name in directories
                if not (
                    project_root
                    and name in {".venv", "venv"}
                    and (directory / name / "pyvenv.cfg").is_file()
                )
            )
            if "pyproject.toml" not in filenames:
                continue
            pyproject = directory / "pyproject.toml"
            parts = pyproject.relative_to(wave).parts
            if parts[0] != WAVE_DIR or len(parts) != 3:
                findings.append(
                    Finding(
                        "heroes-layout",
                        _rel(pyproject),
                        None,
                        f"project is not at {rel}/{WAVE_DIR}/<project>/ and is "
                        f"therefore skipped by every check",
                    )
                )
    return findings


# ------------------------------------------------------------------------------

# Every check takes (catalog, snapshots, expected) so the registry states, for
# each one, which tier it actually governs. `p` is the maintained catalog; `s`
# is the frozen tier. Checks that read the tree directly ignore both.
CHECKS = {
    "version-consistency": lambda p, s, e: check_version_consistency(e),
    "version-line": lambda p, s, e: check_version_line(e),
    "lock-sync": lambda p, s, e: check_lock_sync(p, e),
    "prerelease-consistency": lambda p, s, e: check_prerelease_consistency(p, e),
    "lock-prereleases": lambda p, s, e: check_lock_prereleases(e),
    "skill-prose": lambda p, s, e: check_skill_prose(),
    "nested-if": lambda p, s, e: check_nested_if(),
    # Both tiers: a frozen resource still has to say who verified it and when.
    "resource-metadata": lambda p, s, e: check_resource_metadata(p + s),
    "secret-hygiene": lambda p, s, e: check_secret_hygiene(),
    # Both tiers: a frozen resource can leak a real name as easily as a
    # maintained one, and the reader cannot tell intent from bytes.
    "fictional-data": lambda p, s, e: check_fictional_data(),
    "workflow-pins": lambda p, s, e: check_workflow_pins(),
    "agent-config-keys": lambda p, s, e: check_agent_config_keys(),
    "brand-terms": lambda p, s, e: check_brand_terms(),
    "llm-model-group": lambda p, s, e: check_llm_model_group(p + s),
    # Both tiers reject literal credentials and misplaced voice keys;
    # only the removed api_key_env syntax follows the frozen engine pin.
    "api-key-env": lambda p, s, e: check_api_key_env(),
    "project-memory-writes": lambda p, s, e: check_project_memory_writes(p + s),
    "env-example": lambda p, s, e: check_env_examples(p + s),
    "snapshot-pin": lambda p, s, e: check_snapshot_pins(s),
    # Both tiers: `community/` is maintained, `heroes/` is frozen, and a
    # resource in either is unreachable if its index does not list it.
    "index-rows": lambda p, s, e: check_index_rows(p + s),
    "heroes-layout": lambda p, s, e: check_heroes_layout(),
    "bank-readme": lambda p, s, e: check_bank_readmes(),
}


# ------------------------------------------------------------------------------
# declared invalid fixtures
# ------------------------------------------------------------------------------

#: Files that are wrong on purpose (a teaching input the engine mishandles
#: silently). One entry per FILE: {"path", "check", "reason"}. Only that exact
#: (path, check) is suppressed, never a glob and never another check on the same
#: file, and the finding is still printed as a declared invalid fixture.
INVALID_FIXTURES_FILE = _SCRIPTS / "invalid_fixtures.json"
DECLARATION_CHECK = "invalid-fixtures"


def _declaration_error(message: str) -> Finding:
    return Finding(DECLARATION_CHECK, _rel(INVALID_FIXTURES_FILE), None, message)


def load_invalid_fixtures(
    declarations: Path | None = None, tracked: set[str] | None = None
) -> tuple[dict[tuple[str, str], str], list[Finding]]:
    """Read the declarations. Anything malformed becomes an error, never a pass."""
    source = declarations or INVALID_FIXTURES_FILE
    if not source.exists():
        return {}, []
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {}, [_declaration_error(f"not valid JSON: {exc}")]
    if not isinstance(data, list):
        return {}, [_declaration_error("must be a list of {path, check, reason} objects")]
    if tracked is None:
        tracked = {_rel(p) for p in _tracked_files()}
    entries: dict[tuple[str, str], str] = {}
    seen_paths: set[str] = set()
    problems: list[Finding] = []
    for index, entry in enumerate(data):
        where = f"entry {index}"
        if not isinstance(entry, dict) or set(entry) != {"path", "check", "reason"}:
            problems.append(_declaration_error(f"{where}: needs exactly path, check and reason"))
            continue
        path, check, reason = entry["path"], entry["check"], entry["reason"]
        if not all(isinstance(v, str) for v in (path, check, reason)):
            problems.append(_declaration_error(f"{where}: path, check and reason must be strings"))
            continue
        if not reason.strip():
            problems.append(_declaration_error(f"{where}: reason must not be empty"))
        if any(ch in path for ch in "*?[]") or path != Path(path).as_posix() \
                or path.startswith("/") or ".." in Path(path).parts:
            problems.append(_declaration_error(
                f"{where}: path must be a normalized repository-relative file, not a glob: {path!r}"))
            continue
        if path not in tracked:
            problems.append(_declaration_error(f"{where}: {path} is not a tracked file"))
            continue
        if check not in CHECKS:
            problems.append(_declaration_error(f"{where}: unknown check {check!r}"))
            continue
        if path in seen_paths:
            problems.append(_declaration_error(f"{where}: {path} is declared twice; one entry per file"))
            continue
        seen_paths.add(path)
        entries[(path, check)] = reason
    return entries, problems


def apply_declared_fixtures(
    findings: list[Finding],
    selected: list[str],
    declarations: Path | None = None,
    tracked: set[str] | None = None,
) -> tuple[list[Finding], list[Finding]]:
    """Split findings into (still to report, declared invalid fixtures).

    A declaration that no longer produces its finding is stale and is an error,
    so the list cannot outlive the file it excuses or hide a different problem.
    """
    entries, problems = load_invalid_fixtures(declarations, tracked)
    kept: list[Finding] = []
    declared: list[Finding] = []
    produced: set[tuple[str, str]] = set()
    for finding in findings:
        key = (finding.path, finding.check)
        if key in entries and finding.severity == SEVERITY_ERROR:
            declared.append(finding)
            produced.add(key)
        else:
            kept.append(finding)
    for (path, check), _reason in entries.items():
        if check in selected and (path, check) not in produced:
            problems.append(_declaration_error(
                f"stale declaration: {path} no longer fails {check}; remove the entry"))
    return kept + problems, declared


def run_checks(selected, projects, snapshots, expected):
    """Run the named checks; return (findings to report, declared invalid fixtures)."""
    findings: list[Finding] = []
    for name in selected:
        findings.extend(CHECKS[name](projects, snapshots, expected))
    return apply_declared_fixtures(findings, list(selected))


def _c(code: str) -> str:
    return code if sys.stdout.isatty() else ""


GREEN, RED, YELLOW, DIM, RESET = (
    _c("\033[92m"), _c("\033[91m"), _c("\033[93m"), _c("\033[2m"), _c("\033[0m")
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    parser.add_argument(
        "--check", action="append", default=[], metavar="NAME",
        help="Run only these checks (repeatable)",
    )
    parser.add_argument("--list", action="store_true", help="List check names and exit")
    parser.add_argument(
        "--strict", action="store_true", help="Treat warnings as failures"
    )
    parser.add_argument("--version", default=None, help="Expected version override")
    args = parser.parse_args()

    if args.list:
        for name in CHECKS:
            print(name)
        return 0

    selected = args.check or list(CHECKS)
    unknown = [c for c in selected if c not in CHECKS]
    if unknown:
        print(f"Unknown check(s): {', '.join(unknown)}", file=sys.stderr)
        return 2

    expected = read_expected_version(args.version)
    projects = discover_projects()
    snapshots = discover_projects("snapshots")

    findings, declared = run_checks(selected, projects, snapshots, expected)

    errors = [f for f in findings if f.severity == SEVERITY_ERROR]
    warnings = [f for f in findings if f.severity == SEVERITY_WARNING]

    if args.json:
        print(json.dumps({
            "expected": expected,
            "projects": len(projects),
            "snapshots": len(snapshots),
            "checks": selected,
            "errors": len(errors),
            "warnings": len(warnings),
            "findings": [asdict(f) for f in findings],
            "declared_invalid_fixtures": [asdict(f) for f in declared],
        }, indent=2))
        return 1 if errors or (args.strict and warnings) else 0

    print(f"Linting {len(projects)} catalog project(s) against rasa-pro=={expected}")
    if snapshots:
        print(f"{DIM}Plus {len(snapshots)} frozen snapshot(s), held to their own "
              f"pins (see docs/SNAPSHOTS.md){RESET}")
    print(f"{DIM}Checks: {', '.join(selected)}{RESET}\n")

    for finding in declared:
        print(f"{DIM}declared invalid fixture: {finding.location()} fails {finding.check} "
              f"on purpose (scripts/invalid_fixtures.json){RESET}")
    if declared:
        print()

    if not findings:
        print(f"{GREEN}✓ All {len(selected)} checks passed.{RESET}")
        return 0

    by_check: dict[str, list[Finding]] = {}
    for finding in findings:
        by_check.setdefault(finding.check, []).append(finding)

    for name, group in by_check.items():
        print(f"{RED if any(f.severity == SEVERITY_ERROR for f in group) else YELLOW}"
              f"{name}{RESET} ({len(group)})")
        for finding in group:
            mark = "✗" if finding.severity == SEVERITY_ERROR else "⚠"
            colour = RED if finding.severity == SEVERITY_ERROR else YELLOW
            print(f"  {colour}{mark}{RESET} {finding.location()}\n      {finding.message}")
        print()

    passed = len(selected) - len(by_check)
    print(f"{len(errors)} error(s), {len(warnings)} warning(s); {passed} check(s) clean")
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
