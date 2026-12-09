"""How much does each model call send while one balance question is answered?"""
import asyncio
from harness import *

# One tool returns the name too, so the skill no longer needs a second lookup.
ONE_LOOKUP = [
    ("skills/check_balance/tools.py", '"currency": "GBP"}', '"currency": "GBP", "name": customer["name"]}'),
    ("skills/check_balance/skill.md", "import_tools:\n  - get_customer_info\n", ""),
    ("skills/check_balance/skill.md",
     "When it succeeds, call `get_customer_info` so you can greet them by name. That\n"
     "tool is shared with other skills, so it is imported above rather than living in\n"
     "this skill's folder.\n",
     "When it succeeds, greet them by the returned name.\n"),
]


def size(sent):
    messages, tools = sent
    return tokens(messages) + tokens(tools)


async def run(label, edits, balance_replies):
    chat = Chat(copy_tutorial(edits))
    await chat.say("hi", "Hello.")
    await chat.say("my passphrase is bluebird",
                   [call("activate", target_id="authenticate")],
                   [call("verify_passphrase", passphrase="bluebird")], "Signed in, Dana.")
    calls = await chat.say("what is my balance on 10029384", *balance_replies())
    print(f"== {label}")
    for i, sent in enumerate(calls, 1):
        print(f"   model call {i}: {size(sent)} tokens")
    total = sum(map(size, calls))
    print(f"   calls: {len(calls)} | tokens sent for this one question: {total}")
    check(label + ": balance reached the model", "2418.55" in str(calls[-1][0]))
    check(label + ": name reached the model", "Dana Okafor" in str(calls[-1][0]))
    return len(calls), total


def two_lookups():
    return ([call("activate", target_id="check_balance")],
            [call("fetch_balance", account_number="10029384")],
            [call("get_customer_info")], "Dana, your balance is 2,418.55 GBP.")


def both_at_once():
    return ([call("activate", target_id="check_balance")],
            [call("fetch_balance", account_number="10029384"), call("get_customer_info")],
            "Dana, your balance is 2,418.55 GBP.")


def one_lookup():
    return ([call("activate", target_id="check_balance")],
            [call("fetch_balance", account_number="10029384")],
            "Dana, your balance is 2,418.55 GBP.")


async def main():
    before = await run("two lookups, one after the other", [], two_lookups)
    together = await run("two lookups asked for together", [], both_at_once)
    merged = await run("one tool returns the name too", ONE_LOOKUP, one_lookup)
    print()
    for label, after in [("asking together", together), ("merging the tools", merged)]:
        saved = before[1] - after[1]
        print(f"{label}: saves {before[0] - after[0]} call, {saved} tokens ({round(100 * saved / before[1])} percent)")
        check(label + " saves one call", before[0] - after[0] == 1)
    share = round(100 * (before[1] - together[1]) / (before[1] - merged[1]))
    print(f"asking together gets {share} percent of the merge saving")
    check("asking together gets at least 85 percent of the merge saving", share >= 85)
    finish()


asyncio.run(main())
