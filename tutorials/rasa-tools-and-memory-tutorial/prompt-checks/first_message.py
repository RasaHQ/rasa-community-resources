"""What does the agent send the model when the user only says "hi"?"""
import asyncio, re
from harness import *


async def main():
    chat = Chat(copy_tutorial())
    messages, tools = (await chat.say("hi", "Hello."))[0]
    system, user = messages[0]["content"], messages[-1]["content"]

    parts = re.split(r"(?m)^(?=## )", system)
    sections = [("(persona)", parts[0])] + [(p.splitlines()[0][3:], p) for p in parts[1:]]
    print("system prompt, by section")
    for name, text in sections:
        print(f"  {tokens(text):5}  {name}")
    print(f"  {tokens(system):5}  whole system prompt")
    print("tool definitions")
    for tool in tools:
        print(f"  {tokens(tool):5}  {tool['function']['name']}")
    print(f"  {tokens(tools):5}  all tool definitions")
    total = tokens(system) + tokens(tools) + tokens(user)
    yours = tokens(sections[0][1]) + sum(tokens(t) for n, t in sections if n == "Rules")
    skills = system[system.index("- authenticate:"):]
    print(f"user message: {tokens(user)}")
    print(f"total: {total}")
    print(f"persona and rules you wrote: {yours}")
    print(f"skill list built from your skill files: {tokens(skills)}")

    check("three built-in tools are offered", [t["function"]["name"] for t in tools] == ["activate", "cannot_help", "listen"])
    check("the user message is one token", tokens(user) == 1)
    check("all three skills are listed", all(f"- {s}:" in system for s in ("authenticate", "check_balance", "transfer_money")))
    check("total is near 1,500 tokens", 1400 < total < 1650)
    finish()


asyncio.run(main())
