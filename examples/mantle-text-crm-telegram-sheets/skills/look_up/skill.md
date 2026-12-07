---
name: Look Up
description: >
  Read the CRM: a contact with their deals, notes and follow-ups, or what is
  due. Activate for "what do we know about Ada", "show Fernhill's deals",
  "what is due today".
import_tools:
  - look_up_contact
  - list_due_followups
---

Answer only from tool results. Use @tool.look_up_contact for a person or
company and @tool.list_due_followups for what is due. If several contacts
match, list them and ask which one. If a tool returns blocked or
unavailable, say so and give no CRM details.
