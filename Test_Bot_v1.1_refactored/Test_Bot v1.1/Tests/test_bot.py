"""
Comprehensive testing suite for Pokemon Restock Bot
"""

import pytest
import asyncio
import json
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from datetime import datetime
import aiohttp

# Import modules to test
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils import PriceUtils, ProductUtils, URLUtils, NotificationUtils
from store_monitor import WalmartMonitor, TargetMonitor, PokemonCenterMonitor
from twitter_monitor import TwitterMonitorEnhanced
from security_monitor import SecurityMonitorAdvanced

# ==================== FIXTURES ====================

@pytest.fixture
def sample_product():
    """Sample product for testing"""
    return {
        "name": "Pokemon Crown Zenith Elite Trainer Box",
        "type": "ETB",
        "priority": 9,
        "msrp": 59.99,
        "urls": {
            "walmart": "https://walmart.com/ip/test/123456",
            "target": "https://target.com/p/test/-/A-123456",
            "pokemoncenter": "https://pokemoncenter.com/product/test"
        },
        "api_ids": {
            "walmart": "123456",
            "target": "654321"
        }
    }

@pytest.fixture
def mock_session():
    """Mock aiohttp session"""
    session = AsyncMock(spec=aiohttp.ClientSession)
    return session

@pytest.fixture
def mock_response():
    """Mock aiohttp response"""
    response = AsyncMock()
    response.status = 200
    response.headers = {'content-type': 'text/html'}
    return response

# ==================== PRICE UTILS TESTS ====================

class TestPriceUtils:
    def test_extract_price(self):
        """Test price extraction from strings"""
        assert PriceUtils.extract_price("$59.99") == 59.99
        assert PriceUtils.extract_price("Price: $100.00") == 100.00
        assert PriceUtils.extract_price("1,234.56") == 1234.56
        assert PriceUtils.extract_price("invalid") is None
    
    def test_format_price(self):
        """Test price formatting"""
        assert PriceUtils.format_price(59.99) == "$59.99"
        assert PriceUtils.format_price(100) == "$100.00"
    
    def test_calculate_discount(self):
        """Test discount calculation"""
        assert PriceUtils.calculate_discount(40, 50) == 20.0
        assert PriceUtils.calculate_discount(75, 100) == 25.0
        assert PriceUtils.calculate_discount(100, 0) == 0
    
    def test_is_good_deal(self):
        """Test deal detection"""
        assert PriceUtils.is_good_deal(40, 50) == True  # 20% off
        assert PriceUtils.is_good_deal(45, 50) == False  # 10% off
        assert PriceUtils.is_good_deal(35, 50, 0.75) == True  # 30% off

# ==================== PRODUCT UTILS TESTS ====================

class TestProductUtils:
    def test_extract_product_info(self):
        """Test product information extraction"""
        text = "Pokemon Crown Zenith Elite Trainer Box"
        info = ProductUtils.extract_product_info(text)
        
        assert info['set_name'] == 'Crown Zenith'
        assert info['product_type'] == 'Elite Trainer Box'
    
    def test_validate_pokemon_product(self):
        """Test Pokemon product validation"""
        assert ProductUtils.validate_pokemon_product("Pokemon cards") == True
        assert ProductUtils.validate_pokemon_product("Charizard VMAX") == True
        assert ProductUtils.validate_pokemon_product("Random product") == False
    
    def test_get_product_priority(self):
        """Test priority calculation"""
        info = {
            'product_type': 'Ultra Premium Collection',
            'set_name': 'Crown Zenith'
        }
        assert ProductUtils.get_product_priority(info) == 10

# ==================== URL UTILS TESTS ====================

class TestURLUtils:
    def test_extract_store_from_url(self):
        """Test store extraction from URL"""
        assert URLUtils.extract_store_from_url("https://walmart.com/ip/test") == "walmart"
        assert URLUtils.extract_store_from_url("https://target.com/p/test") == "target"
        assert URLUtils.extract_store_from_url("https://random.com") is None
    
    def test_clean_url(self):
        """Test URL cleaning"""
        url = "https://walmart.com/product?utm_source=test&ref=123#section"
        cleaned = URLUtils.clean_url(url)
        assert "utm_source" not in cleaned
        assert "ref=" not in cleaned
        assert "#" not in cleaned
    
    def test_is_valid_product_url(self):
        """Test product URL validation"""
        assert URLUtils.is_valid_product_url("https://walmart.com/ip/test/123") == True
        assert URLUtils.is_valid_product_url("https://target.com/p/test/-/A-123") == True
        assert URLUtils.is_valid_product_url("https://walmart.com/browse/") == False
    
    def test_extract_product_id(self):
        """Test product ID extraction"""
        assert URLUtils.extract_product_id("https://walmart.com/ip/test/123456", "walmart") == "123456"
        assert URLUtils.extract_product_id("https://target.com/p/test/-/A-654321", "target") == "654321"

# ==================== STORE MONITOR TESTS ====================

@pytest.mark.asyncio
class TestStoreMonitors:
    async def test_walmart_monitor(self, sample_product, mock_session, mock_response):
        """Test Walmart monitor"""
        monitor = WalmartMonitor()
        
        # Mock HTML response
        html = """
        <html>
            <button data-testid="add-to-cart-button">Add to Cart</button>
            <span class="price-characteristic">$49.99</span>
            <h1 class="prod-ProductTitle">Pokemon ETB</h1>
        </html>
        """
        mock_response.text = AsyncMock(return_value=html)
        mock_session.get = AsyncMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session.__aexit__ = AsyncMock()
        
        result = await monitor.check_availability(sample_product, mock_session)
        
        assert result['available'] == True
        assert result['price'] == "$49.99"
        assert "Pokemon" in result['title']
    
    async def test_pokemon_center_queue_detection(self, sample_product, mock_session, mock_response):
        """Test Pokemon Center queue detection"""
        monitor = PokemonCenterMonitor()
        
        # Mock queue response
        html = """
        <html>
            <div>You are in the waiting room</div>
        </html>
        """
        mock_response.text = AsyncMock(return_value=html)
        mock_session.get = AsyncMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session.__aexit__ = AsyncMock()
        
        result = await monitor.check_availability(sample_product, mock_session)
        
        assert result['available'] == False
        assert result.get('queue_active') == True
        assert monitor.queue_detected == True

# ==================== TWITTER MONITOR TESTS ====================

@pytest.mark.asyncio
class TestTwitterMonitor:
    def test_extract_info(self):
        """Test Twitter info extraction"""
        monitor = TwitterMonitorEnhanced({'accounts': []})
        
        text = "Pokemon Crown Zenith ETB available at Walmart for $49.99!"
        info = monitor.extract_info(text)
        
        assert info['product_type'] == 'Elite Trainer Box'
        assert info['store'] == 'walmart'
        assert info['price'] == 49.99
    
    def test_is_pokemon_restock(self):
        """Test Pokemon restock detection"""
        monitor = TwitterMonitorEnhanced({'accounts': []})
        
        class MockTweet:
            text = "Pokemon cards back in stock at Target!"
        
        assert monitor.is_pokemon_restock(MockTweet()) == True
        
        class MockTweet2:
            text = "Random tweet about something else"
        
        assert monitor.is_pokemon_restock(MockTweet2()) == False

# ==================== SECURITY MONITOR TESTS ====================

@pytest.mark.asyncio
class TestSecurityMonitor:
    async def test_cloudflare_detection(self, mock_session):
        """Test Cloudflare detection"""
        monitor = SecurityMonitorAdvanced()
        
        # Mock response with Cloudflare
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.headers = {'CF-RAY': '123456'}
        mock_response.text = AsyncMock(return_value="<html>Checking your browser</html>")
        
        mock_session.get = AsyncMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session.__aexit__ = AsyncMock()
        
        # Create fingerprint
        fingerprint = monitor.fingerprint_manager.generate_fingerprint(
            "https://test.com",
            mock_response,
            await mock_response.text()
        )
        
        assert fingerprint['anti_bot']['cloudflare'] == True
        assert fingerprint['anti_bot']['cloudflare_challenge'] == True

# ==================== NOTIFICATION TESTS ====================

class TestNotificationUtils:
    def test_format_discord_message(self, sample_product):
        """Test Discord message formatting"""
        availability = {
            'store': 'Walmart',
            'price': '$49.99',
            'original_price': '$59.99',
            'limited': True
        }
        
        message = NotificationUtils.format_discord_message(sample_product, availability)
        
        assert sample_product['name'] in message
        assert 'Walmart' in message
        assert '$49.99' in message
        assert 'Limited Quantity' in message
    
    def test_get_notification_emoji(self):
        """Test emoji selection"""
        assert NotificationUtils.get_notification_emoji('Booster Box', 10) == "🔥"
        assert NotificationUtils.get_notification_emoji('Elite Trainer Box', 5) == "🎁"
    
    def test_should_notify_everyone(self, sample_product):
        """Test @everyone notification logic"""
        availability = {'price': '$40.00'}
        
        # High priority product
        assert NotificationUtils.should_notify_everyone(sample_product, availability) == True
        
        # Low priority product
        sample_product['priority'] = 5
        assert NotificationUtils.should_notify_everyone(sample_product, availability) == False

# ==================== INTEGRATION TESTS ====================

@pytest.mark.asyncio
class TestIntegration:
    async def test_full_product_check_flow(self, sample_product, mock_session):
        """Test complete product checking flow"""
        from store_monitor import MonitorManager
        
        manager = MonitorManager()
        
        # Mock responses for all stores
        html = """
        <html>
            <button data-testid="add-to-cart-button">Add to Cart</button>
            <span class="price-characteristic">$49.99</span>
        </html>
        """
        
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value=html)
        
        mock_session.get = AsyncMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session.__aexit__ = AsyncMock()
        
        manager.session = mock_session
        
        results = await manager.check_product(sample_product)
        
        assert 'walmart' in results
        assert results['walmart']['available'] == True

# ==================== PERFORMANCE TESTS ====================

@pytest.mark.asyncio
class TestPerformance:
    async def test_concurrent_checks(self, sample_product):
        """Test concurrent product checks"""
        from store_monitor import MonitorManager
        
        manager = MonitorManager()
        
        # Create multiple products
        products = [sample_product.copy() for _ in range(10)]
        
        # Mock session
        mock_session = AsyncMock()
        mock_response = AsyncMock()
        mock_response.status = 200
        mock_response.text = AsyncMock(return_value="<html></html>")
        mock_session.get = AsyncMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session.__aexit__ = AsyncMock()
        
        manager.session = mock_session
        
        # Run concurrent checks
        start_time = asyncio.get_event_loop().time()
        tasks = [manager.check_product(p) for p in products]
        results = await asyncio.gather(*tasks)
        end_time = asyncio.get_event_loop().time()
        
        # Should complete reasonably quickly
        assert (end_time - start_time) < 30  # 30 seconds for 10 products
        assert len(results) == 10

# ==================== ERROR HANDLING TESTS ====================

@pytest.mark.asyncio
class TestErrorHandling:
    async def test_network_error_handling(self, sample_product, mock_session):
        """Test handling of network errors"""
        monitor = WalmartMonitor()
        
        # Mock network error
        mock_session.get = AsyncMock(side_effect=aiohttp.ClientError("Network error"))
        
        result = await monitor.check_availability(sample_product, mock_session)
        
        assert result['available'] == False
        assert 'error' in result
    
    async def test_parse_error_handling(self, sample_product, mock_session, mock_response):
        """Test handling of parsing errors"""
        monitor = WalmartMonitor()
        
        # Mock invalid HTML
        mock_response.text = AsyncMock(return_value="<invalid>html")
        mock_session.get = AsyncMock(return_value=mock_response)
        mock_session.__aenter__ = AsyncMock(return_value=mock_response)
        mock_session.__aexit__ = AsyncMock()
        
        result = await monitor.check_availability(sample_product, mock_session)
        
        assert result['available'] == False

# ==================== RUN TESTS ====================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--asyncio-mode=auto"])