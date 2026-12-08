"""A file whose state changes between the read-back and the yes must not be submitted."""
import re
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
from lib import claims as hc  # noqa: E402


class ConfirmationDriftTests(unittest.TestCase):
    def test_scan_finishing_after_the_read_back_asks_again(self):
        data = hc.load_data()
        data["uploads"]["bumper-1.jpg"]["states"] = ["processing", "received"]
        service = hc.ClaimsIntake(data)
        user = hc.UserMessage("I had a collision.", ("bumper-1.jpg", "bodyshop-estimate.pdf"))
        _, draft = hc.start_claim_draft(service, hc.SESSION_CUSTOMER_ID, "drift", hc.Conversation((user,)),
                                        "HC-AU-778210", "collision", "2026-09-26", "A collision damaged my bumper")
        memory = hc.memory_values(service, draft)
        text = (PROJECT / "skills/file_claim/responses.yml").read_text().split("- text: >", 1)[1]
        question = re.sub(r"\{(\w+)\}", lambda m: memory[m[1]], " ".join(text.split()))
        self.assertIn("still scanning", question)
        talk = hc.Conversation((user, hc.UserMessage("Yes.")), question, True)

        result = hc.submit_claim_report(service, hc.SESSION_CUSTOMER_ID, memory, talk, draft.draft_id)

        self.assertEqual((result["status"], result["reason"]), ("blocked", "unconfirmed_report"))
        self.assertEqual(len(service.submissions), 0)


if __name__ == "__main__":
    unittest.main()
