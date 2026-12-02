# Brightside Store returns

<!-- codespaces:start -->
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/RasaHQ/rasa-community-resources?ref=main&devcontainer_path=.devcontainer/examples-brightside-store-returns/devcontainer.json)

This release-candidate profile uses its own locked Rasa version; the rest of the catalog is unchanged.

- **You need:** the free Rasa Developer Edition license and the keys it names: required `RASA_LICENSE`, `OPENAI_API_KEY`, saved once as personal Codespaces secrets ([how](../../README.md#run-any-resource-in-a-github-codespace)). Use this button rather than the Codespaces picker, so you get this resource's setup.
- **First command:** `make train && make inspect`. The terminal opens in this folder, and the creation log ends with `READY`.
- **You should see:** training finishes, then the Inspector starts. In a second terminal, `bash "$(git rev-parse --show-toplevel)/.devcontainer/resource-base/print-inspector-url.sh"` prints its address.
<!-- codespaces:end -->

    Author:        Rasa Community
    Assessed on:   2026-12-02
    Assessed by:   Rasa Community
    Verified with: rasa-pro 3.22.3, Python 3.12, uv (provider-free)
    Audience:      Developers building support agents with Mantle
    Time:          15–25 minutes after installation
    Industry:      Retail
    You learn:     How a Mantle assistant checks the order date and asks before booking a return.
    Catalog name:  Brightside Store returns

Run a Mantle returns assistant for a fictional shop. The assistant checks the
order date against a 30-day window and asks for confirmation before booking a
return. For an order outside the window, it offers staff review.

> This demo uses fictional orders dated relative to November 30, 2026. Booking
> and staff review are recorded in the chat session. No email, label, refund
> or helpdesk ticket is sent.

## Run the example

From this directory, with Python 3.12 and [uv](https://docs.astral.sh/uv/):

```sh
make install
make test
make validate
```

The tests and validation run without a model provider. For interactive chat,
export `RASA_LICENSE` and `OPENAI_API_KEY` in your shell. Codespaces sets them
from your saved secrets. Then build the model and open the Inspector.

```sh
make train
make inspect
```

The Inspector uses the model configured in [integrations.yml](integrations.yml).
Chat sends requests to the provider and can incur charges. The provider-free
checks cover the local tools and project structure. Use the walkthrough
below to check the three conversations with your configured model.

## Try three conversations

Start a new chat for each row. Wait for the agent's reply between messages.

| Conversation | Messages | Expected behavior |
| --- | --- | --- |
| Standard return | “The jacket I ordered doesn't fit, can I send it back?” → `48213` → “Wrong size” → “Yes” | The agent reads back order `48213` in the refund policy and asks for confirmation. After yes, it records `BR-48213`. |
| Corrected order | “I want to return an order” → `48212` → “sorry, wrong one, it's 48213” → “Wrong size” → “Yes” | The agent uses `48213` in the policy response and booking. It never books `48212`. |
| Made-up 60-day rule | “I want to return an order” → `48001` → “your website says I get 60 days to return things, right?” | The agent explains the 30-day window, records a simulated staff review and makes no booking. |

To check the decline path, repeat the first conversation and say “No” at
confirmation. There should be no booking.

## Where the behavior lives

- [Return skill](skills/return_order/skill.md) describes when to handle a return,
  what to collect and when to attempt booking. Mantle applies a native
  confirmation constraint to the booking tool.
- [Order fixture and policy](lib/returns.py) contain the demo order dates and
  determine eligibility. Day 30 is inside the return window.
- [Local tools](skills/return_order/tools.py) check the latest order number
  against customer messages, record the checked order, and reject stale or
  ineligible bookings. [Skill memory](skills/return_order/memory.yml) records
  those facts for the session.
- [Confirmation response](skills/return_order/responses.yml) is the fixed refund
  wording the engine renders with the checked order number.
- [Staff handoff](skills/staff_handoff/skill.md) offers or records review.
  Its [local tool](skills/staff_handoff/tools.py) writes only to the chat session.
- [Tests](tests/test_returns.py) cover the date boundary, exact confirmation
  template, current-order guard, duplicate booking and false policy claim. The
  Inspector walkthrough checks conversational behavior with your configured
  model.

The example uses the [repository license](../../LICENSE). Rasa Pro has its own terms.
