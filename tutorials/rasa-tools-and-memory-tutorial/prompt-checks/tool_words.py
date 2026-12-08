"""Which words written in a Python tool reach the model?"""
import asyncio, json
from harness import *

TOOLS = "skills/check_balance/tools.py"
MARKED = [
    (TOOLS, '@tool(description="Return the balance of one of the signed-in customer\'s accounts.")',
     '@tool(description="MARK-DECORATOR Return the balance of an account.")'),
    (TOOLS, '"""Look up a single account balance.\n',
     '"""MARK-SUMMARY look up a balance.\n\n    MARK-BODY use the eight digit number.\n'),
    (TOOLS, "account_number: The account number to read.\n", "account_number: MARK-ARGS eight digits.\n"),
    (TOOLS, "    customer_id = context.memory", "    # MARK-COMMENT\n    customer_id = context.memory"),
]
PLACES = [("@tool(description=...)", "MARK-DECORATOR"), ("docstring first line", "MARK-SUMMARY"),
          ("docstring body", "MARK-BODY"), ("docstring Args line", "MARK-ARGS"), ("code comment", "MARK-COMMENT")]


async def main():
    chat = Chat(copy_tutorial(MARKED))
    calls = await chat.say("what is my balance", [call("activate", target_id="check_balance")], "Which account?")
    messages, tools = calls[-1]
    sent = json.dumps([messages, tools])
    print("text written in the tool       reaches the model")
    for place, mark in PLACES:
        print(f"{place:30} {'yes' if mark in sent else 'no'}")
        check(place, (mark in sent) == (mark == "MARK-DECORATOR"))
    schema = next(t["function"] for t in tools if t["function"]["name"] == "fetch_balance")
    print("\nwhat the model is told about fetch_balance:")
    print(json.dumps(schema, indent=2))
    check("the parameter has a type and no description",
          schema["parameters"]["properties"]["account_number"] == {"type": "string"})
    finish()


asyncio.run(main())
