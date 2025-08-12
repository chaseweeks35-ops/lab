"""
Enhanced Pokemon Restock Monitor Bot v3.0
With Twitter monitoring, security detection, and advanced Discord commands
"""

import asyncio
import random
import time
import logging
import json
import hashlib
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field
from enum import Enum
import traceback

import discord
from discord.ext import commands, tasks
import aiohttp
from bs4 import BeautifulSoup
import cloudscraper
from fake_useragent import UserAgent
from tenacity import retry, stop_after_attempt, wait_exponential
import tweepy  # For Twitter monitoring

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('pokemon_restock_bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ==================== CONFIGURATION ====================
class Config:
    # Discord Configuration
    DISCORD_TOKEN = "YOUR_DISCORD_BOT_TOKEN"
    DISCORD_CHANNEL_ID = 123456789  # Main notifications channel
    DISCORD_ADMIN_CHANNEL_ID = 987654321  # Admin-only channel for security alerts
    DISCORD_ADMIN_ROLE = "PokemonAdmin"  # Role name for admins
    DISCORD_OWNER_ID = 111111111  # Bot owner Discord ID
    
    # Twitter API Configuration
    TWITTER_BEARER_TOKEN = "YOUR_TWITTER_BEARER_TOKEN"
    TWITTER_API_KEY = "YOUR_TWITTER_API_KEY"
    TWITTER_API_SECRET = "YOUR_TWITTER_API_SECRET"
    TWITTER_ACCESS_TOKEN = "YOUR_TWITTER_ACCESS_TOKEN"
    TWITTER_ACCESS_SECRET = "YOUR_TWITTER_ACCESS_SECRET"
    
    # Twitter Accounts to Monitor for Pokemon Restocks
    TWITTER_MONITOR_ACCOUNTS = [
        "PokemonTCGDrops",
        "PokemonCenter",
        "PokeStockAlerts", 
        "TCGRestocks",
        "wario64",  # Often posts gaming/card deals
        "Lunchables__",  # Pokemon deals
    ]
    
    # Twitter Keywords to Track
    TWITTER_KEYWORDS = [
        "pokemon restock",
        "pokemon tcg available",
        "pokemon center restock",
        "elite trainer box in stock",
        "booster box available",
        "pokemon cards back in stock",
        "charizard upc",
        "pokemon preorder"
    ]
    
    # Store API Keys
    BESTBUY_API_KEY = "YOUR_BESTBUY_API_KEY"
    WALMART_CLIENT_ID = "YOUR_WALMART_CLIENT_ID"
    WALMART_CLIENT_SECRET = "YOUR_WALMART_CLIENT_SECRET"
    
    # Security Monitoring
    POKECENTER_CHECK_INTERVAL = 300  # 5 minutes
    SECURITY_CHANGES_TO_MONITOR = [
        "cloudflare",
        "captcha",
        "recaptcha",
        "bot-detection",
        "rate-limit",
        "ddos-protection"
    ]

# ==================== TWITTER MONITORING ====================
class TwitterMonitor:
    """Monitor Twitter for Pokemon restock announcements"""
    
    def __init__(self):
        self.client = None
        self.stream = None
        self.last_tweets = {}
        self.setup_twitter()
        
    def setup_twitter(self):
        """Initialize Twitter API clients"""
        try:
            # Twitter API v2 client
            self.client = tweepy.Client(
                bearer_token=Config.TWITTER_BEARER_TOKEN,
                consumer_key=Config.TWITTER_API_KEY,
                consumer_secret=Config.TWITTER_API_SECRET,
                access_token=Config.TWITTER_ACCESS_TOKEN,
                access_token_secret=Config.TWITTER_ACCESS_SECRET
            )
            logger.info("Twitter API initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Twitter API: {e}")
    
    async def check_accounts(self) -> List[Dict]:
        """Check monitored Twitter accounts for new restock tweets"""
        notifications = []
        
        if not self.client:
            return notifications
        
        try:
            for username in Config.TWITTER_MONITOR_ACCOUNTS:
                # Get user ID
                user = self.client.get_user(username=username)
                if not user.data:
                    continue
                
                user_id = user.data.id
                
                # Get recent tweets
                tweets = self.client.get_users_tweets(
                    user_id,
                    max_results=10,
                    tweet_fields=['created_at', 'entities'],
                    exclude=['retweets', 'replies']
                )
                
                if not tweets.data:
                    continue
                
                for tweet in tweets.data:
                    # Check if tweet is new
                    tweet_key = f"{username}:{tweet.id}"
                    if tweet_key in self.last_tweets:
                        continue
                    
                    self.last_tweets[tweet_key] = time.time()
                    
                    # Check for Pokemon keywords
                    tweet_text = tweet.text.lower()
                    if any(keyword in tweet_text for keyword in ['pokemon', 'tcg', 'trainer box', 'booster']):
                        # Extract URLs from tweet
                        urls = []
                        if tweet.entities and 'urls' in tweet.entities:
                            urls = [url['expanded_url'] for url in tweet.entities['urls']]
                        
                        notifications.append({
                            'username': username,
                            'text': tweet.text,
                            'urls': urls,
                            'created_at': tweet.created_at,
                            'tweet_id': tweet.id
                        })
                        
                        logger.info(f"Found Pokemon restock tweet from @{username}")
        
        except Exception as e:
            logger.error(f"Error checking Twitter accounts: {e}")
        
        # Clean old tweets from memory (keep last 1000)
        if len(self.last_tweets) > 1000:
            sorted_tweets = sorted(self.last_tweets.items(), key=lambda x: x[1])
            self.last_tweets = dict(sorted_tweets[-1000:])
        
        return notifications
    
    def extract_product_info(self, tweet_text: str) -> Dict:
        """Extract product information from tweet text"""
        info = {
            'product': None,
            'store': None,
            'price': None
        }
        
        # Common store patterns
        stores = {
            'walmart': ['walmart.com', 'walmart'],
            'target': ['target.com', 'target'],
            'bestbuy': ['bestbuy.com', 'best buy'],
            'gamestop': ['gamestop.com', 'gamestop'],
            'pokemoncenter': ['pokemoncenter.com', 'pokemon center']
        }
        
        text_lower = tweet_text.lower()
        
        # Detect store
        for store, patterns in stores.items():
            if any(pattern in text_lower for pattern in patterns):
                info['store'] = store
                break
        
        # Extract price (look for $XX.XX patterns)
        price_match = re.search(r'\$(\d+\.?\d*)', tweet_text)
        if price_match:
            info['price'] = price_match.group(0)
        
        # Extract product type
        products = {
            'Elite Trainer Box': ['elite trainer', 'etb'],
            'Booster Box': ['booster box', '36 pack'],
            'Collection Box': ['collection box', 'collection'],
            'Ultra Premium Collection': ['ultra premium', 'upc'],
            'Battle Deck': ['battle deck'],
            'Theme Deck': ['theme deck']
        }
        
        for product, patterns in products.items():
            if any(pattern in text_lower for pattern in patterns):
                info['product'] = product
                break
        
        return info

# ==================== SECURITY MONITORING ====================
class SecurityMonitor:
    """Monitor Pokemon Center for security/backend changes"""
    
    def __init__(self):
        self.last_check = {}
        self.security_signatures = {}
        self.session = None
        
    async def check_pokecenter_security(self, session: aiohttp.ClientSession) -> Dict:
        """Check Pokemon Center for security changes"""
        changes = {
            'cloudflare': False,
            'captcha': False,
            'rate_limiting': False,
            'new_headers': [],
            'javascript_changes': False,
            'api_changes': False
        }
        
        try:
            url = "https://www.pokemoncenter.com"
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            
            async with session.get(url, headers=headers, timeout=10) as response:
                html = await response.text()
                response_headers = dict(response.headers)
                
                # Check for Cloudflare
                if 'cf-ray' in response_headers or 'CF-RAY' in response_headers:
                    changes['cloudflare'] = True
                if 'Checking your browser' in html or 'cf-browser-verification' in html:
                    changes['cloudflare'] = True
                
                # Check for CAPTCHA
                captcha_indicators = [
                    'g-recaptcha',
                    'h-captcha',
                    'captcha-container',
                    'challenge-form',
                    'recaptcha',
                    'hcaptcha'
                ]
                if any(indicator in html.lower() for indicator in captcha_indicators):
                    changes['captcha'] = True
                
                # Check for rate limiting headers
                rate_limit_headers = [
                    'x-ratelimit-limit',
                    'x-rate-limit-limit',
                    'retry-after'
                ]
                for header in rate_limit_headers:
                    if header.lower() in [h.lower() for h in response_headers.keys()]:
                        changes['rate_limiting'] = True
                
                # Check for new security headers
                security_headers = [
                    'x-frame-options',
                    'x-content-type-options',
                    'strict-transport-security',
                    'content-security-policy',
                    'x-xss-protection'
                ]
                
                current_headers = set(h.lower() for h in response_headers.keys())
                if url in self.last_check:
                    previous_headers = self.last_check[url].get('headers', set())
                    new_headers = current_headers - previous_headers
                    if new_headers:
                        changes['new_headers'] = list(new_headers)
                
                # Store current state
                self.last_check[url] = {
                    'headers': current_headers,
                    'timestamp': time.time(),
                    'html_hash': hashlib.md5(html.encode()).hexdigest()
                }
                
                # Check for JavaScript changes (simplified)
                soup = BeautifulSoup(html, 'html.parser')
                scripts = soup.find_all('script')
                script_srcs = [s.get('src', '') for s in scripts if s.get('src')]
                
                if url in self.security_signatures:
                    if set(script_srcs) != set(self.security_signatures[url].get('scripts', [])):
                        changes['javascript_changes'] = True
                
                self.security_signatures[url] = {
                    'scripts': script_srcs,
                    'timestamp': time.time()
                }
                
        except Exception as e:
            logger.error(f"Error checking Pokemon Center security: {e}")
            changes['error'] = str(e)
        
        return changes
    
    def analyze_security_impact(self, changes: Dict) -> str:
        """Analyze the impact of security changes"""
        impact_level = "LOW"
        details = []
        
        if changes.get('cloudflare'):
            impact_level = "HIGH"
            details.append("⚠️ Cloudflare protection detected - may need cloudscraper")
        
        if changes.get('captcha'):
            impact_level = "CRITICAL"
            details.append("🚫 CAPTCHA detected - automated scraping will fail")
        
        if changes.get('rate_limiting'):
            impact_level = "MEDIUM" if impact_level == "LOW" else impact_level
            details.append("⏱️ Rate limiting detected - need to slow down requests")
        
        if changes.get('javascript_changes'):
            impact_level = "MEDIUM" if impact_level == "LOW" else impact_level
            details.append("📜 JavaScript changes detected - may affect scraping")
        
        if changes.get('new_headers'):
            details.append(f"📋 New headers: {', '.join(changes['new_headers'][:3])}")
        
        return {
            'level': impact_level,
            'details': details,
            'timestamp': datetime.now()
        }

# ==================== ENHANCED DISCORD BOT ====================
class PokemonRestockBot(commands.Bot):
    """Enhanced Discord bot with comprehensive commands"""
    
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True  # For role checking
        super().__init__(command_prefix='!', intents=intents)
        
        # Components
        self.twitter_monitor = TwitterMonitor()
        self.security_monitor = SecurityMonitor()
        self.products: List[Product] = []
        self.session = StealthSession()
        self.http_session = None
        self.monitoring_active = True
        self.notification_history = {}
        
        # Admin users cache
        self.admin_users: Set[int] = {Config.DISCORD_OWNER_ID}
        
        # Store monitors
        self.monitors = {
            'walmart': StoreMonitor('Walmart'),
            'bestbuy': StoreMonitor('Best Buy'),
            'gamestop': StoreMonitor('GameStop'),
            'target': StoreMonitor('Target'),
            'pokemoncenter': StoreMonitor('Pokemon Center'),
            'costco': StoreMonitor('Costco')
        }
        
        # APIs
        self.apis = self._initialize_apis()
        
    def _initialize_apis(self) -> Dict:
        """Initialize store APIs"""
        apis = {}
        
        if Config.BESTBUY_API_KEY != "YOUR_BESTBUY_API_KEY":
            apis['bestbuy'] = BestBuyAPI(Config.BESTBUY_API_KEY)
            logger.info("Best Buy API initialized")
        
        if Config.WALMART_CLIENT_ID != "YOUR_WALMART_CLIENT_ID":
            apis['walmart'] = WalmartAPI(Config.WALMART_CLIENT_ID, Config.WALMART_CLIENT_SECRET)
            logger.info("Walmart API initialized")
        
        apis['target'] = TargetRedSkyAPI()
        logger.info("Target RedSky API initialized")
        
        return apis
    
    async def setup_hook(self):
        """Setup bot hooks and commands"""
        # Add all commands
        await self.setup_commands()
        
    async def setup_commands(self):
        """Register all bot commands"""
        
        # ===== PUBLIC COMMANDS =====
        @self.command(name='help', aliases=['commands'])
        async def help_command(ctx):
            """Show all available commands"""
            embed = discord.Embed(
                title="🎮 Pokemon Restock Bot Commands",
                color=discord.Color.blue()
            )
            
            # Public commands
            public_cmds = """
            `!status` - Check bot status
            `!products` - List monitored products
            `!stores` - List monitored stores
            `!latest` - Show latest notifications
            `!search <product>` - Search for a product
            `!alerts` - Check your alert settings
            `!twitter` - Show monitored Twitter accounts
            """
            embed.add_field(name="📢 Public Commands", value=public_cmds, inline=False)
            
            # Check if user is admin
            if await self.is_admin(ctx.author):
                admin_cmds = """
                `!add <product_json>` - Add product to monitor
                `!remove <product_name>` - Remove product
                `!pause` - Pause monitoring
                `!resume` - Resume monitoring
                `!force_check` - Force check all products
                `!security` - Check security status
                `!twitter_add <username>` - Add Twitter account
                `!twitter_remove <username>` - Remove Twitter account
                `!set_priority <product> <priority>` - Set product priority
                `!blacklist <store>` - Blacklist a store
                `!whitelist <store>` - Whitelist a store
                `!logs <lines>` - Show recent logs
                `!restart` - Restart the bot
                """
                embed.add_field(name="🔧 Admin Commands", value=admin_cmds, inline=False)
            
            embed.set_footer(text="Use !help <command> for more details")
            await ctx.send(embed=embed)
        
        @self.command(name='status')
        async def status_command(ctx):
            """Check bot status"""
            embed = discord.Embed(
                title="📊 Bot Status",
                color=discord.Color.green() if self.monitoring_active else discord.Color.red()
            )
            
            embed.add_field(
                name="Monitoring",
                value="✅ Active" if self.monitoring_active else "⏸️ Paused",
                inline=True
            )
            embed.add_field(
                name="Products",
                value=f"{len(self.products)} items",
                inline=True
            )
            embed.add_field(
                name="APIs",
                value=f"{len(self.apis)} active",
                inline=True
            )
            embed.add_field(
                name="Twitter",
                value=f"Monitoring {len(Config.TWITTER_MONITOR_ACCOUNTS)} accounts",
                inline=True
            )
            embed.add_field(
                name="Uptime",
                value=self.get_uptime(),
                inline=True
            )
            
            await ctx.send(embed=embed)
        
        @self.command(name='products', aliases=['list'])
        async def products_command(ctx):
            """List all monitored products"""
            if not self.products:
                await ctx.send("📦 No products being monitored")
                return
            
            embed = discord.Embed(
                title="📦 Monitored Products",
                color=discord.Color.blue()
            )
            
            for product in self.products[:10]:  # Limit to 10
                status_text = []
                for store, status in product.status.items():
                    if status.available:
                        status_text.append(f"✅ {store}")
                    else:
                        status_text.append(f"❌ {store}")
                
                embed.add_field(
                    name=f"{product.name} (Priority: {getattr(product, 'priority', 5)})",
                    value=" | ".join(status_text[:3]) or "No data",
                    inline=False
                )
            
            if len(self.products) > 10:
                embed.set_footer(text=f"Showing 10 of {len(self.products)} products")
            
            await ctx.send(embed=embed)
        
        @self.command(name='twitter')
        async def twitter_command(ctx):
            """Show monitored Twitter accounts"""
            embed = discord.Embed(
                title="🐦 Twitter Monitoring",
                color=discord.Color.blue()
            )
            
            accounts = "\n".join([f"• @{acc}" for acc in Config.TWITTER_MONITOR_ACCOUNTS])
            embed.add_field(name="Monitored Accounts", value=accounts or "None", inline=False)
            
            keywords = "\n".join([f"• {kw}" for kw in Config.TWITTER_KEYWORDS[:5]])
            embed.add_field(name="Keywords", value=keywords, inline=False)
            
            await ctx.send(embed=embed)
        
        # ===== ADMIN COMMANDS =====
        @self.command(name='add')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def add_product_command(ctx, *, product_json: str):
            """Add a product to monitor (Admin only)"""
            try:
                # Parse JSON
                product_data = json.loads(product_json)
                
                # Create product
                product = Product(
                    name=product_data['name'],
                    urls=product_data.get('urls', {}),
                    selectors=product_data.get('selectors', {}),
                    api_ids=product_data.get('api_ids', {})
                )
                
                self.products.append(product)
                
                embed = discord.Embed(
                    title="✅ Product Added",
                    description=f"Now monitoring: {product.name}",
                    color=discord.Color.green()
                )
                await ctx.send(embed=embed)
                
                logger.info(f"Product added by {ctx.author}: {product.name}")
                
            except json.JSONDecodeError:
                await ctx.send("❌ Invalid JSON format")
            except Exception as e:
                await ctx.send(f"❌ Error adding product: {e}")
        
        @self.command(name='remove')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def remove_product_command(ctx, *, product_name: str):
            """Remove a product from monitoring (Admin only)"""
            removed = False
            for product in self.products[:]:
                if product.name.lower() == product_name.lower():
                    self.products.remove(product)
                    removed = True
                    break
            
            if removed:
                await ctx.send(f"✅ Removed {product_name} from monitoring")
                logger.info(f"Product removed by {ctx.author}: {product_name}")
            else:
                await ctx.send(f"❌ Product not found: {product_name}")
        
        @self.command(name='pause')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def pause_command(ctx):
            """Pause monitoring (Admin only)"""
            self.monitoring_active = False
            await ctx.send("⏸️ Monitoring paused")
            logger.info(f"Monitoring paused by {ctx.author}")
        
        @self.command(name='resume')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def resume_command(ctx):
            """Resume monitoring (Admin only)"""
            self.monitoring_active = True
            await ctx.send("▶️ Monitoring resumed")
            logger.info(f"Monitoring resumed by {ctx.author}")
        
        @self.command(name='force_check')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def force_check_command(ctx):
            """Force check all products now (Admin only)"""
            await ctx.send("🔄 Force checking all products...")
            
            # Reset last check times
            for product in self.products:
                for status in product.status.values():
                    status.last_check = 0
            
            await ctx.send("✅ Force check initiated")
            logger.info(f"Force check initiated by {ctx.author}")
        
        @self.command(name='security')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def security_command(ctx):
            """Check Pokemon Center security status (Admin only)"""
            if not self.http_session:
                self.http_session = aiohttp.ClientSession()
            
            await ctx.send("🔍 Checking Pokemon Center security...")
            
            changes = await self.security_monitor.check_pokecenter_security(self.http_session)
            analysis = self.security_monitor.analyze_security_impact(changes)
            
            embed = discord.Embed(
                title="🛡️ Security Check Results",
                color=discord.Color.red() if analysis['level'] == "CRITICAL" else discord.Color.orange()
            )
            
            embed.add_field(name="Impact Level", value=analysis['level'], inline=True)
            embed.add_field(name="Timestamp", value=analysis['timestamp'].strftime("%H:%M:%S"), inline=True)
            
            if analysis['details']:
                embed.add_field(
                    name="Details",
                    value="\n".join(analysis['details']),
                    inline=False
                )
            
            await ctx.send(embed=embed)
        
        @self.command(name='twitter_add')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def twitter_add_command(ctx, username: str):
            """Add Twitter account to monitor (Admin only)"""
            if username not in Config.TWITTER_MONITOR_ACCOUNTS:
                Config.TWITTER_MONITOR_ACCOUNTS.append(username)
                await ctx.send(f"✅ Now monitoring @{username}")
                logger.info(f"Twitter account added by {ctx.author}: @{username}")
            else:
                await ctx.send(f"Already monitoring @{username}")
        
        @self.command(name='logs')
        @commands.check(lambda ctx: asyncio.create_task(ctx.bot.is_admin(ctx.author)))
        async def logs_command(ctx, lines: int = 20):
            """Show recent log entries (Admin only)"""
            try:
                with open('pokemon_restock_bot.log', 'r') as f:
                    log_lines = f.readlines()[-lines:]
                
                log_text = "".join(log_lines[-10:])  # Discord message limit
                
                embed = discord.Embed(
                    title="📋 Recent Logs",
                    description=f"```{log_text[-1900:]}```",  # Limit for Discord
                    color=discord.Color.blue()
                )
                
                await ctx.send(embed=embed)
            except Exception as e:
                await ctx.send(f"❌ Error reading logs: {e}")
        
        @self.command(name='restart')
        @commands.check(lambda ctx: ctx.author.id == Config.DISCORD_OWNER_ID)
        async def restart_command(ctx):
            """Restart the bot (Owner only)"""
            await ctx.send("🔄 Restarting bot...")
            logger.info(f"Bot restart initiated by {ctx.author}")
            await self.close()
    
    async def is_admin(self, user: discord.User) -> bool:
        """Check if user is admin"""
        # Owner is always admin
        if user.id == Config.DISCORD_OWNER_ID:
            return True
        
        # Check for admin role
        if isinstance(user, discord.Member):
            for role in user.roles:
                if role.name == Config.DISCORD_ADMIN_ROLE:
                    return True
        
        return user.id in self.admin_users
    
    def get_uptime(self) -> str:
        """Get bot uptime"""
        if hasattr(self, 'start_time'):
            uptime = datetime.now() - self.start_time
            hours, remainder = divmod(int(uptime.total_seconds()), 3600)
            minutes, seconds = divmod(remainder, 60)
            return f"{hours}h {minutes}m {seconds}s"
        return "Unknown"
    
    async def on_ready(self):
        """Bot is ready"""
        self.start_time = datetime.now()
        logger.info(f'Discord bot logged in as {self.user}')
        
        # Get channels
        self.main_channel = self.get_channel(Config.DISCORD_CHANNEL_ID)
        self.admin_channel = self.get_channel(Config.DISCORD_ADMIN_CHANNEL_ID)
        
        if not self.main_channel:
            logger.error(f"Could not find main channel {Config.DISCORD_CHANNEL_ID}")
            return
        
        # Send startup message
        embed = discord.Embed(
            title="🎮 Pokemon Restock Bot Started",
            description="Enhanced monitoring with Twitter integration and security detection!",
            color=discord.Color.green(),
            timestamp=datetime.utcnow()
        )
        
        embed.add_field(name="Products", value=f"{len(self.products)}", inline=True)
        embed.add_field(name="APIs", value=f"{len(self.apis)}", inline=True)
        embed.add_field(name="Twitter", value=f"{len(Config.TWITTER_MONITOR_ACCOUNTS)} accounts", inline=True)
        
        embed.set_footer(text="Gotta catch 'em all! Use !help for commands")
        
        await self.main_channel.send(embed=embed)
        
        # Start monitoring tasks
        self.monitor_products.start()
        self.monitor_twitter.start()
        self.monitor_security.start()
        self.cleanup_history.start()
    
    @tasks.loop(minutes=5)
    async def monitor_products(self):
        """Main product monitoring loop"""
        if not self.monitoring_active:
            return
        
        logger.info("Starting product monitoring cycle...")
        
        # Product monitoring code here (similar to original)
        # ... [Product monitoring implementation]
    
    @tasks.loop(minutes=2)
    async def monitor_twitter(self):
        """Monitor Twitter for restock announcements"""
        if not self.monitoring_active:
            return
        
        logger.info("Checking Twitter for restock announcements...")
        
        try:
            notifications = await self.twitter_monitor.check_accounts()
            
            for notif in notifications:
                # Create embed for Twitter notification
                embed = discord.Embed(
                    title="🐦 Twitter Restock Alert!",
                    description=notif['text'][:500],  # Limit description length
                    color=discord.Color.blue(),
                    timestamp=notif['created_at']
                )
                
                embed.add_field(name="Account", value=f"@{notif['username']}", inline=True)
                
                # Add product info if extracted
                product_info = self.twitter_monitor.extract_product_info(notif['text'])
                if product_info['store']:
                    embed.add_field(name="Store", value=product_info['store'].title(), inline=True)
                if product_info['price']:
                    embed.add_field(name="Price", value=product_info['price'], inline=True)
                
                # Add URLs
                if notif['urls']:
                    links = "\n".join([f"[Link {i+1}]({url})" for i, url in enumerate(notif['urls'][:3])])
                    embed.add_field(name="Links", value=links, inline=False)
                
                embed.set_footer(text=f"Tweet ID: {notif['tweet_id']}")
                
                await self.main_channel.send(embed=embed)
                
                # Ping for high-priority keywords
                if any(keyword in notif['text'].lower() for keyword in ['charizard', 'ultra premium', 'special delivery']):
                    await self.main_channel.send("@everyone High-priority Pokemon product detected!")
                
        except Exception as e:
            logger.error(f"Error in Twitter monitoring: {e}")
    
    @tasks.loop(minutes=5)
    async def monitor_security(self):
        """Monitor Pokemon Center security changes"""
        if not self.monitoring_active:
            return
        
        if not self.http_session:
            self.http_session = aiohttp.ClientSession()
        
        logger.info("Checking Pokemon Center security...")
        
        try:
            changes = await self.security_monitor.check_pokecenter_security(self.http_session)
            
            # Check if there are significant changes
            if any([changes.get('cloudflare'), changes.get('captcha'), 
                   changes.get('rate_limiting'), changes.get('javascript_changes')]):
                
                analysis = self.security_monitor.analyze_security_impact(changes)
                
                # Send alert to admin channel
                if self.admin_channel:
                    embed = discord.Embed(
                        title="🛡️ Security Change Detected!",
                        description="Pokemon Center has implemented new security measures",
                        color=discord.Color.red() if analysis['level'] == "CRITICAL" else discord.Color.orange(),
                        timestamp=datetime.now()
                    )
                    
                    embed.add_field(name="Impact Level", value=analysis['level'], inline=True)
                    
                    for detail in analysis['details']:
                        embed.add_field(name="Change", value=detail, inline=False)
                    
                    embed.set_footer(text="This may affect bot functionality")
                    
                    await self.admin_channel.send(embed=embed)
                    
                    # Ping admins for critical changes
                    if analysis['level'] == "CRITICAL":
                        await self.admin_channel.send(f"<@{Config.DISCORD_OWNER_ID}> Critical security change detected!")
                
                logger.warning(f"Security changes detected: {analysis['details']}")
                
        except Exception as e:
            logger.error(f"Error in security monitoring: {e}")
    
    @tasks.loop(hours=1)
    async def cleanup_history(self):
        """Clean up old notification history"""
        current_time = time.time()
        self.notification_history = {
            k: v for k, v in self.notification_history.items()
            if current_time - v < 86400  # Keep last 24 hours
        }
        
        # Clean Twitter history
        if len(self.twitter_monitor.last_tweets) > 1000:
            sorted_tweets = sorted(self.twitter_monitor.last_tweets.items(), key=lambda x: x[1])
            self.twitter_monitor.last_tweets = dict(sorted_tweets[-1000:])
        
        logger.info("Cleaned up notification history")

# [Include the original classes like StoreMonitor, Product, BestBuyAPI, etc. from your code]
# ... [Rest of the implementation]

async def main():
    """Main entry point"""
    bot = PokemonRestockBot()
    
    try:
        await bot.start(Config.DISCORD_TOKEN)
    except Exception as e:
        logger.critical(f"Bot failed to start: {e}")
        raise

if __name__ == "__main__":
    print("""
    ╔══════════════════════════════════════════════════════╗
    ║     🎮 Pokemon Restock Monitor Bot v3.0 🎮          ║
    ║     Enhanced with Twitter & Security Monitoring      ║
    ╚══════════════════════════════════════════════════════╝
    """)
    
    asyncio.run(main())