"""A photo sent with the "yes" changes the report, so the customer must be asked again."""
import re
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from lib import claims as hc  # noqa: E402


class ConfirmationDriftTests(unittest.TestCase):
    def test_photo_sent_with_the_yes_asks_again(self):
        data = hc.load_data()
        data["uploads"]["bumper-1.jpg"]["states"] = ["received"]
        service = hc.ClaimsIntake(data)
        first = hc.UserMessage("I had a collision.", ("bodyshop-estimate.pdf",))
        _, draft = hc.start_claim_draft(service, hc.SESSION_CUSTOMER_ID, "drift", hc.Conversation((first,)),
                                        "HC-AU-778210", "collision", "2026-09-26", "A collision damaged my bumper")
        memory = hc.memory_values(service, draft)
        self.assertEqual(memory["claim_ready_to_submit"], "yes")
        # fill the example's read-back wording with the draft's memory values
        text = (PROJECT / "skills/file_claim/responses.yml").read_text().split("- text: >", 1)[1]
        question = re.sub(r"\{(\w+)\}", lambda m: memory[m[1]], " ".join(text.split()))
        self.assertIn("not provided", question)
        answer = hc.UserMessage("Yes. And here is the photo.", ("bumper-1.jpg",))
        talk = hc.Conversation((first, answer), question, True)

        result = hc.submit_claim_report(service, hc.SESSION_CUSTOMER_ID, memory, talk, draft.draft_id)

        self.assertEqual((result["status"], result["reason"]), ("blocked", "unconfirmed_report"))
        self.assertEqual(len(service.submissions), 0)


if __name__ == "__main__":
    unittest.main()
