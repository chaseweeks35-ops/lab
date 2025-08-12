"""
Comprehensive utility functions for Pokemon Restock Bot
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from functools import wraps
import aiohttp
from fake_useragent import UserAgent
import cloudscraper

logger = logging.getLogger(__name__)

# ==================== DECORATORS ====================

def rate_limit(calls: int = 1, period: int = 1):
    """Rate limiting decorator"""
    min_interval = period / calls
    last_called = [0.0]
    
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            elapsed = time.time() - last_called[0]
            left_to_wait = min_interval - elapsed
            if left_to_wait > 0:
                await asyncio.sleep(left_to_wait)
            ret = await func(*args, **kwargs)
            last_called[0] = time.time()
            return ret
        return wrapper
    return decorator

def retry_on_exception(max_retries: int = 3, delay: float = 1.0, backoff: float = 2.0):
    """Retry decorator with exponential backoff"""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            retry_delay = delay
            last_exception = None
            
            for attempt in range(max_retries):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        logger.warning(f"Attempt {attempt + 1} failed: {e}. Retrying in {retry_delay}s...")
                        await asyncio.sleep(retry_delay)
                        retry_delay *= backoff
                    else:
                        logger.error(f"All {max_retries} attempts failed")
            
            raise last_exception
        return wrapper
    return decorator

def log_execution_time(func):
    """Log function execution time"""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        result = await func(*args, **kwargs)
        execution_time = time.time() - start_time
        logger.debug(f"{func.__name__} executed in {execution_time:.2f} seconds")
        return result
    return wrapper

# ==================== PRICE UTILITIES ====================

class PriceUtils:
    """Price parsing and comparison utilities"""
    
    @staticmethod
    def extract_price(price_str: str) -> Optional[float]:
        """Extract numeric price from string"""
        if not price_str:
            return None
        
        # Remove currency symbols and clean
        cleaned = re.sub(r'[^\d.,]', '', price_str)
        cleaned = cleaned.replace(',', '')
        
        try:
            return float(cleaned)
        except:
            return None
    
    @staticmethod
    def format_price(price: float) -> str:
        """Format price for display"""
        return f"${price:.2f}"
    
    @staticmethod
    def calculate_discount(current: float, original: float) -> float:
        """Calculate discount percentage"""
        if original <= 0:
            return 0
        return ((original - current) / original) * 100
    
    @staticmethod
    def is_good_deal(current: float, msrp: float, threshold: float = 0.8) -> bool:
        """Check if price is a good deal (default: 20% off MSRP)"""
        return current <= (msrp * threshold)
    
    @staticmethod
    def compare_prices(prices: Dict[str, float]) -> Dict:
        """Compare prices across stores"""
        if not prices:
            return {}
        
        valid_prices = {k: v for k, v in prices.items() if v and v > 0}
        
        if not valid_prices:
            return {}
        
        min_price = min(valid_prices.values())
        max_price = max(valid_prices.values())
        avg_price = sum(valid_prices.values()) / len(valid_prices)
        
        return {
            'min': {'price': min_price, 'store': [k for k, v in valid_prices.items() if v == min_price][0]},
            'max': {'price': max_price, 'store': [k for k, v in valid_prices.items() if v == max_price][0]},
            'average': avg_price,
            'spread': max_price - min_price,
            'all_prices': valid_prices
        }

# ==================== PRODUCT UTILITIES ====================

class ProductUtils:
    """Product parsing and validation utilities"""
    
    @staticmethod
    def extract_product_info(text: str) -> Dict:
        """Extract product information from text"""
        info = {
            'set_name': None,
            'product_type': None,
            'special_edition': None,
            'language': 'English'
        }
        
        text_lower = text.lower()
        
        # Extract set name
        sets = [
            'Crown Zenith', 'Silver Tempest', 'Lost Origin', 'Astral Radiance',
            'Brilliant Stars', 'Fusion Strike', 'Evolving Skies', 'Chilling Reign',
            'Battle Styles', 'Shining Fates', 'Vivid Voltage', 'Champions Path',
            'Darkness Ablaze', 'Rebel Clash', 'Sword Shield', 'Scarlet Violet',
            'Paldea Evolved', 'Obsidian Flames', 'Paradox Rift', '151',
            'Temporal Forces', 'Twilight Masquerade'
        ]
        
        for set_name in sets:
            if set_name.lower() in text_lower:
                info['set_name'] = set_name
                break
        
        # Extract product type
        product_types = {
            'Elite Trainer Box': ['elite trainer box', 'etb'],
            'Booster Box': ['booster box', '36 pack', '36-pack'],
            'Booster Bundle': ['booster bundle', 'bundle'],
            'Collection Box': ['collection box', 'collection'],
            'Ultra Premium Collection': ['ultra premium', 'upc'],
            'Premium Collection': ['premium collection'],
            'Battle Stadium': ['battle stadium'],
            'V Box': ['v box', 'vmax box', 'vstar box', 'ex box'],
            'Tin': ['tin', 'collector tin'],
            'Blister': ['blister', '3 pack', '3-pack'],
            'Theme Deck': ['theme deck', 'battle deck'],
            'Build & Battle': ['build battle', 'build and battle']
        }
        
        for product_type, patterns in product_types.items():
            if any(pattern in text_lower for pattern in patterns):
                info['product_type'] = product_type
                break
        
        # Check for special editions
        if any(term in text_lower for term in ['first edition', '1st edition']):
            info['special_edition'] = 'First Edition'
        elif 'shadowless' in text_lower:
            info['special_edition'] = 'Shadowless'
        elif 'reverse holo' in text_lower:
            info['special_edition'] = 'Reverse Holo'
        elif 'staff' in text_lower:
            info['special_edition'] = 'Staff Promo'
        
        # Check language
        if 'japanese' in text_lower or 'jp' in text_lower:
            info['language'] = 'Japanese'
        elif 'korean' in text_lower:
            info['language'] = 'Korean'
        
        return info
    
    @staticmethod
    def validate_pokemon_product(text: str) -> bool:
        """Validate if text is about a Pokemon product"""
        pokemon_terms = [
            'pokemon', 'pokémon', 'tcg', 'trading card', 'booster',
            'trainer box', 'pikachu', 'charizard', 'mewtwo'
        ]
        
        text_lower = text.lower()
        return any(term in text_lower for term in pokemon_terms)
    
    @staticmethod
    def get_product_priority(product_info: Dict) -> int:
        """Determine product priority based on type and set"""
        priority = 5  # Default
        
        # High priority products
        high_priority_types = ['Ultra Premium Collection', 'Booster Box', 'Elite Trainer Box']
        if product_info.get('product_type') in high_priority_types:
            priority += 3
        
        # High priority sets
        high_priority_sets = ['Crown Zenith', '151', 'Celebrations', 'Hidden Fates']
        if product_info.get('set_name') in high_priority_sets:
            priority += 2
        
        # Special editions
        if product_info.get('special_edition'):
            priority += 2
        
        return min(priority, 10)  # Cap at 10

# ==================== URL UTILITIES ====================

class URLUtils:
    """URL processing and validation utilities"""
    
    @staticmethod
    def extract_store_from_url(url: str) -> Optional[str]:
        """Extract store name from URL"""
        store_patterns = {
            'walmart': ['walmart.com'],
            'target': ['target.com'],
            'bestbuy': ['bestbuy.com'],
            'gamestop': ['gamestop.com'],
            'pokemoncenter': ['pokemoncenter.com'],
            'amazon': ['amazon.com', 'amzn.to'],
            'costco': ['costco.com'],
            'samsclub': ['samsclub.com']
        }
        
        url_lower = url.lower()
        for store, patterns in store_patterns.items():
            if any(pattern in url_lower for pattern in patterns):
                return store
        
        return None
    
    @staticmethod
    def clean_url(url: str) -> str:
        """Clean and normalize URL"""
        # Remove tracking parameters
        url = re.sub(r'[?&]utm_[^&]+', '', url)
        url = re.sub(r'[?&]ref=[^&]+', '', url)
        url = re.sub(r'[?&]source=[^&]+', '', url)
        
        # Remove trailing slashes
        url = url.rstrip('/')
        
        # Remove fragment
        url = url.split('#')[0]
        
        return url
    
    @staticmethod
    def is_valid_product_url(url: str) -> bool:
        """Validate if URL is a product page"""
        # Check for common product URL patterns
        product_patterns = [
            r'/ip/',  # Walmart
            r'/p/',   # Target
            r'/site/.+/\d+\.p',  # Best Buy
            r'/products?/',  # GameStop
            r'/product/',  # Pokemon Center
            r'/dp/',  # Amazon
        ]
        
        return any(re.search(pattern, url) for pattern in product_patterns)
    
    @staticmethod
    def extract_product_id(url: str, store: str) -> Optional[str]:
        """Extract product ID from URL"""
        patterns = {
            'walmart': r'/ip/[^/]+/(\d+)',
            'target': r'/-/A-(\d+)',
            'bestbuy': r'/(\d+)\.p',
            'gamestop': r'/products/[^/]+/(\d+)',
            'amazon': r'/dp/([A-Z0-9]+)',
            'pokemoncenter': r'/product/([\d-]+)/'
        }
        
        pattern = patterns.get(store)
        if pattern:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        return None

# ==================== NOTIFICATION UTILITIES ====================

class NotificationUtils:
    """Notification formatting and management utilities"""
    
    @staticmethod
    def format_discord_message(product: Dict, availability: Dict) -> str:
        """Format message for Discord notification"""
        lines = [
            f"**{product['name']}**",
            f"Store: {availability['store']}",
        ]
        
        if availability.get('price'):
            lines.append(f"Price: {availability['price']}")
        
        if availability.get('original_price'):
            current = PriceUtils.extract_price(availability['price'])
            original = PriceUtils.extract_price(availability['original_price'])
            if current and original:
                discount = PriceUtils.calculate_discount(current, original)
                lines.append(f"Discount: {discount:.0f}% off")
        
        if availability.get('limited'):
            lines.append("⚠️ Limited Quantity!")
        
        if availability.get('preorder'):
            lines.append("📅 Pre-Order Available")
        
        return "\n".join(lines)
    
    @staticmethod
    def get_notification_emoji(product_type: str, priority: int) -> str:
        """Get appropriate emoji for notification"""
        if priority >= 9:
            return "🔥"
        elif priority >= 7:
            return "⭐"
        
        emojis = {
            'Booster Box': "📦",
            'Elite Trainer Box': "🎁",
            'Collection Box': "📦",
            'Ultra Premium Collection': "💎",
            'Tin': "🥫",
            'Blister': "📋",
            'V Box': "⚡"
        }
        
        return emojis.get(product_type, "🎯")
    
    @staticmethod
    def should_notify_everyone(product: Dict, availability: Dict) -> bool:
        """Determine if @everyone should be notified"""
        # High priority products
        if product.get('priority', 0) >= 9:
            return True
        
        # Great deals
        if availability.get('price') and product.get('msrp'):
            current = PriceUtils.extract_price(availability['price'])
            msrp = product['msrp']
            if current and current <= msrp * 0.7:  # 30% off or more
                return True
        
        # Special products
        special_keywords = ['charizard', 'special delivery', 'staff', 'championship']
        if any(keyword in product.get('name', '').lower() for keyword in special_keywords):
            return True
        
        return False

# ==================== SESSION MANAGEMENT ====================

class SessionManager:
    """Manage HTTP sessions with stealth features"""
    
    def __init__(self):
        self.ua = UserAgent()
        self.sessions = {}
        self.cloudscraper = cloudscraper.create_scraper()
    
    async def get_session(self, store: str) -> aiohttp.ClientSession:
        """Get or create session for store"""
        if store not in self.sessions:
            headers = self.get_headers()
            connector = aiohttp.TCPConnector(limit=30, ttl_dns_cache=300)
            timeout = aiohttp.ClientTimeout(total=30)
            
            self.sessions[store] = aiohttp.ClientSession(
                headers=headers,
                connector=connector,
                timeout=timeout
            )
        
        return self.sessions[store]
    
    def get_headers(self) -> Dict:
        """Get randomized headers"""
        return {
            'User-Agent': self.ua.random,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0'
        }
    
    async def fetch_with_retry(self, url: str, store: str, max_retries: int = 3) -> Optional[str]:
        """Fetch URL with retry logic"""
        session = await self.get_session(store)
        
        for attempt in range(max_retries):
            try:
                async with session.get(url) as response:
                    if response.status == 200:
                        return await response.text()
                    elif response.status == 403:
                        # Try cloudscraper
                        return await self._cloudscraper_fetch(url)
                    elif response.status == 429:
                        # Rate limited
                        wait_time = (attempt + 1) * 5
                        await asyncio.sleep(wait_time)
                    else:
                        logger.warning(f"Status {response.status} for {url}")
            except Exception as e:
                logger.error(f"Attempt {attempt + 1} failed for {url}: {e}")
                if attempt < max_retries - 1:
                    await asyncio.sleep((attempt + 1) * 2)
        
        return None
    
    async def _cloudscraper_fetch(self, url: str) -> Optional[str]:
        """Fetch using cloudscraper for anti-bot bypass"""
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                self.cloudscraper.get,
                url
            )
            if response.status_code == 200:
                return response.text
        except Exception as e:
            logger.error(f"Cloudscraper error: {e}")
        return None
    
    async def cleanup(self):
        """Cleanup all sessions"""
        for session in self.sessions.values():
            await session.close()
        self.sessions.clear()

# ==================== DATABASE UTILITIES ====================

class DatabaseUtils:
    """Database helper functions"""
    
    @staticmethod
    def save_to_json(data: Any, filename: str):
        """Save data to JSON file"""
        try:
            with open(filename, 'w') as f:
                json.dump(data, f, indent=2, default=str)
            return True
        except Exception as e:
            logger.error(f"Error saving to {filename}: {e}")
            return False
    
    @staticmethod
    def load_from_json(filename: str) -> Optional[Any]:
        """Load data from JSON file"""
        try:
            with open(filename, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            logger.warning(f"File not found: {filename}")
            return None
        except Exception as e:
            logger.error(f"Error loading {filename}: {e}")
            return None
    
    @staticmethod
    def create_backup(filename: str):
        """Create backup of file"""
        if os.path.exists(filename):
            backup_name = f"{filename}.backup.{int(time.time())}"
            try:
                import shutil
                shutil.copy2(filename, backup_name)
                logger.info(f"Created backup: {backup_name}")
                return backup_name
            except Exception as e:
                logger.error(f"Error creating backup: {e}")
        return None

# ==================== MONITORING UTILITIES ====================

class MonitoringUtils:
    """Monitoring and statistics utilities"""
    
    def __init__(self):
        self.stats = {
            'checks_total': 0,
            'checks_successful': 0,
            'checks_failed': 0,
            'notifications_sent': 0,
            'errors': [],
            'start_time': datetime.now()
        }
    
    def record_check(self, success: bool):
        """Record a check attempt"""
        self.stats['checks_total'] += 1
        if success:
            self.stats['checks_successful'] += 1
        else:
            self.stats['checks_failed'] += 1
    
    def record_notification(self):
        """Record a notification sent"""
        self.stats['notifications_sent'] += 1
    
    def record_error(self, error: str):
        """Record an error"""
        self.stats['errors'].append({
            'timestamp': datetime.now().isoformat(),
            'error': error
        })
        
        # Keep only last 100 errors
        if len(self.stats['errors']) > 100:
            self.stats['errors'] = self.stats['errors'][-100:]
    
    def get_stats(self) -> Dict:
        """Get monitoring statistics"""
        uptime = datetime.now() - self.stats['start_time']
        success_rate = 0
        if self.stats['checks_total'] > 0:
            success_rate = (self.stats['checks_successful'] / self.stats['checks_total']) * 100
        
        return {
            'uptime': str(uptime),
            'total_checks': self.stats['checks_total'],
            'successful_checks': self.stats['checks_successful'],
            'failed_checks': self.stats['checks_failed'],
            'success_rate': f"{success_rate:.1f}%",
            'notifications_sent': self.stats['notifications_sent'],
            'recent_errors': len(self.stats['errors'])
        }
    
    def generate_report(self) -> str:
        """Generate status report"""
        stats = self.get_stats()
        lines = [
            "📊 **Monitoring Statistics**",
            f"Uptime: {stats['uptime']}",
            f"Total Checks: {stats['total_checks']}",
            f"Success Rate: {stats['success_rate']}",
            f"Notifications Sent: {stats['notifications_sent']}",
            f"Recent Errors: {stats['recent_errors']}"
        ]
        return "\n".join(lines)