---
name: Update CRM
description: >
  Add or change a contact, deal, note or follow-up reminder. Activate for
  "add Ada from Fernhill", "move the pilot to proposal", "note that she
  prefers mornings", "remind me on Friday to send the quote", "that
  follow-up is done".
import_tools:
  - look_up_contact
  - list_due_followups
tool_constraints:
  - save_change:
      requires: session.update_crm.draft_id
      requires_confirmation:
        enabled: true
        utter_for_confirmation: utter_confirm_change
        utter_on_user_denial: utter_change_not_saved
---

Make one change at a time.

1. For anything that belongs to a contact, call @tool.look_up_contact first
   and use the ids it returns. If it returns ambiguous, list the candidates
   and ask which one. Never choose for the user. When the user means a
   follow-up without naming the contact, @tool.list_due_followups returns
   the due ones with their ids.
2. Call the matching prepare tool: @tool.prepare_contact,
   @tool.prepare_deal, @tool.prepare_note or @tool.prepare_followup. Work
   out a date such as Friday from the today value that look_up_contact
   returns (UTC). The confirmation shows the date you chose.
3. When it returns drafted, call @tool.save_change with the draft_id straight
   away. The engine shows the change and asks the user to confirm. If they
   want something different, decline and prepare again.
4. Say a change is saved only when save_change returns saved. Otherwise say
   what the reason was and that nothing is confirmed as saved.
