"""
Complete store monitoring implementation with all store classes
"""

import asyncio
import aiohttp
import logging
import re
import json
from typing import Dict, List, Optional, Any
from datetime import datetime
from bs4 import BeautifulSoup
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)

class StoreMonitor(ABC):
    """Base class for all store monitors"""
    
    def __init__(self, store_name: str):
        self.store_name = store_name
        self.min_check_interval = 60
        self.last_check_times = {}
        self.session = None
        
    @abstractmethod
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check product availability - must be implemented by subclasses"""
        pass
    
    async def parse_html(self, html: str, selectors: Dict) -> Dict:
        """Parse HTML using BeautifulSoup"""
        try:
            soup = BeautifulSoup(html, 'html.parser')
            
            result = {
                'available': False,
                'price': None,
                'original_price': None,
                'title': None,
                'in_store': False,
                'online': False,
                'limited': False,
                'store': self.store_name,
                'timestamp': datetime.now().isoformat()
            }
            
            # Check for in-stock indicators
            if 'in_stock' in selectors:
                in_stock_elem = soup.select_one(selectors['in_stock'])
                if in_stock_elem:
                    stock_text = in_stock_elem.text.lower()
                    result['available'] = any(term in stock_text for term in [
                        'in stock', 'available', 'add to cart', 'buy now'
                    ])
            
            # Check for out-of-stock indicators
            if 'out_of_stock' in selectors:
                oos_elem = soup.select_one(selectors['out_of_stock'])
                if oos_elem:
                    result['available'] = False
            
            # Get current price
            if 'price' in selectors:
                price_elem = soup.select_one(selectors['price'])
                if price_elem:
                    result['price'] = self._clean_price(price_elem.text)
            
            # Get original price (for sales)
            if 'original_price' in selectors:
                orig_price_elem = soup.select_one(selectors['original_price'])
                if orig_price_elem:
                    result['original_price'] = self._clean_price(orig_price_elem.text)
            
            # Get product title
            if 'title' in selectors:
                title_elem = soup.select_one(selectors['title'])
                if title_elem:
                    result['title'] = title_elem.text.strip()
            
            # Check for limited quantity
            if 'limited' in selectors:
                limited_elem = soup.select_one(selectors['limited'])
                if limited_elem:
                    limited_text = limited_elem.text.lower()
                    result['limited'] = any(term in limited_text for term in [
                        'limited', 'few left', 'only', 'last', 'hurry'
                    ])
            
            return result
            
        except Exception as e:
            logger.error(f"Error parsing HTML for {self.store_name}: {e}")
            return {'available': False, 'error': str(e)}
    
    def _clean_price(self, price_text: str) -> str:
        """Extract and clean price from text"""
        import re
        match = re.search(r'[\$]?[\d,]+\.?\d*', price_text)
        if match:
            price = match.group()
            if not price.startswith('$'):
                price = '$' + price
            return price
        return price_text.strip()

class PokemonCenterMonitor(StoreMonitor):
    """Pokemon Center specific monitor with queue detection"""
    
    def __init__(self):
        super().__init__("Pokemon Center")
        self.queue_detected = False
        self.member_exclusive_detected = False
        
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check Pokemon Center with special handling"""
        url = product.get('urls', {}).get('pokemoncenter')
        if not url:
            return {'available': False, 'error': 'No Pokemon Center URL'}
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate, br',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1',
                'Sec-Fetch-Dest': 'document',
                'Sec-Fetch-Mode': 'navigate',
                'Sec-Fetch-Site': 'none',
                'Cache-Control': 'max-age=0'
            }
            
            async with session.get(url, headers=headers, timeout=30) as response:
                html = await response.text()
                
                # Check for queue system
                if 'queue' in html.lower() or 'waiting room' in html.lower():
                    self.queue_detected = True
                    logger.warning("Pokemon Center queue system detected!")
                    return {
                        'available': False,
                        'error': 'Queue system active',
                        'queue_active': True
                    }
                
                # Check for member exclusive
                if 'trainer club members only' in html.lower():
                    self.member_exclusive_detected = True
                    logger.info("Member exclusive product detected")
                
                # Parse with custom selectors
                soup = BeautifulSoup(html, 'html.parser')
                
                result = {
                    'available': False,
                    'price': None,
                    'title': None,
                    'store': 'Pokemon Center',
                    'member_exclusive': self.member_exclusive_detected,
                    'preorder': False
                }
                
                # Check add to cart button
                add_to_cart = soup.find('button', {'id': 'add-to-cart'})
                if not add_to_cart:
                    add_to_cart = soup.find('button', text=re.compile('Add to Cart', re.I))
                
                if add_to_cart:
                    if not add_to_cart.get('disabled'):
                        result['available'] = True
                
                # Check for pre-order
                preorder_elem = soup.find(text=re.compile('pre-order', re.I))
                if preorder_elem:
                    result['preorder'] = True
                    result['available'] = True  # Pre-orders count as available
                
                # Get price
                price_elem = soup.find('span', class_='price-module_price')
                if not price_elem:
                    price_elem = soup.find('div', class_='product-price')
                if price_elem:
                    result['price'] = self._clean_price(price_elem.text)
                
                # Get title
                title_elem = soup.find('h1', class_='product-name')
                if not title_elem:
                    title_elem = soup.find('h1')
                if title_elem:
                    result['title'] = title_elem.text.strip()
                
                return result
                
        except Exception as e:
            logger.error(f"Error checking Pokemon Center: {e}")
            return {'available': False, 'error': str(e)}

class WalmartMonitor(StoreMonitor):
    """Walmart specific monitor"""
    
    def __init__(self):
        super().__init__("Walmart")
        
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check Walmart availability"""
        url = product.get('urls', {}).get('walmart')
        if not url:
            return {'available': False, 'error': 'No Walmart URL'}
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            }
            
            async with session.get(url, headers=headers, timeout=30) as response:
                html = await response.text()
                
                selectors = {
                    'in_stock': '[data-testid="add-to-cart-button"]',
                    'out_of_stock': '[data-testid="out-of-stock-button"]',
                    'price': 'span.price-characteristic',
                    'original_price': 'span.price-was',
                    'title': 'h1.prod-ProductTitle',
                    'limited': 'span.limited-quantity'
                }
                
                result = await self.parse_html(html, selectors)
                
                # Walmart specific checks
                soup = BeautifulSoup(html, 'html.parser')
                
                # Check for third-party seller
                seller_elem = soup.find('span', text=re.compile('Sold by', re.I))
                if seller_elem:
                    seller_text = seller_elem.parent.text
                    if 'walmart' not in seller_text.lower():
                        result['third_party'] = True
                        result['seller'] = seller_text.replace('Sold by', '').strip()
                
                # Check for shipping info
                shipping_elem = soup.find('span', text=re.compile('shipping', re.I))
                if shipping_elem:
                    if 'free' in shipping_elem.text.lower():
                        result['free_shipping'] = True
                
                return result
                
        except Exception as e:
            logger.error(f"Error checking Walmart: {e}")
            return {'available': False, 'error': str(e)}

class TargetMonitor(StoreMonitor):
    """Target specific monitor with RedCard detection"""
    
    def __init__(self):
        super().__init__("Target")
        
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check Target availability"""
        url = product.get('urls', {}).get('target')
        if not url:
            return {'available': False, 'error': 'No Target URL'}
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            }
            
            async with session.get(url, headers=headers, timeout=30) as response:
                html = await response.text()
                
                selectors = {
                    'in_stock': 'button[data-test="shipItButton"]',
                    'out_of_stock': 'div[data-test="out-of-stock-message"]',
                    'price': 'div[data-test="product-price"]',
                    'original_price': 'div[data-test="product-price-reg"]',
                    'title': 'h1[data-test="product-title"]',
                    'limited': 'div[data-test="limited-availability"]'
                }
                
                result = await self.parse_html(html, selectors)
                
                # Target specific checks
                soup = BeautifulSoup(html, 'html.parser')
                
                # Check for store pickup
                pickup_elem = soup.find('button', {'data-test': 'orderPickupButton'})
                if pickup_elem and not pickup_elem.get('disabled'):
                    result['store_pickup'] = True
                
                # Check for RedCard price
                redcard_elem = soup.find('div', text=re.compile('RedCard', re.I))
                if redcard_elem:
                    redcard_price = re.search(r'\$[\d.]+', redcard_elem.text)
                    if redcard_price:
                        result['redcard_price'] = redcard_price.group()
                
                # Check quantity limits
                limit_elem = soup.find('div', text=re.compile('limit', re.I))
                if limit_elem:
                    limit_match = re.search(r'limit (\d+)', limit_elem.text.lower())
                    if limit_match:
                        result['purchase_limit'] = int(limit_match.group(1))
                
                return result
                
        except Exception as e:
            logger.error(f"Error checking Target: {e}")
            return {'available': False, 'error': str(e)}

class BestBuyMonitor(StoreMonitor):
    """Best Buy specific monitor"""
    
    def __init__(self):
        super().__init__("Best Buy")
        
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check Best Buy availability"""
        url = product.get('urls', {}).get('bestbuy')
        if not url:
            return {'available': False, 'error': 'No Best Buy URL'}
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            }
            
            async with session.get(url, headers=headers, timeout=30) as response:
                html = await response.text()
                
                selectors = {
                    'in_stock': 'button[data-button-state="ADD_TO_CART"]',
                    'out_of_stock': 'button[data-button-state="SOLD_OUT"]',
                    'price': 'div.pricing-price__regular-price span',
                    'original_price': 'div.pricing-price__savings-regular-price span',
                    'title': 'div.sku-title h1',
                    'limited': 'div.fulfillment-fulfillment-summary span'
                }
                
                result = await self.parse_html(html, selectors)
                
                # Best Buy specific checks
                soup = BeautifulSoup(html, 'html.parser')
                
                # Check for store pickup
                pickup_elem = soup.find('button', text=re.compile('Store Pickup', re.I))
                if pickup_elem and 'disabled' not in str(pickup_elem.get('class', [])):
                    result['store_pickup'] = True
                
                # Check for member pricing
                member_elem = soup.find('div', text=re.compile('My Best Buy', re.I))
                if member_elem:
                    member_price = re.search(r'\$[\d.]+', member_elem.text)
                    if member_price:
                        result['member_price'] = member_price.group()
                
                # Check for open box
                openbox_elem = soup.find('a', text=re.compile('Open-Box', re.I))
                if openbox_elem:
                    result['open_box_available'] = True
                
                return result
                
        except Exception as e:
            logger.error(f"Error checking Best Buy: {e}")
            return {'available': False, 'error': str(e)}

class GameStopMonitor(StoreMonitor):
    """GameStop specific monitor with PowerUp Rewards detection"""
    
    def __init__(self):
        super().__init__("GameStop")
        
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check GameStop availability"""
        url = product.get('urls', {}).get('gamestop')
        if not url:
            return {'available': False, 'error': 'No GameStop URL'}
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            }
            
            async with session.get(url, headers=headers, timeout=30) as response:
                html = await response.text()
                
                selectors = {
                    'in_stock': 'button.add-to-cart',
                    'out_of_stock': 'button.add-to-cart:disabled',
                    'price': 'span.product-price',
                    'original_price': 'span.product-price-original',
                    'title': 'h1.product-name',
                    'limited': 'div.availability-message'
                }
                
                result = await self.parse_html(html, selectors)
                
                # GameStop specific checks
                soup = BeautifulSoup(html, 'html.parser')
                
                # Check for PowerUp Rewards price
                powerup_elem = soup.find('div', class_='powerup-rewards-price')
                if powerup_elem:
                    powerup_price = re.search(r'\$[\d.]+', powerup_elem.text)
                    if powerup_price:
                        result['powerup_price'] = powerup_price.group()
                
                # Check for pre-order
                preorder_elem = soup.find('button', text=re.compile('Pre-Order', re.I))
                if preorder_elem:
                    result['preorder'] = True
                    result['available'] = True
                
                # Check store availability
                store_avail = soup.find('button', text=re.compile('Check Availability', re.I))
                if store_avail and 'disabled' not in str(store_avail.get('class', [])):
                    result['check_stores'] = True
                
                # Check for trade-in value
                tradein_elem = soup.find('div', text=re.compile('Trade-In', re.I))
                if tradein_elem:
                    tradein_value = re.search(r'\$[\d.]+', tradein_elem.text)
                    if tradein_value:
                        result['trade_in_value'] = tradein_value.group()
                
                return result
                
        except Exception as e:
            logger.error(f"Error checking GameStop: {e}")
            return {'available': False, 'error': str(e)}

class AmazonMonitor(StoreMonitor):
    """Amazon specific monitor (requires special handling)"""
    
    def __init__(self):
        super().__init__("Amazon")
        self.requires_special_handling = True
        
    async def check_availability(self, product: Dict, session: aiohttp.ClientSession) -> Dict:
        """Check Amazon availability - Note: Amazon has strong anti-bot measures"""
        url = product.get('urls', {}).get('amazon')
        if not url:
            return {'available': False, 'error': 'No Amazon URL'}
        
        # Amazon requires more sophisticated methods
        # This is a simplified version
        logger.warning("Amazon monitoring requires special handling due to anti-bot measures")
        
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate, br',
                'DNT': '1',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
            
            # Note: This likely won't work without additional measures
            async with session.get(url, headers=headers, timeout=30) as response:
                if response.status == 503:
                    return {'available': False, 'error': 'Amazon bot detection triggered'}
                
                html = await response.text()
                
                # Basic parsing - Amazon's structure changes frequently
                soup = BeautifulSoup(html, 'html.parser')
                
                result = {
                    'available': False,
                    'price': None,
                    'title': None,
                    'store': 'Amazon',
                    'requires_captcha': 'captcha' in html.lower()
                }
                
                # Check for add to cart button
                add_to_cart = soup.find('input', {'id': 'add-to-cart-button'})
                if add_to_cart:
                    result['available'] = True
                
                # Check for price
                price_elem = soup.find('span', class_='a-price-whole')
                if price_elem:
                    result['price'] = '$' + price_elem.text.strip()
                
                # Check for title
                title_elem = soup.find('span', {'id': 'productTitle'})
                if title_elem:
                    result['title'] = title_elem.text.strip()
                
                # Check if sold by Amazon
                seller_elem = soup.find('a', {'id': 'sellerProfileTriggerId'})
                if seller_elem:
                    result['seller'] = seller_elem.text.strip()
                    result['sold_by_amazon'] = 'amazon' in seller_elem.text.lower()
                
                return result
                
        except Exception as e:
            logger.error(f"Error checking Amazon: {e}")
            return {'available': False, 'error': str(e)}

class MonitorManager:
    """Manages all store monitors"""
    
    def __init__(self):
        self.monitors = {
            'pokemoncenter': PokemonCenterMonitor(),
            'walmart': WalmartMonitor(),
            'target': TargetMonitor(),
            'bestbuy': BestBuyMonitor(),
            'gamestop': GameStopMonitor(),
            'amazon': AmazonMonitor()
        }
        self.session = None
        
    async def check_product(self, product: Dict) -> Dict[str, Dict]:
        """Check product across all enabled stores"""
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        results = {}
        
        for store_key, monitor in self.monitors.items():
            if store_key in product.get('urls', {}):
                try:
                    result = await monitor.check_availability(product, self.session)
                    results[store_key] = result
                    
                    # Log availability
                    if result.get('available'):
                        logger.info(f"✅ {product['name']} available at {store_key}")
                        if result.get('price'):
                            logger.info(f"   Price: {result['price']}")
                    
                    # Add delay between stores
                    await asyncio.sleep(2)
                    
                except Exception as e:
                    logger.error(f"Error checking {store_key}: {e}")
                    results[store_key] = {'available': False, 'error': str(e)}
        
        return results
    
    async def cleanup(self):
        """Cleanup resources"""
        if self.session:
            await self.session.close()