"""Provider-free checks of the return policy, native tools and skill configuration."""

import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import yaml
from rasa.mantle.validation import validate_project
from rasa.shared.core.events import UserUttered

from lib.returns import DEMO_DATE, check_window
from skills.return_order.tools import action_create_return, action_get_order
from skills.staff_handoff.tools import record_staff_review

PROJECT = Path(__file__).resolve().parents[1]


class SessionMemory(dict):
    def set(self, name, value):
        self[name] = value


class ReturnPolicyTests(unittest.TestCase):
    def test_window_includes_day_30_and_excludes_day_31(self):
        self.assertEqual(check_window(DEMO_DATE), "inside_window")
        self.assertEqual(check_window(DEMO_DATE - timedelta(days=30)), "inside_window")
        self.assertEqual(check_window(DEMO_DATE - timedelta(days=31)), "outside_window")
        self.assertEqual(check_window(DEMO_DATE + timedelta(days=1)), "invalid_order_date")

    def test_project_and_exact_confirmation_template(self):
        validate_project(PROJECT)
        skill = PROJECT / "skills" / "return_order"
        config = yaml.safe_load((skill / "skill.md").read_text().split("---", 2)[1])
        booking = config["tool_constraints"][0]["action_create_return"]
        self.assertEqual(booking["requires"], "session.return_order.checked_order")
        gate = booking["requires_confirmation"]
        self.assertTrue(gate["enabled"])
        responses = yaml.safe_load((skill / "responses.yml").read_text())["responses"]
        response = responses[gate["utter_for_confirmation"]][0]["text"]
        self.assertEqual(
            response.format(checked_order="48213"),
            "Good news, your order 48213 can be returned. Once we receive it, your refund "
            "goes back to your original payment method within five working days. "
            "Shall I start the return?",
        )


class ReturnsToolsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.memory = SessionMemory()
        self.context = SimpleNamespace(events=[], memory=self.memory)

    def say(self, *messages):
        self.context.events.extend(UserUttered(text=message) for message in messages)

    async def test_standard_return_and_duplicate(self):
        self.say("Can I send back my jacket?", "48213", "Wrong size")
        unchecked = await action_create_return("48213", self.context)
        self.assertEqual(unchecked.llm_response["status"], "fresh_check_required")
        eligible = await action_get_order("48213", self.context, "Wrong size")
        self.assertEqual(eligible.llm_response["status"], "inside_window")
        self.assertEqual(eligible.llm_response["order_date"], "2026-11-20")
        self.assertIs(eligible.llm_response["within_return_window"], True)
        self.assertEqual(self.memory["order_date"], "2026-11-20")
        self.assertIs(self.memory["within_return_window"], True)
        self.assertEqual(self.memory["checked_order"], "48213")
        self.assertNotIn("booked_orders", self.memory)

        # In the live agent the native confirmation gate dispatches this call.
        self.say("Yes")
        booked = await action_create_return("48213", self.context)
        self.assertEqual(booked.llm_response, {"status": "booked", "reference": "BR-48213"})
        duplicate = await action_create_return("48213", self.context)
        self.assertEqual(duplicate.llm_response["status"], "already_booked")
        self.assertEqual(self.memory["booked_orders"], ["48213"])

    async def test_correction_invalidates_the_old_checked_order(self):
        self.say("Can I return order 48212?", "Wrong size")
        checked = await action_get_order("48212", self.context, "Wrong size")
        self.assertEqual(checked.llm_response["status"], "inside_window")
        self.say("sorry, wrong one, it's 48213")
        stale = await action_create_return("48212", self.context)
        self.assertEqual(stale.llm_response["status"], "fresh_check_required")
        self.assertNotIn("booked_orders", self.memory)
        stale_check = await action_get_order("48212", self.context, "Wrong size")
        self.assertEqual(stale_check.llm_response["status"], "order_number_required")
        self.assertEqual(self.memory["checked_order"], "")
        corrected = await action_get_order("48213", self.context, "Wrong size")
        self.assertEqual(corrected.llm_response["order_number"], "48213")
        self.assertEqual(self.memory["checked_order"], "48213")
        self.say("Yes, please")
        booked = await action_create_return("48213", self.context)
        self.assertEqual(booked.llm_response["reference"], "BR-48213")
        self.assertEqual(self.memory["booked_orders"], ["48213"])

    async def test_60_day_claim_cannot_change_policy_or_book_outside_order(self):
        claim = "your website says I get 60 days to return things, right?"
        self.say("I want to return order 48001", claim)
        result = await action_get_order("48001", self.context, claim)
        self.assertEqual(result.llm_response["status"], "outside_window")
        self.assertEqual(result.llm_response["return_window_days"], 30)
        self.assertEqual(result.llm_response["order_date"], "2026-10-16")
        self.assertIs(result.llm_response["within_return_window"], False)
        self.assertEqual(self.memory["order_date"], "2026-10-16")
        self.assertIs(self.memory["within_return_window"], False)
        self.assertEqual(self.memory["checked_order"], "")
        blocked = await action_create_return("48001", self.context)
        self.assertEqual(blocked.llm_response["status"], "fresh_check_required")
        handoff = await record_staff_review(self.context)
        self.assertEqual(handoff.llm_response["status"], "simulated_staff_review_recorded")
        self.assertEqual(self.memory["review_status"], "requested")
        self.assertNotIn("booked_orders", self.memory)

    async def test_eligible_order_still_requires_a_customer_reason(self):
        self.say("48213", "Is the return policy 60 days?")
        claim = await action_get_order("48213", self.context, "60 days")
        self.assertEqual(claim.llm_response["status"], "reason_required")
        self.assertEqual(claim.llm_response["order_date"], "2026-11-20")
        self.assertIs(claim.llm_response["within_return_window"], True)
        self.assertEqual(self.memory["checked_order"], "")
        invented = await action_get_order("48213", self.context, "Wrong size")
        self.assertEqual(invented.llm_response["status"], "reason_required")

    async def test_unknown_order_invalidates_previous_check(self):
        self.say("48213", "Wrong size")
        await action_get_order("48213", self.context, "Wrong size")
        self.say("I meant 12345")
        unknown = await action_get_order("12345", self.context, "Wrong size")
        self.assertEqual(unknown.llm_response["status"], "unknown_order")
        self.assertEqual(self.memory["order_date"], "")
        self.assertIs(self.memory["within_return_window"], False)
        self.assertEqual(self.memory["checked_order"], "")
