"""
Advanced Twitter monitoring module for Pokemon restocks
Includes real-time streaming and intelligent filtering
"""

import tweepy
import asyncio
import re
import logging
from typing import List, Dict, Set, Optional
from datetime import datetime, timedelta
import json

logger = logging.getLogger(__name__)

class PokemonTwitterStream(tweepy.StreamingClient):
    """Real-time Twitter stream for Pokemon restock alerts"""
    
    def __init__(self, bearer_token: str, discord_callback):
        super().__init__(bearer_token)
        self.discord_callback = discord_callback
        self.processed_tweets = set()
        self.priority_keywords = {
            'ultra_high': ['charizard upc', 'special delivery', 'staff promo'],
            'high': ['booster box', 'elite trainer box', 'etb', 'premium collection'],
            'medium': ['collection box', 'tin', 'battle deck'],
            'low': ['single pack', 'theme deck', 'accessories']
        }
        
    def on_tweet(self, tweet):
        """Handle incoming tweet"""
        try:
            # Skip if already processed
            if tweet.id in self.processed_tweets:
                return
            
            self.processed_tweets.add(tweet.id)
            
            # Analyze tweet
            analysis = self.analyze_tweet(tweet)
            
            if analysis['is_restock']:
                # Send to Discord
                asyncio.create_task(
                    self.discord_callback(analysis)
                )
                logger.info(f"Restock tweet detected: {tweet.id}")
            
            # Cleanup old tweets (keep last 1000)
            if len(self.processed_tweets) > 1000:
                self.processed_tweets = set(list(self.processed_tweets)[-1000:])
                
        except Exception as e:
            logger.error(f"Error processing tweet: {e}")
    
    def analyze_tweet(self, tweet) -> Dict:
        """Analyze tweet for Pokemon restock information"""
        text_lower = tweet.text.lower()
        
        analysis = {
            'tweet_id': tweet.id,
            'text': tweet.text,
            'author_id': tweet.author_id,
            'created_at': tweet.created_at,
            'is_restock': False,
            'priority': 'low',
            'product_type': None,
            'store': None,
            'price': None,
            'urls': [],
            'confidence': 0
        }
        
        # Check for restock indicators
        restock_indicators = [
            'in stock', 'available', 'restock', 'live', 'go go go',
            'hurry', 'back in stock', 'available now', 'just dropped'
        ]
        
        confidence = 0
        for indicator in restock_indicators:
            if indicator in text_lower:
                confidence += 20
        
        # Check for Pokemon keywords
        pokemon_keywords = ['pokemon', 'pokémon', 'tcg', 'trading card']
        for keyword in pokemon_keywords:
            if keyword in text_lower:
                confidence += 30
        
        # Determine priority
        for priority, keywords in self.priority_keywords.items():
            if any(kw in text_lower for kw in keywords):
                analysis['priority'] = priority
                confidence += 10
                break
        
        # Extract store
        stores = {
            'walmart': ['walmart.com', 'walmart'],
            'target': ['target.com', 'target'],
            'bestbuy': ['bestbuy.com', 'best buy'],
            'gamestop': ['gamestop.com', 'gamestop'],
            'pokemoncenter': ['pokemoncenter.com', 'pokemon center'],
            'amazon': ['amazon.com', 'amzn.to']
        }
        
        for store, patterns in stores.items():
            if any(pattern in text_lower for pattern in patterns):
                analysis['store'] = store
                confidence += 15
                break
        
        # Extract price
        price_match = re.search(r'\$(\d+\.?\d*)', tweet.text)
        if price_match:
            analysis['price'] = price_match.group(0)
            confidence += 5
        
        # Extract URLs
        if hasattr(tweet, 'entities') and tweet.entities:
            if 'urls' in tweet.entities:
                analysis['urls'] = [
                    url.get('expanded_url', url.get('url', ''))
                    for url in tweet.entities['urls']
                ]
                confidence += 10
        
        # Determine if it's a restock
        analysis['confidence'] = min(confidence, 100)
        analysis['is_restock'] = confidence >= 50
        
        return analysis
    
    def on_errors(self, errors):
        """Handle stream errors"""
        logger.error(f"Twitter stream error: {errors}")

class TwitterMonitorEnhanced:
    """Enhanced Twitter monitoring with multiple strategies"""
    
    def __init__(self, config):
        self.config = config
        self.api = None
        self.client = None
        self.stream = None
        self.setup_clients()
        
        # Tracking
        self.tweet_cache = {}
        self.url_cache = set()
        self.notification_cooldown = {}
        
    def setup_clients(self):
        """Setup Twitter API clients"""
        try:
            # API v1.1 for certain features
            auth = tweepy.OAuthHandler(
                self.config['api_key'],
                self.config['api_secret']
            )
            auth.set_access_token(
                self.config['access_token'],
                self.config['access_secret']
            )
            self.api = tweepy.API(auth)
            
            # API v2 client
            self.client = tweepy.Client(
                bearer_token=self.config['bearer_token'],
                consumer_key=self.config['api_key'],
                consumer_secret=self.config['api_secret'],
                access_token=self.config['access_token'],
                access_token_secret=self.config['access_secret']
            )
            
            logger.info("Twitter clients initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize Twitter clients: {e}")
    
    async def start_stream(self, discord_callback):
        """Start real-time Twitter stream"""
        try:
            # Create stream
            self.stream = PokemonTwitterStream(
                self.config['bearer_token'],
                discord_callback
            )
            
            # Add rules for filtering
            rules = []
            
            # Add account-based rules
            for account in self.config['accounts']:
                rules.append(f"from:{account}")
            
            # Add keyword rules
            pokemon_keywords = [
                "pokemon restock",
                "pokemon in stock",
                "pokemon tcg available",
                "elite trainer box live",
                "booster box available"
            ]
            
            for keyword in pokemon_keywords:
                rules.append(keyword)
            
            # Combine rules
            combined_rule = " OR ".join(rules[:25])  # Twitter limit
            
            # Add rule to stream
            self.stream.add_rules(
                tweepy.StreamRule(combined_rule)
            )
            
            # Start streaming
            self.stream.filter(threaded=True)
            
            logger.info("Twitter stream started")
            
        except Exception as e:
            logger.error(f"Failed to start Twitter stream: {e}")
    
    async def check_accounts_batch(self) -> List[Dict]:
        """Batch check monitored accounts"""
        notifications = []
        
        if not self.client:
            return notifications
        
        try:
            for account in self.config['accounts']:
                # Check cooldown
                if account in self.notification_cooldown:
                    if datetime.now() < self.notification_cooldown[account]:
                        continue
                
                # Get user
                user = self.client.get_user(username=account)
                if not user.data:
                    continue
                
                # Get recent tweets
                tweets = self.client.get_users_tweets(
                    user.data.id,
                    max_results=10,
                    tweet_fields=['created_at', 'entities', 'public_metrics'],
                    exclude=['retweets']
                )
                
                if not tweets.data:
                    continue
                
                for tweet in tweets.data:
                    # Check if new
                    if tweet.id in self.tweet_cache:
                        continue
                    
                    self.tweet_cache[tweet.id] = {
                        'text': tweet.text,
                        'created_at': tweet.created_at,
                        'metrics': tweet.public_metrics
                    }
                    
                    # Analyze for Pokemon content
                    if self.is_pokemon_restock(tweet):
                        notification = self.create_notification(tweet, account)
                        notifications.append(notification)
                        
                        # Set cooldown
                        self.notification_cooldown[account] = \
                            datetime.now() + timedelta(minutes=5)
            
            # Cleanup cache
            self.cleanup_cache()
            
        except Exception as e:
            logger.error(f"Error in batch account check: {e}")
        
        return notifications
    
    def is_pokemon_restock(self, tweet) -> bool:
        """Determine if tweet is about Pokemon restock"""
        text_lower = tweet.text.lower()
        
        # Must have Pokemon reference
        if not any(kw in text_lower for kw in ['pokemon', 'pokémon', 'tcg']):
            return False
        
        # Check for restock indicators
        restock_terms = [
            'in stock', 'available', 'restock', 'live now',
            'back in stock', 'just dropped', 'go go go'
        ]
        
        return any(term in text_lower for term in restock_terms)
    
    def create_notification(self, tweet, account: str) -> Dict:
        """Create notification from tweet"""
        urls = []
        if hasattr(tweet, 'entities') and tweet.entities:
            if 'urls' in tweet.entities:
                urls = [u['expanded_url'] for u in tweet.entities['urls']]
        
        # Extract product and store info
        info = self.extract_info(tweet.text)
        
        return {
            'source': 'twitter',
            'account': account,
            'tweet_id': tweet.id,
            'text': tweet.text,
            'urls': urls,
            'created_at': tweet.created_at,
            'metrics': tweet.public_metrics if hasattr(tweet, 'public_metrics') else {},
            'product_info': info
        }
    
    def extract_info(self, text: str) -> Dict:
        """Extract product and store information from text"""
        info = {
            'product_type': None,
            'set_name': None,
            'store': None,
            'price': None,
            'msrp': None
        }
        
        text_lower = text.lower()
        
        # Product types
        products = {
            'Elite Trainer Box': ['elite trainer', 'etb'],
            'Booster Box': ['booster box', '36 pack', '36-pack'],
            'Collection Box': ['collection box', 'collection'],
            'Ultra Premium Collection': ['ultra premium', 'upc'],
            'Booster Bundle': ['booster bundle', 'bundle'],
            'Battle Stadium': ['battle stadium'],
            'V Box': ['v box', 'vmax box', 'vstar box']
        }
        
        for product, patterns in products.items():
            if any(p in text_lower for p in patterns):
                info['product_type'] = product
                break
        
        # Set names
        sets = [
            'Crown Zenith', 'Silver Tempest', 'Lost Origin',
            'Astral Radiance', 'Brilliant Stars', 'Fusion Strike',
            'Evolving Skies', 'Chilling Reign', 'Battle Styles',
            'Shining Fates', 'Vivid Voltage', 'Champions Path',
            'Darkness Ablaze', 'Rebel Clash', 'Sword Shield',
            'Scarlet Violet', 'Paldea Evolved', 'Obsidian Flames',
            'Paradox Rift', '151', 'Temporal Forces'
        ]
        
        for set_name in sets:
            if set_name.lower() in text_lower:
                info['set_name'] = set_name
                break
        
        # Store detection
        stores = {
            'walmart': ['walmart.com', 'walmart'],
            'target': ['target.com', 'target'],
            'bestbuy': ['bestbuy.com', 'best buy'],
            'gamestop': ['gamestop.com', 'gamestop'],
            'pokemoncenter': ['pokemoncenter.com', 'pokemon center'],
            'amazon': ['amazon.com', 'amzn.to', 'amazon']
        }
        
        for store, patterns in stores.items():
            if any(p in text_lower for p in patterns):
                info['store'] = store
                break
        
        # Price extraction
        price_match = re.search(r'\$(\d+\.?\d*)', text)
        if price_match:
            info['price'] = float(price_match.group(1))
        
        # MSRP detection
        msrp_match = re.search(r'msrp[:\s]*\$?(\d+\.?\d*)', text_lower)
        if msrp_match:
            info['msrp'] = float(msrp_match.group(1))
        
        return info
    
    def cleanup_cache(self):
        """Clean up old cached data"""
        # Keep only last 1000 tweets
        if len(self.tweet_cache) > 1000:
            sorted_tweets = sorted(
                self.tweet_cache.items(),
                key=lambda x: x[1]['created_at']
            )
            self.tweet_cache = dict(sorted_tweets[-1000:])
        
        # Clean cooldowns
        now = datetime.now()
        self.notification_cooldown = {
            k: v for k, v in self.notification_cooldown.items()
            if v > now
        }
    
    async def search_recent(self, query: str) -> List[Dict]:
        """Search recent tweets for specific products"""
        results = []
        
        if not self.client:
            return results
        
        try:
            tweets = self.client.search_recent_tweets(
                query=query,
                max_results=20,
                tweet_fields=['created_at', 'entities', 'author_id']
            )
            
            if tweets.data:
                for tweet in tweets.data:
                    if self.is_pokemon_restock(tweet):
                        results.append({
                            'tweet_id': tweet.id,
                            'text': tweet.text,
                            'created_at': tweet.created_at
                        })
        
        except Exception as e:
            logger.error(f"Error searching tweets: {e}")
        
        return results