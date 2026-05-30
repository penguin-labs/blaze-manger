import discord
from discord.ext import commands
from collections import defaultdict
from dotenv import load_dotenv
import os
load_dotenv()
# --- Bot Setup ---
intents = discord.Intents.default()
intents.members = True
intents.moderation = True
intents.message_content = True  # Required for AutoMod

bot = commands.Bot(command_prefix="-", intents=intents)

# Store violation counts per user per server
# Structure: {guild_id: {user_id: violation_count}}
violation_tracker = defaultdict(lambda: defaultdict(int))

quarantine_role_id = None
QUARANTINE_THRESHOLD = 5  # Number of violations before quarantine

# --- Command: Set Quarantine Role ---
@bot.command(name="qrole")
@commands.has_permissions(administrator=True)
async def set_quarantine_role(ctx, role: discord.Role):
    """Admin only: Set the role to assign after 5 AutoMod violations"""
    global quarantine_role_id
    quarantine_role_id = role.id
    await ctx.send(f"✅ Quarantine role set to **{role.name}**")
    await ctx.send(f"⚠️ Users will be quarantined after **{QUARANTINE_THRESHOLD}** AutoMod violations")

# --- Command: Check user's violation count ---
@bot.command(name="violations")
@commands.has_permissions(administrator=True)
async def check_violations(ctx, member: discord.Member):
    """Check how many AutoMod violations a user has"""
    count = violation_tracker[ctx.guild.id].get(member.id, 0)
    remaining = QUARANTINE_THRESHOLD - count
    await ctx.send(f"📊 **{member.display_name}** has **{count}** AutoMod violation(s).")
    if remaining > 0:
        await ctx.send(f"⚠️ {remaining} more violation(s) until quarantine.")
    else:
        await ctx.send(f"🔨 User has already been quarantined!")

# --- Command: Reset a user's violations ---
@bot.command(name="resetviolations")
@commands.has_permissions(administrator=True)
async def reset_violations(ctx, member: discord.Member):
    """Reset a user's violation counter"""
    if member.id in violation_tracker[ctx.guild.id]:
        del violation_tracker[ctx.guild.id][member.id]
        await ctx.send(f"✅ Reset violation count for **{member.display_name}**")
    else:
        await ctx.send(f"ℹ️ **{member.display_name}** has no recorded violations")

# --- Command: Change threshold (optional) ---
@bot.command(name="setthreshold")
@commands.has_permissions(administrator=True)
async def set_threshold(ctx, number: int):
    """Change how many violations trigger quarantine (default: 5)"""
    global QUARANTINE_THRESHOLD
    if number < 1:
        await ctx.send("❌ Threshold must be at least 1")
        return
    QUARANTINE_THRESHOLD = number
    await ctx.send(f"✅ Quarantine threshold set to **{number}** violation(s)")

# --- Core Feature: Track AutoMod Violations ---
@bot.event
async def on_automod_action(execution: discord.AutoModAction):
    """Fires every time AutoMod blocks a user's message"""
    global quarantine_role_id, QUARANTINE_THRESHOLD
    
    if quarantine_role_id is None:
        print("⚠️ Quarantine role not set. Use -qrole @role")
        return
    
    guild = execution.guild
    user = execution.user
    
    if not guild or not user:
        return
    
    # Don't track violations for bots or admins
    if user.bot:
        return
    
    # Check if user already has quarantine role
    quarantine_role = guild.get_role(quarantine_role_id)
    if quarantine_role and quarantine_role in user.roles:
        # Already quarantined, ignore further violations
        return
    
    # Increment violation count
    violation_tracker[guild.id][user.id] += 1
    current_count = violation_tracker[guild.id][user.id]
    
    print(f"⚠️ {user.name} triggered AutoMod. Violation {current_count}/{QUARANTINE_THRESHOLD}")
    
    # Optional: Send warning to a log channel
    log_channel = discord.utils.get(guild.text_channels, name="mod-logs")
    
    # Check if user has reached threshold
    if current_count >= QUARANTINE_THRESHOLD:
        # Apply quarantine role
        if quarantine_role:
            try:
                await user.add_roles(quarantine_role, reason=f"AutoMod: {QUARANTINE_THRESHOLD} violations")
                
                # Send quarantine notification
                await guild.system_channel.send(
                    f"🔨 **{user.mention}** has been quarantined for triggering AutoMod "
                    f"{QUARANTINE_THRESHOLD} times."
                )
                
                if log_channel:
                    await log_channel.send(
                        f"🔨 **QUARANTINE** | {user.mention} ({user.id})\n"
                        f"Violations: {current_count}\n"
                        f"Last triggered rule: {execution.rule.name}\n"
                        f"Offending content: {execution.triggering_content[:100] if execution.triggering_content else 'Unknown'}"
                    )
                
                print(f"🔨 QUARANTINED {user.name} in {guild.name}")
                
                # Optional: Also timeout the user
                await user.timeout(discord.utils.utcnow() + datetime.timedelta(minutes=30))
                
            except discord.Forbidden:
                print(f"❌ Missing permissions to assign {quarantine_role.name} to {user}")
                if log_channel:
                    await log_channel.send(f"❌ Failed to quarantine {user.mention} - Missing permissions")
        else:
            print(f"⚠️ Quarantine role ID {quarantine_role_id} not found!")
    
    elif current_count == QUARANTINE_THRESHOLD - 1:
        # Send warning on 4th violation
        try:
            await user.send(f"⚠️ **Warning:** You have triggered AutoMod {current_count} times. "
                           f"One more violation will result in quarantine.")
        except discord.Forbidden:
            pass  # User has DMs disabled
        
        if log_channel:
            await log_channel.send(f"⚠️ **WARNING** | {user.mention} has {current_count} violations. "
                                   f"Next violation = quarantine.")

# --- Optional: Clear violations after a period (time-based decay) ---
# Uncomment if you want violations to expire after 7 days
# from datetime import datetime, timedelta
# violation_timestamp = defaultdict(lambda: defaultdict(datetime))
# 
# @tasks.loop(hours=24)
# async def clear_old_violations():
#     now = datetime.utcnow()
#     for guild_id in list(violation_tracker.keys()):
#         for user_id in list(violation_tracker[guild_id].keys()):
#             if now - violation_timestamp[guild_id][user_id] > timedelta(days=7):
#                 del violation_tracker[guild_id][user_id]
#                 print(f"Cleared old violations for user {user_id}")

# --- Run Bot ---
if __name__ == "__main__":
    TOKEN = os.getenv("TOKEN")
    if TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("⚠️ Please paste your bot token in the script!")
    else:
        bot.run(TOKEN)
