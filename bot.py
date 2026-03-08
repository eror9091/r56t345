import discord
from discord.ext import commands
from discord import app_commands
import config
import asyncio
from datetime import datetime
from typing import Optional
import re
import os
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
intents.members = True

class Bot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix='!', intents=intents)
        
    async def setup_hook(self):
        await self.tree.sync()
        print(f"Слеш-команды синхронизированы")

bot = Bot()

# Словари для хранения данных
warnings = {}
temp_tickets = {}
ticket_counter = 0

# ID канала для тикетов
TICKET_CHANNEL_ID = 1480147869427302410

# Список запрещенных слов
BAD_WORDS = ['мат1', 'мат2', 'плохое_слово']

class TicketView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    
    @discord.ui.button(label="📝 Жалоба на игрока", style=discord.ButtonStyle.danger, custom_id="ticket_player")
    async def player_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = TicketModal("player", "Жалоба на игрока")
        await interaction.response.send_modal(modal)
    
    @discord.ui.button(label="👮 Жалоба на администрацию", style=discord.ButtonStyle.primary, custom_id="ticket_admin")
    async def admin_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = TicketModal("admin", "Жалоба на администрацию")
        await interaction.response.send_modal(modal)

class TicketModal(discord.ui.Modal):
    def __init__(self, ticket_type: str, title: str):
        super().__init__(title=title)
        self.ticket_type = ticket_type
        
        self.add_item(discord.ui.TextInput(
            label="Ваш Roblox никнейм",
            placeholder="Введите ваш Roblox никнейм",
            required=True,
            max_length=50
        ))
        
        if ticket_type == "player":
            self.add_item(discord.ui.TextInput(
                label="Roblox никнейм нарушителя",
                placeholder="Введите никнейм нарушителя",
                required=True,
                max_length=50
            ))
        else:
            self.add_item(discord.ui.TextInput(
                label="Администратор/модератор",
                placeholder="Введите никнейм администратора",
                required=True,
                max_length=50
            ))
        
        self.add_item(discord.ui.TextInput(
            label="Суть нарушения",
            placeholder="Опишите суть нарушения",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=500
        ))
        
        self.add_item(discord.ui.TextInput(
            label="Примерное время",
            placeholder="Укажите примерное время нарушения",
            required=True,
            max_length=100
        ))
        
        self.add_item(discord.ui.TextInput(
            label="Доказательства",
            placeholder="Ссылки на Youtube/Rutube или файлы .mp3",
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=500
        ))
    
    async def on_submit(self, interaction: discord.Interaction):
        global ticket_counter
        ticket_counter += 1
        
        # Сохраняем данные тикета
        ticket_data = {
            'id': ticket_counter,
            'author_id': interaction.user.id,
            'author_name': interaction.user.name,
            'type': self.ticket_type,
            'data': {},
            'status': 'open',
            'created_at': datetime.now()
        }
        
        # Заполняем данные из формы
        fields = [
            'roblox_nickname',
            'target_nickname' if self.ticket_type == 'player' else 'admin_nickname',
            'description',
            'time',
            'proofs'
        ]
        
        for i, field in enumerate(fields):
            ticket_data['data'][field] = self.children[i].value
        
        # Получаем канал для тикетов
        ticket_channel = bot.get_channel(TICKET_CHANNEL_ID)
        
        if ticket_channel:
            # Создаем embed с тикетом
            embed = discord.Embed(
                title=f"🎫 Тикет #{ticket_counter} | {'Жалоба на игрока' if self.ticket_type == 'player' else 'Жалоба на администрацию'}",
                color=0xff4444 if self.ticket_type == 'player' else 0x5865f2,
                timestamp=datetime.now()
            )
            
            embed.add_field(name="👤 Отправитель", value=f"{interaction.user.mention}\n{interaction.user.name}", inline=True)
            embed.add_field(name="📝 Статус", value="🟡 Ожидает рассмотрения", inline=True)
            embed.add_field(name="🎮 Roblox ник", value=ticket_data['data']['roblox_nickname'], inline=True)
            
            if self.ticket_type == 'player':
                embed.add_field(name="👤 Нарушитель", value=ticket_data['data']['target_nickname'], inline=True)
            else:
                embed.add_field(name="👮 Администратор", value=ticket_data['data']['admin_nickname'], inline=True)
            
            embed.add_field(name="📋 Суть нарушения", value=ticket_data['data']['description'], inline=False)
            embed.add_field(name="⏰ Время", value=ticket_data['data']['time'], inline=True)
            embed.add_field(name="📎 Доказательства", value=ticket_data['data']['proofs'][:100] + ("..." if len(ticket_data['data']['proofs']) > 100 else ""), inline=False)
            
            embed.set_footer(text=f"ID тикета: #{ticket_counter}")
            
            # Добавляем кнопки для администрации
            view = TicketActionView(ticket_counter, interaction.user.id)
            
            await ticket_channel.send(embed=embed, view=view)
            
            # Сохраняем тикет
            temp_tickets[ticket_counter] = ticket_data
            
            # Подтверждение пользователю
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="✅ Тикет отправлен",
                    description=f"Ваш тикет #{ticket_counter} успешно отправлен на рассмотрение",
                    color=0x00ff88
                ).add_field(name="Ожидайте", value="Администрация рассмотрит ваш тикет в ближайшее время"),
                ephemeral=True
            )
        else:
            await interaction.response.send_message("❌ Ошибка: Канал для тикетов не найден", ephemeral=True)

class TicketActionView(discord.ui.View):
    def __init__(self, ticket_id: int, user_id: int):
        super().__init__(timeout=None)
        self.ticket_id = ticket_id
        self.user_id = user_id
    
    @discord.ui.button(label="✅ Решить", style=discord.ButtonStyle.success, custom_id="ticket_solve")
    async def solve_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Проверяем права администратора
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ У вас нет прав для этого действия", ephemeral=True)
            return
        
        if self.ticket_id in temp_tickets:
            ticket = temp_tickets[self.ticket_id]
            ticket['status'] = 'solved'
            
            # Обновляем embed
            embed = interaction.message.embeds[0]
            embed.set_field_at(1, name="📝 Статус", value="✅ Решено", inline=True)
            embed.color = 0x00ff88
            
            await interaction.message.edit(embed=embed, view=None)
            
            # Отправляем уведомление пользователю
            user = bot.get_user(ticket['author_id'])
            if user:
                try:
                    await user.send(
                        embed=discord.Embed(
                            title="✅ Тикет решен",
                            description=f"Ваш тикет #{self.ticket_id} был рассмотрен и решен",
                            color=0x00ff88
                        ).add_field(name="Администратор", value=interaction.user.mention)
                        .set_footer(text="Спасибо за обращение!")
                    )
                except:
                    pass
            
            await interaction.response.send_message("✅ Тикет отмечен как решенный", ephemeral=True)
            
            # Удаляем из временного хранилища
            del temp_tickets[self.ticket_id]
    
    @discord.ui.button(label="🗑️ Удалить", style=discord.ButtonStyle.danger, custom_id="ticket_delete")
    async def delete_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Проверяем права администратора
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message("❌ У вас нет прав для этого действия", ephemeral=True)
            return
        
        if self.ticket_id in temp_tickets:
            ticket = temp_tickets[self.ticket_id]
            
            # Обновляем embed
            embed = interaction.message.embeds[0]
            embed.set_field_at(1, name="📝 Статус", value="🗑️ Удален", inline=True)
            embed.color = 0xff4444
            
            await interaction.message.edit(embed=embed, view=None)
            
            # Отправляем уведомление пользователю
            user = bot.get_user(ticket['author_id'])
            if user:
                try:
                    await user.send(
                        embed=discord.Embed(
                            title="🗑️ Тикет удален",
                            description=f"Ваш тикет #{self.ticket_id} был удален",
                            color=0xff4444
                        ).add_field(name="Причина", value="Тикет не соответствует требованиям или был отклонен")
                        .add_field(name="Администратор", value=interaction.user.mention)
                    )
                except:
                    pass
            
            await interaction.response.send_message("🗑️ Тикет удален", ephemeral=True)
            
            # Удаляем из временного хранилища
            del temp_tickets[self.ticket_id]

@bot.event
async def on_ready():
    print(f'{bot.user} подключен к Discord!')
    print(f'Команды доступны через / и !')
    await bot.change_presence(activity=discord.Game(name="Святогорск RP | /команды"))
    
    # Добавляем постоянное представление для тикетов
    bot.add_view(TicketView())
    bot.add_view(TicketActionView(0, 0))

# Система цензуры
@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    content_lower = message.content.lower()
    found_bad_words = [word for word in BAD_WORDS if word in content_lower]
    
    if found_bad_words:
        await message.delete()
        
        user_id = message.author.id
        if user_id not in warnings:
            warnings[user_id] = []
        
        warnings[user_id].append({
            'time': datetime.now(),
            'content': message.content,
            'channel': message.channel.name
        })
        
        try:
            embed = discord.Embed(
                title="⚠️ Предупреждение",
                description=f"На сервере **{message.guild.name}**",
                color=0xffcc00
            )
            embed.add_field(name="Причина", value="Использование запрещенных слов", inline=False)
            embed.add_field(name="Предупреждение", value=f"№{len(warnings[user_id])}", inline=True)
            embed.add_field(name="Действие", value="Сообщение удалено", inline=True)
            embed.set_footer(text=f"Святогорск RP | {datetime.now().strftime('%d.%m.%Y %H:%M')}")
            
            await message.author.send(embed=embed)
        except:
            pass
        
        if len(warnings[user_id]) >= 3:
            role = discord.utils.get(message.guild.roles, name="Нарушитель")
            
            if role is None:
                role = await message.guild.create_role(
                    name="Нарушитель",
                    color=0xff4444,
                    reason="Автоматическая роль для нарушителей"
                )
            
            await message.author.add_roles(role)
            
            try:
                await message.author.send("🚫 Вы получили роль **Нарушитель** из-за многократных нарушений.")
            except:
                pass
    
    await bot.process_commands(message)

# Команда !тикет (для обратной совместимости)
@bot.command()
async def тикет(ctx):
    """Создать тикет (жалобу)"""
    embed = discord.Embed(
        title="🎫 Система тикетов",
        description="Выберите тип жалобы:",
        color=0x5865f2
    )
    embed.add_field(name="📝 Жалоба на игрока", value="Подать жалобу на другого игрока", inline=False)
    embed.add_field(name="👮 Жалоба на администрацию", value="Подать жалобу на администратора", inline=False)
    embed.set_footer(text="Святогорск RP • Система жалоб")
    
    view = TicketView()
    await ctx.send(embed=embed, view=view)

# Слеш-команда для тикета
@bot.tree.command(name="тикет", description="Создать тикет (жалобу)")
async def тикет_slash(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🎫 Система тикетов",
        description="Выберите тип жалобы:",
        color=0x5865f2
    )
    embed.add_field(name="📝 Жалоба на игрока", value="Подать жалобу на другого игрока", inline=False)
    embed.add_field(name="👮 Жалоба на администрацию", value="Подать жалобу на администратора", inline=False)
    embed.set_footer(text="Святогорск RP • Система жалоб")
    
    view = TicketView()
    await interaction.response.send_message(embed=embed, view=view)

# Команда !очистить (слеш)
@bot.tree.command(name="очистить", description="Очищает указанное количество сообщений")
@app_commands.describe(количество="Количество сообщений для удаления (1-100)")
async def очистить_slash(interaction: discord.Interaction, количество: int):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ У вас нет прав для использования этой команды", ephemeral=True)
        return
    
    if количество < 1 or количество > 100:
        await interaction.response.send_message("❌ Количество должно быть от 1 до 100", ephemeral=True)
        return
    
    await interaction.response.send_message(f"🧹 Очищаю...", ephemeral=True)
    deleted = await interaction.channel.purge(limit=количество)
    await interaction.followup.send(f"✅ Удалено {len(deleted)} сообщений", ephemeral=True)

# Команда !чс (слеш)
@bot.tree.command(name="чс", description="Добавляет участника в черный список")
@app_commands.describe(участник="Участник для добавления", причина="Причина добавления")
async def чс_slash(interaction: discord.Interaction, участник: discord.Member, причина: str = "Причина не указана"):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ У вас нет прав для использования этой команды", ephemeral=True)
        return
    
    role = discord.utils.get(interaction.guild.roles, name="Черный список")
    
    if role is None:
        try:
            role = await interaction.guild.create_role(
                name="Черный список",
                color=0x2c2f33,
                permissions=discord.Permissions(send_messages=False)
            )
            
            for channel in interaction.guild.channels:
                await channel.set_permissions(role, send_messages=False, view_channel=False)
        except:
            await interaction.response.send_message("❌ Не удалось создать роль", ephemeral=True)
            return
    
    try:
        await участник.add_roles(role)
        
        embed = discord.Embed(
            title="⛔ Черный список",
            color=0x2c2f33
        )
        embed.add_field(name="Участник", value=участник.mention, inline=True)
        embed.add_field(name="Администратор", value=interaction.user.mention, inline=True)
        embed.add_field(name="Причина", value=причина, inline=False)
        
        await interaction.response.send_message(embed=embed)
        
        try:
            await участник.send(f"⛔ Вы добавлены в черный список сервера **{interaction.guild.name}**\nПричина: {причина}")
        except:
            pass
            
    except:
        await interaction.response.send_message("❌ Не удалось добавить роль", ephemeral=True)

# Команда !оф-чс (слеш)
@bot.tree.command(name="оф_чс", description="Убирает участника из черного списка")
@app_commands.describe(участник="Участник для удаления")
async def оф_чс_slash(interaction: discord.Interaction, участник: discord.Member):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ У вас нет прав для использования этой команды", ephemeral=True)
        return
    
    role = discord.utils.get(interaction.guild.roles, name="Черный список")
    
    if role is None:
        await interaction.response.send_message("❌ Роль 'Черный список' не найдена", ephemeral=True)
        return
    
    if role in участник.roles:
        try:
            await участник.remove_roles(role)
            
            embed = discord.Embed(
                title="✅ Снятие ограничений",
                color=0x00ff88
            )
            embed.add_field(name="Участник", value=участник.mention, inline=True)
            embed.add_field(name="Администратор", value=interaction.user.mention, inline=True)
            
            await interaction.response.send_message(embed=embed)
            
            try:
                await участник.send(f"✅ Вы удалены из черного списка сервера **{interaction.guild.name}**")
            except:
                pass
        except:
            await interaction.response.send_message("❌ Не удалось снять роль", ephemeral=True)
    else:
        await interaction.response.send_message("❌ Участник не находится в черном списке", ephemeral=True)

# Команда !наградить (слеш)
@bot.tree.command(name="наградить", description="Награждает участника ролью")
@app_commands.describe(участник="Участник для награждения", название_роли="Название роли")
async def наградить_slash(interaction: discord.Interaction, участник: discord.Member, название_роли: str):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ У вас нет прав для использования этой команды", ephemeral=True)
        return
    
    role = discord.utils.get(interaction.guild.roles, name=название_роли)
    
    if role is None:
        try:
            role = await interaction.guild.create_role(
                name=название_роли,
                color=discord.Color.gold()
            )
        except:
            await interaction.response.send_message("❌ Не удалось создать роль", ephemeral=True)
            return
    
    try:
        await участник.add_roles(role)
        
        embed = discord.Embed(
            title="🎉 Награждение",
            color=0xffd700
        )
        embed.add_field(name="Участник", value=участник.mention, inline=True)
        embed.add_field(name="Роль", value=role.mention, inline=True)
        embed.add_field(name="Администратор", value=interaction.user.mention, inline=False)
        
        await interaction.response.send_message(embed=embed)
        
        try:
            await участник.send(f"🎉 Вы получили награду на сервере **{interaction.guild.name}**!\nРоль: **{название_роли}**")
        except:
            pass
            
    except:
        await interaction.response.send_message("❌ Не удалось выдать роль", ephemeral=True)

# Команда !сообщения (слеш)
@bot.tree.command(name="сообщения", description="Отправить сообщение от имени бота")
@app_commands.default_permissions(administrator=True)
async def сообщения_slash(interaction: discord.Interaction):
    
    class MessageModal(discord.ui.Modal, title="Отправка сообщения"):
        def __init__(self):
            super().__init__()
            
            self.channel_select = discord.ui.TextInput(
                label="ID канала",
                placeholder="Введите ID канала для отправки",
                required=True,
                max_length=20
            )
            
            self.message_input = discord.ui.TextInput(
                label="Текст сообщения",
                style=discord.TextStyle.paragraph,
                placeholder="Введите текст сообщения...",
                required=True,
                max_length=2000
            )
        
        async def on_submit(self, interaction: discord.Interaction):
            try:
                channel_id = int(self.channel_select.value)
                channel = interaction.guild.get_channel(channel_id)
                
                if not channel:
                    await interaction.response.send_message("❌ Канал не найден", ephemeral=True)
                    return
                
                embed = discord.Embed(
                    description=self.message_input.value,
                    color=0x5865f2,
                    timestamp=datetime.now()
                )
                embed.set_author(name=interaction.user.display_name, icon_url=interaction.user.avatar.url if interaction.user.avatar else None)
                embed.set_footer(text=f"Святогорск RP • Официальное сообщение")
                
                await channel.send(embed=embed)
                
                await interaction.response.send_message(f"✅ Сообщение отправлено в {channel.mention}", ephemeral=True)
                
            except ValueError:
                await interaction.response.send_message("❌ Неверный ID канала", ephemeral=True)
            except Exception as e:
                await interaction.response.send_message(f"❌ Ошибка: {str(e)}", ephemeral=True)
    
    await interaction.response.send_modal(MessageModal())

# Команда !онлайн (слеш)
@bot.tree.command(name="онлайн", description="Показывает всех онлайн участников")
async def онлайн_slash(interaction: discord.Interaction):
    
    online_members = [m for m in interaction.guild.members if m.status != discord.Status.offline]
    
    if online_members:
        embed = discord.Embed(
            title=f"📊 Онлайн на сервере ({len(online_members)}/{interaction.guild.member_count})",
            color=0x57f287
        )
        
        online_text = ""
        for member in online_members[:15]:
            status_emoji = {
                discord.Status.online: "🟢",
                discord.Status.idle: "🟡",
                discord.Status.dnd: "🔴"
            }.get(member.status, "⚪")
            
            online_text += f"{status_emoji} {member.mention}\n"
        
        if len(online_members) > 15:
            online_text += f"\n*и еще {len(online_members) - 15} участников*"
        
        embed.add_field(name="Участники онлайн", value=online_text, inline=False)
        
        await interaction.response.send_message(embed=embed)
    else:
        await interaction.response.send_message("Сейчас нет участников онлайн")

# Команда !сервер (слеш)
@bot.tree.command(name="сервер", description="Информация о сервере")
async def сервер_slash(interaction: discord.Interaction):
    
    guild = interaction.guild
    
    created_at = guild.created_at.strftime("%d.%m.%Y")
    text_channels = len(guild.text_channels)
    voice_channels = len(guild.voice_channels)
    total_members = guild.member_count
    bots = len([m for m in guild.members if m.bot])
    humans = total_members - bots
    roles_count = len(guild.roles)
    boosts = guild.premium_subscription_count
    boost_level = guild.premium_tier
    
    online = len([m for m in guild.members if m.status == discord.Status.online])
    idle = len([m for m in guild.members if m.status == discord.Status.idle])
    dnd = len([m for m in guild.members if m.status == discord.Status.dnd])
    
    verification_levels = {
        discord.VerificationLevel.none: "Отсутствует",
        discord.VerificationLevel.low: "Низкий",
        discord.VerificationLevel.medium: "Средний",
        discord.VerificationLevel.high: "Высокий",
        discord.VerificationLevel.highest: "Максимальный"
    }
    
    embed = discord.Embed(
        title=f"🏛️ Информация о сервере {guild.name}",
        color=0x5865f2
    )
    
    embed.add_field(name="👑 Владелец", value=guild.owner.mention, inline=True)
    embed.add_field(name="📅 Создан", value=created_at, inline=True)
    embed.add_field(name="🆔 ID", value=f"`{guild.id}`", inline=True)
    embed.add_field(name="👥 Всего", value=total_members, inline=True)
    embed.add_field(name="👤 Людей", value=humans, inline=True)
    embed.add_field(name="🤖 Ботов", value=bots, inline=True)
    embed.add_field(name="🟢 Онлайн", value=online, inline=True)
    embed.add_field(name="🟡 Отошли", value=idle, inline=True)
    embed.add_field(name="🔴 Не беспокоить", value=dnd, inline=True)
    embed.add_field(name="💬 Текстовых", value=text_channels, inline=True)
    embed.add_field(name="🔊 Голосовых", value=voice_channels, inline=True)
    embed.add_field(name="🎭 Ролей", value=roles_count, inline=True)
    embed.add_field(name="✨ Бустов", value=boosts, inline=True)
    embed.add_field(name="📊 Уровень", value=f"Уровень {boost_level}", inline=True)
    embed.add_field(name="✅ Проверка", value=verification_levels.get(guild.verification_level, "Неизвестно"), inline=True)
    
    if guild.description:
        embed.add_field(name="📝 Описание", value=guild.description[:100] + ("..." if len(guild.description) > 100 else ""), inline=False)
    
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    
    if guild.banner:
        embed.set_image(url=guild.banner.url)
    
    embed.set_footer(text=f"Запросил: {interaction.user.display_name} • Святогорск RP")
    
    await interaction.response.send_message(embed=embed)

# Команда !пинг (слеш)
@bot.tree.command(name="пинг", description="Проверка бота")
async def пинг_slash(interaction: discord.Interaction):
    await interaction.response.send_message(f"🏓 Понг! Задержка: {round(bot.latency * 1000)}мс")

# Команда !команды (слеш)
@bot.tree.command(name="команды", description="Список всех команд")
async def команды_slash(interaction: discord.Interaction):
    
    embed = discord.Embed(
        title="📋 Команды бота",
        description="Святогорск RP | Официальный бот",
        color=0x5865f2
    )
    
    # Общие команды
    embed.add_field(
        name="👤 Общие команды",
        value="`/сервер` - Информация о сервере\n"
              "`/онлайн` - Онлайн участники\n"
              "`/команды` - Список команд\n"
              "`/пинг` - Проверка бота\n"
              "`/тикет` - Создать жалобу",
        inline=False
    )
    
    # Админ-команды
    if interaction.user.guild_permissions.administrator:
        embed.add_field(
            name="👑 Админ-команды",
            value="`/очистить [количество]` - Очистка сообщений\n"
                  "`/чс [участник] [причина]` - Добавить в ЧС\n"
                  "`/оф_чс [участник]` - Убрать из ЧС\n"
                  "`/наградить [участник] [роль]` - Наградить ролью\n"
                  "`/сообщения` - Отправить сообщение от бота",
            inline=False
        )
    
    embed.set_footer(text="Все команды доступны через /")
    
    await interaction.response.send_message(embed=embed)

# Команды с префиксом ! для обратной совместимости
@bot.command()
async def сервер(ctx):
    """Информация о сервере"""
    guild = ctx.guild
    
    created_at = guild.created_at.strftime("%d.%m.%Y")
    text_channels = len(guild.text_channels)
    voice_channels = len(guild.voice_channels)
    total_members = guild.member_count
    bots = len([m for m in guild.members if m.bot])
    humans = total_members - bots
    roles_count = len(guild.roles)
    boosts = guild.premium_subscription_count
    boost_level = guild.premium_tier
    
    online = len([m for m in guild.members if m.status == discord.Status.online])
    idle = len([m for m in guild.members if m.status == discord.Status.idle])
    dnd = len([m for m in guild.members if m.status == discord.Status.dnd])
    
    verification_levels = {
        discord.VerificationLevel.none: "Отсутствует",
        discord.VerificationLevel.low: "Низкий",
        discord.VerificationLevel.medium: "Средний",
        discord.VerificationLevel.high: "Высокий",
        discord.VerificationLevel.highest: "Максимальный"
    }
    
    embed = discord.Embed(
        title=f"🏛️ Информация о сервере {guild.name}",
        color=0x5865f2
    )
    
    embed.add_field(name="👑 Владелец", value=guild.owner.mention, inline=True)
    embed.add_field(name="📅 Создан", value=created_at, inline=True)
    embed.add_field(name="🆔 ID", value=f"`{guild.id}`", inline=True)
    embed.add_field(name="👥 Всего", value=total_members, inline=True)
    embed.add_field(name="👤 Людей", value=humans, inline=True)
    embed.add_field(name="🤖 Ботов", value=bots, inline=True)
    embed.add_field(name="🟢 Онлайн", value=online, inline=True)
    embed.add_field(name="🟡 Отошли", value=idle, inline=True)
    embed.add_field(name="🔴 Не беспокоить", value=dnd, inline=True)
    embed.add_field(name="💬 Текстовых", value=text_channels, inline=True)
    embed.add_field(name="🔊 Голосовых", value=voice_channels, inline=True)
    embed.add_field(name="🎭 Ролей", value=roles_count, inline=True)
    embed.add_field(name="✨ Бустов", value=boosts, inline=True)
    embed.add_field(name="📊 Уровень", value=f"Уровень {boost_level}", inline=True)
    embed.add_field(name="✅ Проверка", value=verification_levels.get(guild.verification_level, "Неизвестно"), inline=True)
    
    if guild.description:
        embed.add_field(name="📝 Описание", value=guild.description[:100] + ("..." if len(guild.description) > 100 else ""), inline=False)
    
    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    
    if guild.banner:
        embed.set_image(url=guild.banner.url)
    
    embed.set_footer(text=f"Запросил: {ctx.author.display_name} • Святогорск RP")
    
    await ctx.send(embed=embed)

@bot.command()
async def онлайн(ctx):
    """Показывает всех онлайн участников"""
    online_members = [m for m in ctx.guild.members if m.status != discord.Status.offline]
    
    if online_members:
        embed = discord.Embed(
            title=f"📊 Онлайн на сервере ({len(online_members)}/{ctx.guild.member_count})",
            color=0x57f287
        )
        
        online_text = ""
        for member in online_members[:15]:
            status_emoji = {
                discord.Status.online: "🟢",
                discord.Status.idle: "🟡",
                discord.Status.dnd: "🔴"
            }.get(member.status, "⚪")
            
            online_text += f"{status_emoji} {member.mention}\n"
        
        if len(online_members) > 15:
            online_text += f"\n*и еще {len(online_members) - 15} участников*"
        
        embed.add_field(name="Участники онлайн", value=online_text, inline=False)
        
        await ctx.send(embed=embed)
    else:
        await ctx.send("Сейчас нет участников онлайн")

@bot.command()
async def пинг(ctx):
    """Проверка бота"""
    await ctx.send(f"🏓 Понг! Задержка: {round(bot.latency * 1000)}мс")

@bot.command()
async def команды(ctx):
    """Список всех команд"""
    embed = discord.Embed(
        title="📋 Команды бота",
        description="Святогорск RP | Официальный бот",
        color=0x5865f2
    )
    
    embed.add_field(
        name="👤 Общие команды",
        value="`!сервер` - Информация о сервере\n"
              "`!онлайн` - Онлайн участники\n"
              "`!команды` - Список команд\n"
              "`!пинг` - Проверка бота\n"
              "`!тикет` - Создать жалобу",
        inline=False
    )
    
    if ctx.author.guild_permissions.administrator:
        embed.add_field(
            name="👑 Админ-команды",
            value="`!очистить [количество]` - Очистка сообщений\n"
                  "`!чс @участник [причина]` - Добавить в ЧС\n"
                  "`!оф-чс @участник` - Убрать из ЧС\n"
                  "`!наградить @участник [роль]` - Наградить ролью\n"
                  "`!сообщения` - Отправить сообщение от бота",
            inline=False
        )
    
    embed.set_footer(text="Команды также доступны через /")
    
    await ctx.send(embed=embed)

@bot.command()
@commands.has_permissions(administrator=True)
async def очистить(ctx, количество: int):
    """Очищает указанное количество сообщений"""
    if количество < 1 or количество > 100:
        await ctx.send("❌ Количество должно быть от 1 до 100")
        return
    
    deleted = await ctx.channel.purge(limit=количество + 1)
    await ctx.send(f"✅ Удалено {len(deleted)-1} сообщений", delete_after=3)

@bot.command()
@commands.has_permissions(administrator=True)
async def чс(ctx, участник: discord.Member, *, причина: str = "Причина не указана"):
    """Добавляет участника в черный список"""
    
    role = discord.utils.get(ctx.guild.roles, name="Черный список")
    
    if role is None:
        try:
            role = await ctx.guild.create_role(
                name="Черный список",
                color=0x2c2f33,
                permissions=discord.Permissions(send_messages=False),
                reason="Для черного списка"
            )
            
            for channel in ctx.guild.channels:
                await channel.set_permissions(role, send_messages=False, view_channel=False)
        except:
            await ctx.send("❌ Не удалось создать роль")
            return
    
    try:
        await участник.add_roles(role)
        
        embed = discord.Embed(
            title="⛔ Черный список",
            description=f"Пользователь добавлен в черный список",
            color=0x2c2f33
        )
        embed.add_field(name="Участник", value=участник.mention, inline=True)
        embed.add_field(name="Администратор", value=ctx.author.mention, inline=True)
        embed.add_field(name="Причина", value=причина, inline=False)
        embed.set_footer(text=f"Святогорск RP | {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        await ctx.send(embed=embed)
        
        try:
            await участник.send(f"⛔ Вы добавлены в черный список сервера **{ctx.guild.name}**\nПричина: {причина}")
        except:
            pass
            
    except:
        await ctx.send(f"❌ Не удалось добавить роль")

@bot.command()
@commands.has_permissions(administrator=True)
async def оф_чс(ctx, участник: discord.Member):
    """Убирает участника из черного списка"""
    
    role = discord.utils.get(ctx.guild.roles, name="Черный список")
    
    if role is None:
        await ctx.send("❌ Роль 'Черный список' не найдена")
        return
    
    if role in участник.roles:
        try:
            await участник.remove_roles(role)
            
            embed = discord.Embed(
                title="✅ Снятие ограничений",
                description=f"Пользователь удален из черного списка",
                color=0x00ff88
            )
            embed.add_field(name="Участник", value=участник.mention, inline=True)
            embed.add_field(name="Администратор", value=ctx.author.mention, inline=True)
            embed.set_footer(text=f"Святогорск RP | {datetime.now().strftime('%d.%m.%Y %H:%M')}")
            
            await ctx.send(embed=embed)
            
            try:
                await участник.send(f"✅ Вы удалены из черного списка сервера **{ctx.guild.name}**")
            except:
                pass
        except:
            await ctx.send(f"❌ Не удалось снять роль")
    else:
        await ctx.send(f"❌ Участник не находится в черном списке")

@bot.command()
@commands.has_permissions(administrator=True)
async def наградить(ctx, участник: discord.Member, *, название_роли: str):
    """Награждает участника ролью (создает роль если её нет)"""
    
    role = discord.utils.get(ctx.guild.roles, name=название_роли)
    
    if role is None:
        try:
            role = await ctx.guild.create_role(
                name=название_роли,
                color=discord.Color.gold(),
                reason=f"Создана для награждения администратором {ctx.author}"
            )
            await ctx.send(f"✅ Создана новая роль: {role.mention}")
        except:
            await ctx.send("❌ Не удалось создать роль")
            return
    
    try:
        await участник.add_roles(role)
        
        embed = discord.Embed(
            title="🎉 Награждение",
            description=f"Участник получил награду!",
            color=0xffd700
        )
        embed.add_field(name="Участник", value=участник.mention, inline=True)
        embed.add_field(name="Роль", value=role.mention, inline=True)
        embed.add_field(name="Администратор", value=ctx.author.mention, inline=False)
        embed.set_footer(text=f"Святогорск RP | {datetime.now().strftime('%d.%m.%Y %H:%M')}")
        
        await ctx.send(embed=embed)
        
        try:
            await участник.send(f"🎉 Вы получили награду на сервере **{ctx.guild.name}**!\nРоль: **{название_роли}**")
        except:
            pass
            
    except:
        await ctx.send(f"❌ Не удалось выдать роль")

@bot.command()
@commands.has_permissions(administrator=True)
async def сообщения(ctx):
    """Отправляет сообщение от имени бота в выбранный канал"""
    
    embed = discord.Embed(
        title="📝 Создание сообщения",
        description="Отправьте ID канала и текст сообщения через пробел",
        color=0x5865f2
    )
    embed.add_field(name="Формат", value="`!сообщения ID_канала Текст сообщения`", inline=False)
    embed.add_field(name="Пример", value="`!сообщения 123456789012345678 Всем привет!`", inline=False)
    
    await ctx.send(embed=embed)

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    
    # Обработка команды !сообщения с аргументами
    if message.content.startswith('!сообщения ') and message.author.guild_permissions.administrator:
        parts = message.content.split(' ', 2)
        if len(parts) >= 3:
            try:
                channel_id = int(parts[1])
                text = parts[2]
                
                channel = message.guild.get_channel(channel_id)
                
                if channel:
                    embed = discord.Embed(
                        description=text,
                        color=0x5865f2,
                        timestamp=datetime.now()
                    )
                    embed.set_author(name=message.author.display_name, icon_url=message.author.avatar.url if message.author.avatar else None)
                    embed.set_footer(text=f"Святогорск RP • Официальное сообщение")
                    
                    await channel.send(embed=embed)
                    
                    await message.channel.send(f"✅ Сообщение отправлено в {channel.mention}")
                else:
                    await message.channel.send("❌ Канал не найден")
            except ValueError:
                await message.channel.send("❌ Неверный ID канала")
    
    await bot.process_commands(message)

# Обработка ошибок
@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.MissingPermissions):
        embed = discord.Embed(
            title="❌ Ошибка доступа",
            description="У вас нет прав для использования этой команды",
            color=0xff4444
        )
        await ctx.send(embed=embed)
    elif isinstance(error, commands.MissingRequiredArgument):
        embed = discord.Embed(
            title="❌ Ошибка ввода",
            description="Не указаны все аргументы команды",
            color=0xff4444
        )
        await ctx.send(embed=embed)
    elif isinstance(error, commands.BadArgument):
        embed = discord.Embed(
            title="❌ Ошибка",
            description="Неверный формат аргументов",
            color=0xff4444
        )
        await ctx.send(embed=embed)
    else:
        embed = discord.Embed(
            title="❌ Ошибка",
            description=str(error),
            color=0xff4444
        )
        await ctx.send(embed=embed)

bot.run(config.TOKEN)