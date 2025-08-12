"""
Discord bot migrated to slash commands (discord.app_commands)
"""
from __future__ import annotations
import discord
from discord import app_commands
import logging
import os
from typing import Optional

from http_client import start_session, close_session, get_session
from logging_config import setup_logging

logger = logging.getLogger(__name__)

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = int(os.getenv("DISCORD_GUILD_ID")) if os.getenv("DISCORD_GUILD_ID") else None
ADMIN_ROLE = os.getenv("DISCORD_ADMIN_ROLE", "PokemonAdmin")
OWNER_ID = int(os.getenv("DISCORD_OWNER_ID")) if os.getenv("DISCORD_OWNER_ID") else None

intents = discord.Intents.default()
intents.message_content = True

class RestockBot(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.ready_event = False

    async def setup_hook(self) -> None:
        # sync commands to guild if specified for faster registration during development
        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            await self.tree.sync(guild=guild)
            logger.info("Synced app commands to guild %s", GUILD_ID)
        else:
            await self.tree.sync()
            logger.info("Synced global app commands")

    async def on_ready(self) -> None:
        logger.info("Bot connected as %s", self.user)
        if not self.ready_event:
            self.ready_event = True

bot = RestockBot()

def is_admin(interaction: discord.Interaction) -> bool:
    if OWNER_ID and interaction.user.id == OWNER_ID:
        return True
    if interaction.user.guild is None:
        return False
    roles = [r.name for r in interaction.user.roles]
    return ADMIN_ROLE in roles

# Public commands
@bot.tree.command(name="status", description="Show bot status")
async def status(interaction: discord.Interaction) -> None:
    await interaction.response.send_message("Bot is running ✅", ephemeral=True)

@bot.tree.command(name="products", description="List monitored products")
async def products(interaction: discord.Interaction) -> None:
    # This should call into monitor/store list; placeholder:
    await interaction.response.send_message("Products: (use /list to view)", ephemeral=True)

# Admin commands
@bot.tree.command(name="shutdown", description="Shutdown the bot (admin only)")
async def shutdown(interaction: discord.Interaction) -> None:
    if not is_admin(interaction):
        await interaction.response.send_message("You are not authorized to run this command.", ephemeral=True)
        return
    await interaction.response.send_message("Shutting down...", ephemeral=True)
    await bot.close()

@bot.tree.command(name="sync", description="Sync commands to guild (admin only)")
async def sync(interaction: discord.Interaction) -> None:
    if not is_admin(interaction):
        await interaction.response.send_message("You are not authorized to run this command.", ephemeral=True)
        return
    if GUILD_ID:
        guild = discord.Object(id=GUILD_ID)
        await bot.tree.sync(guild=guild)
    else:
        await bot.tree.sync()
    await interaction.response.send_message("Commands synced.", ephemeral=True)

async def run_bot() -> None:
    setup_logging()
    await start_session()
    try:
        await bot.start(DISCORD_TOKEN)
    finally:
        await close_session()
