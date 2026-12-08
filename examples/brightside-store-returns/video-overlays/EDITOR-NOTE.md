# Video 1 code overlays for read-aloud v9

Show the Mantle project in Claude Code. The developer runs `rasa init` once to
connect Claude Code to the Rasa tools. The Rasa Copilot scaffolds the Return an
order skill and its tools from a plain-language description. Show the skill
files and the tool excerpts when the narration describes how the agent works.

| v9 cards | What to show |
| --- | --- |
| 21–22 | [Order lookup](01-get-order.py), [the fields it records](01b-order-facts.py), and [the return tool](02-create-return.py) |
| 25–27 | [Fictional order dates and the 30-day window](03-demo-orders.py) |
| 28–33 | [Confirmation gate](04-confirmation-gate.yml) and [saved response](05-saved-response.yml) |
| 37–42 | The Copilot generates and runs the three simulations. Show their pass or fail results where the recording includes them. Use Mantle Inspector for the conversation and tool trace. |

Use a 1080p code panel with line wrapping off. On order `48213`, show
`2026-11-20` and `within_return_window: true`. Show the saved response
with `{checked_order}` filled in. After confirmation, the simulated return
reference is `BR-48213`. On order `48001`, show `2026-10-16`,
`within_return_window: false`, and the simulated staff review. For the
correction, use `48212` first and then `48213`.

The excerpts come from the checked-in Mantle example. For the build and test
workflow, see [Mantle Getting Started](https://rasa.com/docs/mantle/getting-started.md).
