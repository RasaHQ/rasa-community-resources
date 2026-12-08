"""Rasa's Telegram channel, with the allowlist applied before the agent.

The tools already refuse other chats. This also stops their messages reaching
the model, so a stranger who finds the bot cannot run up your model bill.
"""

from __future__ import annotations

# TelegramOutput is not used by name here, but keep the import. Rasa picks the
# reply class by looking for ``TelegramOutput`` in the module that defines the
# input class; without it, replies use the published base class instead of the
# ``rasa.core`` compatibility subclass.
from rasa.core.channels.telegram import TelegramInput, TelegramOutput  # noqa: F401

from lib import access


class AllowlistedTelegramInput(TelegramInput):
    def blueprint(self, on_new_message):
        async def only_allowed(message):
            if message.sender_id in access.allowed_chat_ids():
                await on_new_message(message)

        return super().blueprint(only_allowed)
