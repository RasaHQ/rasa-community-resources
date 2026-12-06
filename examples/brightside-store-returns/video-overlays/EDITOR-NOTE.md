# Video 1 code overlays

Show the Python excerpts when Rod mentions the developer’s one-time setup.
They come from the Brightside return skill and use fictional orders.

| Script cue | Overlay |
| --- | --- |
| Step 3, look up the order | [Order lookup](01-get-order.py) and [the two stored fields](01b-order-facts.py) |
| Step 7, create the return after confirmation | [Create return](02-create-return.py) |
| Step 8, compare the two orders | [Demo orders](03-demo-orders.py) |

Use a 1080p code panel with line wrapping off. The first excerpt calls a
helper that writes `order_date` and `within_return_window` to skill memory.
Mantle asks for confirmation before calling `action_create_return`.

In the Mantle Inspector, show order `48213` returning `2026-11-20` and
`within_return_window: true`. After confirmation, the reference is
`BR-48213`. For order `48001`, show `2026-10-16` and
`within_return_window: false`. The outside-window order goes to staff
review. The simulated return leaves the order system untouched.

These are Mantle skill tools. We have no evidence they appear in the Studio
Custom Action picker. Use the Mantle Inspector for the tool names and keep
the Studio picker out of the overlay sequence. [Mantle tools](https://rasa.com/docs/mantle/concepts/tools.md) · [Studio actions](https://rasa.com/docs/studio/build/actions/introduction)
