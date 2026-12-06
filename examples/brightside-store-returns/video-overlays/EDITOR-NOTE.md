# Video 1 code overlays for read-aloud v8

Use these excerpts during the Mantle demo voice-over. The developer has
already connected both tools to the Return an order skill. Show the tools
when Rod talks about checking how the skill uses them.

| v8 cards | What to show |
| --- | --- |
| 21–22 | [Order lookup](01-get-order.py), [the fields it records](01b-order-facts.py), and [the return tool](02-create-return.py) |
| 25–27 | [Fictional order dates and the 30-day window](03-demo-orders.py) |
| 28–33 | [Confirmation gate](04-confirmation-gate.yml) and [saved response](05-saved-response.yml) |
| 37–42 | Mantle Inspector evidence from the conversations. Label a check as an evaluation only when it appears in the recording. |

Use a 1080p code panel with line wrapping off. On order `48213`, show
`2026-11-20` and `within_return_window: true`. Show the saved response
with `{checked_order}` filled in. After confirmation, the simulated return
reference is `BR-48213`. On order `48001`, show `2026-10-16`,
`within_return_window: false`, and the simulated staff review. For the
correction, use `48212` first and then `48213`.

These are Mantle skill tools. We have no evidence they appear in the Studio
Custom Action picker. Use the Mantle Inspector for the tool names and keep
the picker out of this overlay sequence. [Mantle tools](https://rasa.com/docs/mantle/concepts/tools.md) · [Studio actions](https://rasa.com/docs/studio/build/actions/introduction)
