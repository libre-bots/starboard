from __future__ import annotations

from unittest.mock import create_autospec

import grpc
import hikari
import lightbulb
from librebots.kit import HubRequestError
from settings_bot import GUILD, Screen, SettingsBot


class RefusedElsewhere(lightbulb.SlashCommand, name="elsewhere", description="Fails with a refused setting"):
    @lightbulb.invoke
    async def refuse(self, ctx: lightbulb.Context) -> None:
        raise HubRequestError("refused", code=grpc.StatusCode.INVALID_ARGUMENT, reason="REASON_INVALID_SETTING")


async def test_a_refused_setting_outside_settings_is_left_to_kit(bot: SettingsBot) -> None:
    await bot.client.load_extensions("librebots.kit.ext.errors")
    bot.client.register(RefusedElsewhere)
    await bot.client.sync_application_commands()
    interaction = create_autospec(hikari.CommandInteraction, instance=True)
    interaction.command_name = "elsewhere"
    interaction.command_type = hikari.CommandType.SLASH
    interaction.options = []
    interaction.registered_guild_id = None
    interaction.guild_id = GUILD
    interaction.locale = hikari.Locale.EN_US

    await bot.client.handle_interaction_create(interaction)

    answer = interaction.create_initial_response.await_args
    assert answer is not None
    assert Screen(answer.kwargs["components"]).texts[0] == "### Something went wrong"
