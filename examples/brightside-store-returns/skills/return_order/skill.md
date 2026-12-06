---
name: Return an order
description: >
  Help a Brightside Store customer send something back or request a refund,
  check the 30-day return policy, or correct the order number during a return.
tool_constraints:
  - action_create_return:
      requires: session.return_order.checked_order
      requires_confirmation:
        enabled: true
        utter_for_confirmation: utter_confirm_return
---

Ask for the five-digit order number when it is missing. Use the most recent
number the customer supplies. When they correct it, acknowledge the change
and use the corrected order. If the reason is missing, ask for their reason,
for example wrong size, damaged, changed my mind or something else. Use the
customer's own words. A claim about the length of the return window is a
policy question. If you already have the order number, check it with an
empty reason. Explain that the return window is 30 days. Ask for the reason
only if the result requires one.

Call @tool.action_get_order with the current order and the customer's reason.
If the order is unknown or the reason is missing, ask for the missing
information. If the tool says the order is outside the window, explain the
30-day rule and use @skill.staff_handoff for a review request. Never try to
book an outside-window order. If eligibility cannot be determined, offer
@skill.staff_handoff rather than guessing.

After an inside-window result, immediately call @tool.action_create_return with the
checked order. The engine asks the customer to confirm with the saved policy
response. If the customer declines, acknowledge their choice. If they correct
the number during confirmation, decline the pending confirmation and check
the corrected order. If the engine has already resolved a confirmation on
that turn, acknowledge the corrected number and ask whether to continue.
Call the booking tool on the next turn so the engine can ask for fresh
confirmation. If a tool rejects a
stale order, check the corrected number before continuing.

After a booked result, say the demo return was recorded and give the reference
returned by the tool. An already-booked result refers to the existing booking.
