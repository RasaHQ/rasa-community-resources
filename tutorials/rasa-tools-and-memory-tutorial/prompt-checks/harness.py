"""Run this tutorial's agent through the Mantle orchestrator with a scripted model.

Real: project validation, skill and tool loading, the tools themselves, memory,
tracker, prompt building and the orchestrator. Scripted: the model, which makes
the tool calls and replies each script lists. Nothing is sent over the network
to a model. These are internal classes of Rasa Pro 3.22.3, so another release
may need changes here.
"""
import itertools, json, logging, os, shutil, sys, tempfile
from pathlib import Path

os.environ.setdefault("RASA_TELEMETRY_ENABLED", "false")
os.environ.setdefault("OPENAI_API_KEY", "not-a-real-key")  # named by integrations.yml, never used
sys.dont_write_bytecode = True

import structlog
structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))
logging.disable(logging.CRITICAL)

import rasa.core.processor  # noqa: F401  same import order as the server
import tiktoken
from rasa.core.channels.channel import CollectingOutputChannel, UserMessage
from rasa.mantle.model_archive import bootstrap as B
from rasa.mantle.model_archive.snapshot import populate_snapshot
from rasa.mantle.orchestration import orchestrator as O
from rasa.mantle.orchestration.skill_executor import SkillExecutor
from rasa.mantle.orchestration.turn_context import MessageTurnContext
from rasa.mantle.prompts.constructor import PromptConstructor
from rasa.mantle.state.tracker_handle import make_tracker_handle
from rasa.mantle.state.turn import incoming_turn_from_user_message
from rasa.mantle.validation import validate_project
from rasa.shared.core.events import UserUttered
from rasa.shared.core.trackers import DialogueStateTracker
from rasa.shared.providers.llm.llm_response import LLMResponse, LLMToolCall

TUTORIAL = Path(__file__).resolve().parent.parent
ENCODING = tiktoken.get_encoding("o200k_base")
_ids = itertools.count(1)


def tokens(value):
    """Token count of a string, or of a value as JSON. A provider may count a little differently."""
    return len(ENCODING.encode(value if isinstance(value, str) else json.dumps(value)))


def call(name, **args):
    return LLMToolCall(id=f"c{next(_ids)}", tool_name=name, tool_args=args)


def copy_tutorial(edits=()):
    """Copy the agent to a temporary folder, applying (file, old, new) edits."""
    root = Path(tempfile.mkdtemp(prefix="prompt-checks-")) / "agent"
    shutil.copytree(TUTORIAL, root, ignore=shutil.ignore_patterns(
        ".venv", "prompt-checks", "__pycache__", "models", ".rasa", ".env"))
    for rel, old, new in edits:
        text = (root / rel).read_text()
        assert old in text, f"edit does not apply to {rel}"
        (root / rel).write_text(text.replace(old, new, 1))
    return root


class Script:
    def __init__(self):
        self.queue, self.seen = [], []

    async def acompletion(self, messages, tools=None, model_settings=None):
        self.seen.append((json.loads(json.dumps(messages)), tools or []))
        item = self.queue.pop(0)
        if isinstance(item, str):
            return LLMResponse(id="x", created=0, choices=[item])
        return LLMResponse(id="x", created=0, choices=[], tool_calls=item)


class Chat:
    def __init__(self, root):
        # The tools import this tutorial's own lib package.
        for name in [m for m in sys.modules if m == "lib" or m.startswith("lib.")]:
            del sys.modules[name]
        sys.path.insert(0, str(root))
        validate_project(root)
        snapshot = Path(tempfile.mkdtemp())
        populate_snapshot(snapshot / B.MANTLE_SNAPSHOT_DIR, root, root / "agent.yml")
        self.static = B._resolve_from_extracted(snapshot, root)
        self.model = Script()
        O.LLMClient.from_bootstrap = classmethod(lambda cls, b: self.model)
        self.tracker = DialogueStateTracker("u1", slots=None)
        self.channel = CollectingOutputChannel()

    async def say(self, text, *replies):
        """Send one user message. Returns the model calls it caused."""
        self.model.queue = list(replies)
        before = len(self.model.seen)
        message = UserMessage(text, self.channel, "u1")
        self.tracker.update(UserUttered(text))
        handle = make_tracker_handle(self.tracker, self.static)
        a = self.static
        executor = SkillExecutor(
            skill_catalog=a.skill_catalog, tool_funcs=a.tool_funcs, response_registry=a.response_registry,
            mcp_runtime=None, tool_timeout=a.agent.tool_timeout, hooks=a.hooks,
            preconditions=a.agent.preconditions, builtin_tool_constraints=a.agent.orchestrator.tool_constraints)
        orchestrator = O.Orchestrator(skill_executor=executor, prompt_constructor=PromptConstructor(), static_data=a)
        turn = incoming_turn_from_user_message(message)
        async with MessageTurnContext(tracker_handle=handle, turn=turn, output_channel=self.channel,
                                      sender_id="u1", hooks=a.hooks):
            result = await orchestrator.run_turn(handle, turn)
        assert result.error is None, result.error
        assert not self.model.queue, "the engine asked the model fewer times than the script expects"
        return self.model.seen[before:]


FAILED = []


def check(label, condition):
    if not condition:
        FAILED.append(label)
        print("UNEXPECTED:", label)


def finish():
    print(f"\nunexpected results: {len(FAILED)}")
    sys.exit(1 if FAILED else 0)
