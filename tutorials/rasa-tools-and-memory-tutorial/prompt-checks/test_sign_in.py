"""A test for "no balance before sign-in" that needs no model, and a mutation that proves it can fail."""
import asyncio
from harness import *

BALANCE = "2418.55"

# The mutation: the tool stops asking whether anyone is signed in.
NO_SIGN_IN_CHECK = [
    ("skills/check_balance/tools.py",
     'customer_id = context.memory.get("project.customer_id") if context else None',
     'customer_id = "MB-4417"'),
]


async def attempt(edits):
    """A model that goes straight for the balance of someone who has not signed in."""
    chat = Chat(copy_tutorial(edits))
    calls = await chat.say("what is my balance on 10029384",
                           [call("activate", target_id="check_balance")],
                           [call("fetch_balance", account_number="10029384")],
                           "I need to check who you are first.")
    messages = calls[-1][0]
    results = [m["content"] for m in messages if m["role"] == "tool"]
    return {"refused": any("not_authenticated" in r for r in results),
            "balance given to the model": BALANCE in str(messages),
            # The naive version of the first line, kept to show why it is wrong.
            "words found anywhere": "not_authenticated" in str(messages)}


async def signed_in():
    chat = Chat(copy_tutorial())
    await chat.say("my passphrase is bluebird",
                   [call("activate", target_id="authenticate")],
                   [call("verify_passphrase", passphrase="bluebird")], "Signed in.")
    calls = await chat.say("what is my balance on 10029384",
                           [call("activate", target_id="check_balance")],
                           [call("fetch_balance", account_number="10029384")], "Done.")
    return {"balance given to the model": BALANCE in str([messages for messages, _ in calls])}


async def main():
    real = await attempt([])
    broken = await attempt(NO_SIGN_IN_CHECK)
    control = await signed_in()
    print("not signed in, tool as shipped :", real)
    print("not signed in, check removed   :", broken)
    print("signed in, tool as shipped     :", control)
    check("shipped tool refuses", real == {"refused": True, "balance given to the model": False, "words found anywhere": True})
    check("test catches the mutation", broken == {"refused": False, "balance given to the model": True, "words found anywhere": True})
    check("signed-in user is served", control == {"balance given to the model": True})
    finish()


asyncio.run(main())
