# Brief me before I fly — work in progress

<!-- codespaces:start -->
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/RasaHQ/rasa-community-resources?ref=main&devcontainer_path=.devcontainer/examples-mantle-flight-briefing-openai-agents/devcontainer.json)

- **You need:** the free Rasa Developer Edition license and the keys it names: required `RASA_LICENSE`; optional `OPENAI_API_KEY`, `DEEPGRAM_API_KEY` (the resource runs without them), saved once as personal Codespaces secrets ([how](../../README.md#run-any-resource-in-a-github-codespace)). Use this button rather than the Codespaces picker, so you get this resource's setup.
- **First command:** `make run-scripted`. The terminal opens in this folder, and the creation log ends with `READY`.
- **You should see:** the launcher reports ready; open forwarded port 8942 for the card page.
<!-- codespaces:end -->

Author: Mator Clawson
Assessed on: not_provided
Assessed by: not_provided — independent fresh-clone acceptance pending
Verified with: Python 3.12, the committed registry locks; complete demo qualification pending
Audience: Practitioners connecting Rasa Mantle to a managed specialist
Time: Allow time for the first dependency download
Industry: Travel
You learn: How a Mantle agent shows a pre-flight briefing built from public sources beside the conversation.
Catalog name: Pre-flight briefing agent with OpenAI Agents
Status: work in progress

**Self-paced start:** [SELF-PACED-GUIDE.md](SELF-PACED-GUIDE.md) gives five checkpoints with expected behavior and failure cases.

**Draft class head: the complete path is awaiting independent acceptance.**
From this checkout, create your private credential file and fill in your own values,
then install and start the demo:

```sh
cd examples/mantle-flight-briefing-openai-agents
make env
# Fill in your own values in .env with a text editor.
make setup
make run
```

For a new checkout after the class PR is merged:

```sh
git clone https://github.com/RasaHQ/rasa-community-resources.git
cd rasa-community-resources/examples/mantle-flight-briefing-openai-agents
make env
# Fill in your own values in .env with a text editor.
make setup
make run
```

Use a Git clone, or run `git init` in this example folder after unzipping so credential tracking
and ignore checks can operate. Install Python 3.12 and `uv` first. The actual Mantle Inspector also requires
`RASA_LICENSE` (the free Developer Edition license) in the example-root `.env` or your shell, including in scripted mode;
the launcher never bypasses the engine license check. Model and voice keys are
optional for the scripted text path. Before class, [sign up for your own free
Developer Edition license](https://rasa.com/rasa-pro-developer-edition-license-key-request)
and put the issued license in the template’s `RASA_LICENSE` entry; submitting the
form alone does not make the runtime ready.

 Setup creates separate worker and Mantle
`.venv` environments from their committed locks. Both install `zeocore` from
PyPI; no private wheel, sibling checkout or editable source is used. Setup is
safe to repeat. A missing prerequisite stops with a sentence naming the fix.

## Open the actual Mantle inspector and the card page

Run starts the public-source briefing service and the actual `rasa inspect`
server. It trains the project first and keeps ownership of the processes.
Open **http://127.0.0.1:8942/** when the launcher reports ready: the combined
page shows the actual Inspector conversation beside the source cards. The
separate `/cards` and Inspector URLs are printed for diagnostics.
Press Ctrl-C in the launcher terminal to stop both
services and their children. If either port is occupied, the launcher refuses;
it does not stop another user's service.

With your Developer Edition license and no model keys, the Inspector uses
**SCRIPTED tool selection**. The pinned
engine, skill execution, MCP requests, hooks and browser Inspector are real;
the selection of tools is deterministic and is not model reasoning. This is
separate from `scripted_demo.py`, the historical console-only replay harness.

For an explicitly keyless run even when your shell has model keys:

```sh
./demo run --scripted
```

In the Inspector, start in ordinary words:

```text
I'm heading to New York. Which flights are already in the air?
```

Choose a returned flight, for example “the second one”, then answer “the 6 pm
meeting tomorrow”. If you know the flight, say “Lufthansa 400 to JFK”. Code
resolves airline names, airport names and the destination's local date/time;
the model does not invent those values. Ambiguous details get a short question.
Flight discovery covers the selected published NYC routes described below;
for other destinations, supply the airline or flight number in ordinary words.

Airport-to-city travel starts with a visible, bundled planning allowance.
It is an assumption, not live traffic or a guaranteed baggage/immigration time.
Say “allow an hour to get into town” to change it while preserving your flight
and meeting. Landing estimates are computed from observed position and ground
speed, not airline schedules. Partial searches and source failures are explicit.

The four cards are flight position with a computed arrival estimate, hourly
weather, the arrival/transfer/meeting timeline, and a currency watchlist. Market
values are daily reference rates, not live stock quotes. Source outages and
missing observations show unavailable reasons rather than invented values.
See [source choices and attribution](SOURCE-CHOICES.md). Values come from source
handlers, never from model prose. The card page uses Core's renderer, inline
styles and SVG; it loads no remote browser assets.

## Optional live model and voice

Use `make run-voice` for the patched Deepgram path described below. Earlier unpatched recorded-audio attempts failed after selection; their failure remains recorded. The physical microphone path is unqualified.

Only the facilitator or participant supplies keys in the ignored example-root
`.env` or their shell. Never paste values into chat, committed files, URLs or logs. The local voice command uses scripted selection; the separate live-model path uses the selected model group
in `project/agent.yml`. Set `orchestrator.model_group` to `openai` or `anthropic` and export
the matching provider key. A key for the other group alone does
not establish readiness.

This example pins Rasa Pro 3.22.3. The file-audio check completed flight search, flight confirmation and meeting time on that pin. The workshop's Chapter 0 runs on Rasa Pro 3.21.0.

Voice uses Deepgram Flux and Aura-2 through the maintained project integration.
Voice is opt-in: supply `DEEPGRAM_API_KEY` and run `make run-voice`. Ordinary `make run` leaves voice off.
Voice must not block the cards or scripted path. The owner-supplied Flux/Aura-2
configuration is merged only in the Inspector process, without writing keys.
If the voice-configured Inspector cannot start, the launcher stops its owned
process group and retries the actual Inspector once in text mode, leaving the
source service running. `--scripted` disables model
and voice credentials in its children. Actual voice failure fallback and spoken
weather scenario S13 require the operator's live check. Audio-file proof does not qualify a physical microphone.
The owner-maintained doctor prints only SET or MISSING for credential names.

The launcher reads only `RASA_LICENSE`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`
and `DEEPGRAM_API_KEY` from this one `.env`; any other assignment is refused.
Use single-line `NAME=value` entries, optionally enclosing a value in matching
single or double quotes, with comments on separate lines. Values stay literal:
there is no variable expansion or shell evaluation. A shell variable takes
precedence only when that shell value is non-empty; an empty shell value uses
the file. The launcher passes values only to its child processes and leaves your shell unchanged. Git-tracked
`.env` files, files not ignored by Git, files larger than 4 KiB,
group/world-writable files, symlinks and runtime dotenv files in `project/` or
`worker/` are refused. Never commit `.env`; keep the empty `.env.example` as the shared template.
Implicit engine and uv dotenv loading stays disabled. Setup and offline tests
do not read participant credential values and strip shell credentials before
starting build tools or test processes.

Run `make help` for the ordered commands. `make env` copies the empty template
only if `.env` is absent, makes it private (mode 600), and prints the credential
names and sign-up links. `make doctor` checks readiness without printing values;
`make run-scripted` starts the labelled text fallback; `make test` runs offline
controls without participant keys. `make stop` contacts only this checkout’s
private control socket and lets its launcher stop both child process groups.
`make clean` removes only the local worker/project `.venv` directories marked by
this checkout’s successful setup. It preserves `.env`, caches, models, other
files and other checkouts; it refuses unmarked environments and a running demo.
The `./demo setup` and `./demo run` commands remain available underneath Make.

## Provenance, access and remaining checks

The service runs with a private, fresh `BRIEFING_MCP_TOKEN` passed only to its
children. A private briefing ID permits get/revise access. Possession is not
engine-sender isolation; never share or log that ID. Existing hooks protect its
presentation. No listing or enumeration tool is provided.

This launcher does not implement an alternate inspector, a provider API, a
credential store or a card renderer. Its scripted provider is installed only
in the child process at the pinned engine's LLM-client factory. No installed
engine file is edited. Unsupported engine or Core releases fail startup rather
than opening a replacement chat page.

The source-adapter/renderer release pin, owner engine/voice configuration,
independent clean-clone run, four-card screenshots, second-act checkpoint and
operator live check remain receiving gates. A passing launcher unit test is
not browser or class acceptance. The factory second act and completed market
card checkpoint must be demonstrated before the class is accepted; the
launcher does not relabel an old console transcript as that demonstration.

See [the Mantle project guide](project/README.md) and
[the managed specialist worker](LIVE-WORKER.md) for the current boundaries.
Both use this launcher; historical wheel and two-shell experiments are not the
class setup path.

Teaching code uses the repository [license](../../LICENSE). Rasa Pro has its own
terms; any license requirement is an explicit prerequisite, not a skipped check.

For a temporary tailnet viewer, set `BRIEFING_VIEWER_HOST` in the terminal to
this host's assigned address inside 100.64.0.0/10. Optionally set
`BRIEFING_VIEWER_NAME` to its `*.ts.net` name, then use `./demo run` (or pass
`--host` with that address). Open `http://YOUR_VIEWER_NAME:8942/` from the
allowed device. Without these options, launch stays on 127.0.0.1. Neither
service binds to a wildcard or public address. MCP still requires its runtime
authentication token.

**Tailnet access:** Inspector on port 5005 has no authentication of its own.
Any tailnet device that can reach it can drive the agent using the running
facilitator's model key and license. Before enabling this viewer, restrict the
Tailscale ACL to the operator's device, or obtain the operator's explicit
acceptance of this temporary exposure. Then record that condition in the
terminal with `BRIEFING_VIEWER_ACCESS=operator-device-acl` or
`BRIEFING_VIEWER_ACCESS=operator-accepted`. This declaration does not configure
an ACL; the launcher refuses a tailnet start without it. The card display is shared with those
viewers, not private per browser. No keys belong in a URL or repository file.

When a source provides no route, the live position remains visible. Name the
airport in ordinary words, such as “Heathrow”, to supply your destination.
Traveller-supplied destinations are labelled; a conflicting source route is flagged.

The twelve-airport reference is derived from [OurAirports](https://github.com/davidmegginson/ourairports-data),
public domain under its Unlicense, pinned to source commit
`b529623d2a0b09a9be78d37fc7a7a5e1e16e3451`. Its source CSV digest, IANA
city timezone attribution, airline aliases and dated airport transport links
are recorded in `briefing/traveller-reference-20261022.json`.
Timezone mappings and conservative airport-to-city allowances are class-authored;
OurAirports is not claimed as their source. No runtime airport lookup occurs.

The managed specialist uses `gpt-6-astra`, as in the [official Agents session example](https://developers.openai.com/api/docs/guides/agents-api/sessions).
The Mantle agent selects its model group in `project/agent.yml`. The group definitions live in `project/integrations.yml`.
`gpt-4.1-mini` works for that conversation but the live Agents API refused it in
our qualification. To use another compatible specialist model, set
`BRIEFING_AGENTS_MODEL` in your shell; it is not another key in `.env`.
Without an OpenAI key, source tool selection is explicitly SCRIPTED; an OpenAI
key with the default native model enables the combined Agents/public-source path.

The source worker pins OpenAI 3.36.1 and Core 0.36.3. The specialist explicitly
disables the hosted environment network; public reads remain in local fixed-host
handlers. It does **not** send `spend_control`: the actual service rejected that
field even though this SDK exposes it. There is no per-session monetary cap in
this example. Any OpenAI project budget is configured outside this example;
call, deadline and timeout limits are execution bounds, not money guarantees.
Funded rehearsal use remains subject to the facilitator's recorded budget scope.

Flight discovery uses a local published-route input in
`briefing/nyc-routes-vrs-20261022.json`. Its loader verifies a fixed SHA256 before
parsing. `briefing/nyc-routes-SOURCE.json` records the original public CSV hashes,
source commit/date and CC0 license. The 76 KB subset contains 1,762 two-airport
routes for 16 selected airlines ending at JFK, EWR or LGA. It is incomplete
coverage, not a live filed-flight-plan or schedule source. No aircraft-owner or
registration dataset is bundled and runtime loading makes no network request.
**Integration checkpoint:** the published Core 0.36.3 finder is pinned in both
registry locks. The actual installed reader, real MCP requests, numbered flight
selection, natural meeting input and four graphical cards pass an injected-provider
integration control. No live provider/model, browser or voice acceptance is inferred
from that control. Final consumer review and preview rehearsal remain required.

## Voice, locally

Run on your own Mac from this example directory. Keep the terminal running. Create your own Deepgram API key at https://console.deepgram.com/ (Deepgram offers free starting credit).

```sh
make env
# Edit the ignored .env: set RASA_LICENSE and DEEPGRAM_API_KEY.
make setup
make run-voice
```

Open http://127.0.0.1:8942 in Chrome, allow microphone access, then start the voice conversation. Ask which flights are in the air heading to New York; confirm the suggested flight; say “six PM tomorrow”. The page should show four source cards. Local loopback supports browser microphone access without tailnet, TLS or browser flags.

Voice uses Deepgram and explicitly scripted Mantle tool selection with real public sources. No OpenAI key is needed for this command. Only the Inspector child receives the Deepgram key. `make run-scripted` remains a text path without voice or model calls; `make run` retains the separate model path with voice disabled. File-audio tests passed on the patched runtime; a physical microphone still needs permission and device testing on your Mac.

If the default ports are occupied:

```sh
BRIEFING_PAGE_PORT=8960 BRIEFING_INSPECTOR_PORT=5020 make run-voice
```

Use the printed page address. Stop the processes with Ctrl-C. Voice includes the pinned-engine in-memory repair in `voice_patch.py`; no installed package is edited.

## Requalify the voice repair after changing pins

Rasa Pro 3.22.3 handles Flux final transcripts and reconnects. The patch in `voice_patch.py` sends a short silence frame when Flux is idle. The three-turn file-audio check used Python 3.12.13, Core 0.36.3, Flux and Aura-2. Mantle used scripted tool selection and there was no evaluator model. A different Rasa Pro or Core version requires a new file-audio check.

After either pin moves, run the offline voice-patch regressions in the example's project environment, including EndOfTurn-only text, reconnect and idle silence. Then run real Deepgram file inputs through the Inspector: flight search, “yes that one”, and “six pm tomorrow” for travel; a factory request and its actual protected result for the factory. Record the exact versions, source head, transcripts and result before adding a qualified pair. This proves file speech only; physical microphone/browser permission needs a separate check. No provider call is part of the offline tests.

## Receive the reviewed factory candidate

The normal public-source runner already has four cards. The factory receiving
exercise is a separate opt-in mode: `--factory-baseline` reads only flight,
weather and arrival timeline sources. It makes no market request.
`--factory-received RECEIVING_DIR` adds the exact reviewed A6 market module
from a staged receiving directory. Both options belong to `python -m briefing`,
are mutually exclusive with the other source/model modes, and use SCRIPTED tool
control. Ambient model credentials do not turn either option into a model run.

This receiver admits only the recorded A6 candidate with digest
`ee6fafca627dcb6a07a7f7def556c2887f3c73dcf667684d38b45316f15031c1`.
It is not a general loader for new Python plugins or arbitrary ACCEPT records.
The owning facilitator supplies the original run directory and a new, separate
receiving directory. From this example folder, using the locked worker:

```python
from pathlib import Path
import subprocess
from briefing.factory_receiver import SOURCE_HEAD, stage_accepted_run

target_head = subprocess.check_output(
    ['git', 'rev-parse', 'HEAD'], text=True).strip()
if subprocess.check_output(['git', 'status', '--porcelain'], text=True).strip():
    raise RuntimeError('Use a clean committed receiving tree')
Path('.demo-cache').mkdir(exist_ok=True)
receipt = stage_accepted_run(
    '/path/to/original-reviewed-run', '.demo-cache/f7-received',
    source_head=SOURCE_HEAD, target_head=target_head)
assert receipt['status'] == 'STAGED'
assert receipt['product_acceptance'] == 'NOT_RUN'
```

Staging checks the supplied records for a completed native turn, exact task and
protected ACCEPT, then verifies the file allowlist and fixed reviewed candidate
bytes. These JSON records are self-attested: anyone can write such fields, and
the included fixture can pass the same checks. They do not authenticate a model
run. The receipt records the SHA256 of the exact native, console, decision and
task bytes that were parsed, labelled `self_attested_records_not_authenticated`,
so different input records remain distinguishable. Hashing does not establish
their origin. `source_head` names the owner-declared acquisition driver revision,
which predates the staging hook; it is not an observed runtime revision.
The receiver copies only the two admitted candidate files
and a staging receipt. It never writes into the original run, executes the
builder's tests or starts a process. Reusing a receiving directory is refused.
The target head is the owner's declared source revision, not an observed
running revision. `make_receiver_hook` supplies the existing trusted driver
callback shape with `NOT_RECORDED/candidate_staged` and null runtime heads;
staging cannot claim `APPLIED_RESTARTED`.

Received mode rechecks the staging receipt and module bytes before each
briefing, then calls the fixed reviewed `market_card(sources, currencies)`
function. Core supplies and validates its reference rates, computed changes,
provenance and unavailable result. A missing market source keeps the fourth
card unavailable and the job incomplete; it never invents a rate or substitutes
a replay. The candidate's test file remains opaque evidence.

Run the offline controls without a model, provider request or service restart:

```sh
worker/.venv/bin/python -m unittest discover -s tests -p 'test_factory_*.py' -v
```

Those controls use explicit synthetic HTTP responses with real Core contracts,
Jobs and the HTTP app. They show three cards before receiving and four after,
with unchanged flight/weather/timeline values and meeting input. They are not
an actual process-restart receipt. The receiving owner still has to review the
source, restart an isolated owned runtime with the chosen option and verify
the three-to-four-card change over product HTTP. A factory ACCEPT, staging
receipt or injected HTTP test alone does not complete that product acceptance.
