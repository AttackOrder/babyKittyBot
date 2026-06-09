import discord
from discord import app_commands
from discord.ext import commands
import aiohttp
import time
import datetime
from zoneinfo import ZoneInfo
import urllib.parse

RIOT_API_KEY = ""
DISCORD_BOT_TOKEN = ""

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)


def get_next_friday_deadline() -> int:
    now = datetime.datetime.now(ZoneInfo("America/New_York"))
    days_ahead = 4 - now.weekday()
    
    if days_ahead < 0 or (days_ahead == 0 and now.hour >= 20):
        days_ahead += 7
        
    next_friday = now + datetime.timedelta(days=days_ahead)
    next_friday_8pm = next_friday.replace(hour=20, minute=0, second=0, microsecond=0)
    
    return int(next_friday_8pm.timestamp())

async def get_ranked_solo_queue_data(riot_id: str, tagline: str):
    headers = {"X-Riot-Token": RIOT_API_KEY}
    
    safe_riot_id = urllib.parse.quote(riot_id)
    safe_tagline = urllib.parse.quote(tagline.strip("#"))
    
    async with aiohttp.ClientSession() as session:
        account_url = f"https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{safe_riot_id}/{safe_tagline}"
        async with session.get(account_url, headers=headers) as response:
            if response.status == 404:
                return "not_found", None
            if response.status != 200:
                return "error", None
            account_data = await response.json()
            puuid = account_data.get("puuid")

        if not puuid:
            return "not_found", None

        league_url = f"https://na1.api.riotgames.com/lol/league/v4/entries/by-puuid/{puuid}"
        async with session.get(league_url, headers=headers) as league_response:
            if league_response.status != 200:
                return "error", None
            league_data = await league_response.json()
            
            total_games = 0
            for entry in league_data:
                if entry.get("queueType") == "RANKED_SOLO_5x5":
                    total_games = entry.get("wins", 0) + entry.get("losses", 0)
                    break
                    
        required_games = 3 if total_games >= 200 else 7

        current_time = int(time.time())
        start_time = current_time - 1209600 

        match_url = f"https://americas.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids?startTime={start_time}&queue=420&start=0&count=100"
        async with session.get(match_url, headers=headers) as match_response:
            if match_response.status != 200:
                return "error", None
            matches = await match_response.json()
            recent_games = len(matches)
            
            return recent_games, required_games

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"Logged in as {bot.user}")

@bot.tree.command(name="check", description="Check if a player has met their required games before the deadline.")
@app_commands.describe(riot_id="The player's Riot ID", hashtag="The player's tagline after hashtag")
async def check_ranked_solo_queue(interaction: discord.Interaction, riot_id: str, hashtag: str):
    await interaction.response.defer()
    
    result, required_games = await get_ranked_solo_queue_data(riot_id, hashtag)
    clean_hashtag = hashtag.strip('#')
    
    if result == "not_found":
        await interaction.followup.send(f"Could not find player {riot_id}#{clean_hashtag}.")
        return
    elif result == "error":
        await interaction.followup.send(f"An API error occurred.")
        return
        
    game_count = result
    deadline_timestamp = get_next_friday_deadline()

    if game_count >= required_games:
        await interaction.followup.send(f"{riot_id}#{clean_hashtag} is fine. {game_count} games played before <t:{deadline_timestamp}:F>.")
    else:
        games_needed = required_games - game_count
        await interaction.followup.send(f"{riot_id}#{clean_hashtag} has only played {game_count} of {required_games} games. Play {games_needed} more before <t:{deadline_timestamp}:F>.")

bot.run(DISCORD_BOT_TOKEN)
