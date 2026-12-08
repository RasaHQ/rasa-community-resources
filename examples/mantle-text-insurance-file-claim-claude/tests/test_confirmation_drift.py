"""A photo sent with the "yes" changes the report, so the customer must be asked again."""
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PROJECT), str(PROJECT / "tests")]
from lib import claims as hc  # noqa: E402
from test_guard import question_for  # noqa: E402


class ConfirmationDriftTests(unittest.TestCase):
    def answer_the_read_back(self, *answer):
        """Draft without the photo, read it back, then submit after the customer's answer."""
        data = hc.load_data()
        data["uploads"]["bumper-1.jpg"]["states"] = ["received"]
        service = hc.ClaimsIntake(data)
        first = hc.UserMessage("I had a collision.", ("bodyshop-estimate.pdf",))
        _, draft = hc.start_claim_draft(service, hc.SESSION_CUSTOMER_ID, "drift", hc.Conversation((first,)),
                                        "HC-AU-778210", "collision", "2026-09-26", "A collision damaged my bumper")
        memory = hc.memory_values(service, draft)
        self.assertEqual(memory["claim_ready_to_submit"], "yes")
        question = question_for(service, draft)
        self.assertIn("not provided", question)
        talk = hc.Conversation((first, hc.UserMessage(*answer)), question, True)
        result = hc.submit_claim_report(service, hc.SESSION_CUSTOMER_ID, memory, talk, draft.draft_id)
        return (result["status"], result["reason"]), len(service.submissions)

    def test_photo_sent_with_the_yes_asks_again(self):
        outcome = self.answer_the_read_back("Yes. And here is the photo.", ("bumper-1.jpg",))

        self.assertEqual(outcome, (("blocked", "unconfirmed_report"), 0))

    def test_yes_without_a_photo_is_submitted(self):
        # Control: the same setup gets past the guard. This policy's fixture loses the acknowledgment.
        outcome = self.answer_the_read_back("Yes.")

        self.assertEqual(outcome, (("pending", "submission_not_acknowledged"), 1))


if __name__ == "__main__":
    unittest.main()
