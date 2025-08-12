# 🎮 Pokemon Restock Monitor Bot v3.0

A comprehensive Discord bot for monitoring Pokemon TCG product restocks across multiple retailers with Twitter integration, security monitoring, and advanced admin controls.

## 🌟 Key Features

### Core Monitoring
- **Multi-Store Support**: Monitors Walmart, Target, Best Buy, GameStop, Pokemon Center, and more
- **Official API Integration**: Uses official APIs when available for accurate data
- **Smart Scraping**: Falls back to web scraping with anti-detection measures
- **Priority System**: Prioritizes high-value products (Charizard UPC, Special Delivery, etc.)

### Twitter Integration
- **Real-time Monitoring**: Monitors popular Pokemon restock Twitter accounts
- **Keyword Tracking**: Tracks specific keywords like "pokemon restock", "elite trainer box"
- **Smart Filtering**: Filters out false positives and irrelevant tweets
- **Instant Alerts**: Sends Discord notifications for relevant Twitter posts

### Security Monitoring
- **Pokemon Center Detection**: Monitors backend changes on pokemoncenter.com
- **Anti-Bot Detection**: Detects Cloudflare, CAPTCHA, rate limiting
- **API Changes**: Tracks API endpoint modifications
- **Queue System Detection**: Alerts when queue systems are activated

### Discord Commands

#### Public Commands
- `!help` - Show all available commands
- `!status` - Check bot status
- `!products` - List monitored products
- `!stores` - List monitored stores
- `!latest` - Show latest notifications
- `!search <product>` - Search for a product
- `!alerts` - Check your alert settings
- `!twitter` - Show monitored Twitter accounts

#### Admin Commands (Restricted)
- `!add <product_json>` - Add product to monitor
- `!remove <product_name>` - Remove product
- `!pause` - Pause monitoring
- `!resume` - Resume monitoring
- `!force_check` - Force check all products
- `!security` - Check security status
- `!twitter_add <username>` - Add Twitter account
- `!twitter_remove <username>` - Remove Twitter account
- `!set_priority <product> <priority>` - Set product priority
- `!blacklist <store>` - Blacklist a store
- `!whitelist <store>` - Whitelist a store
- `!logs <lines>` - Show recent logs
- `!restart` - Restart the bot (Owner only)

## 📋 Prerequisites

- Python 3.8+
- Discord Bot Token
- Twitter API Keys (optional)
- Store API Keys (optional)

## 🚀 Installation

### 1. Clone the Repository
```bash
git clone https://github.com/yourusername/pokemon-restock-bot.git
cd pokemon-restock-bot
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Create a `.env` file in the root directory:

```env
# Discord Configuration (REQUIRED)
DISCORD_TOKEN=your_discord_bot_token
DISCORD_CHANNEL_ID=123456789012345678
DISCORD_ADMIN_CHANNEL_ID=987654321098765432
DISCORD_ADMIN_ROLE=PokemonAdmin
DISCORD_OWNER_ID=111111111111111111

# Twitter API (OPTIONAL but recommended)
TWITTER_BEARER_TOKEN=your_twitter_bearer_token
TWITTER_API_KEY=your_twitter_api_key
TWITTER_API_SECRET=your_twitter_api_secret
TWITTER_ACCESS_TOKEN=your_twitter_access_token
TWITTER_ACCESS_SECRET=your_twitter_access_secret

# Store APIs (OPTIONAL)
BESTBUY_API_KEY=your_bestbuy_api_key
WALMART_CLIENT_ID=your_walmart_client_id
WALMART_CLIENT_SECRET=your_walmart_client_secret
```

### 4. Configure Products
Edit `pokemon_products.json` to add products you want to monitor:

```json
{
  "name": "Pokemon Crown Zenith Elite Trainer Box",
  "type": "ETB",
  "priority": 9,
  "urls": {
    "walmart": "https://walmart.com/ip/...",
    "target": "https://target.com/p/..."
  },
  "api_ids": {
    "walmart": "123456789",
    "target": "987654321"
  }
}
```

### 5. Run the Bot
```bash
python main.py
```

## 🔧 Configuration Guide

### Discord Setup
1. Create a Discord Application at https://discord.com/developers/applications
2. Create a Bot and copy the token
3. Invite the bot to your server with appropriate permissions:
   - Send Messages
   - Embed Links
   - Mention Everyone
   - Manage Messages
   - Read Message History

### Twitter API Setup
1. Apply for Twitter Developer Account at https://developer.twitter.com
2. Create a Project and App
3. Generate all required tokens and keys
4. Add them to your `.env` file

### Store API Setup

#### Best Buy API
1. Register at https://developer.bestbuy.com
2. Create an application
3. Get your API key

#### Walmart API
1. Register at https://developer.walmart.com
2. Apply for affiliate or marketplace access
3. Get Client ID and Secret

## 🛡️ Security Features

### Anti-Detection Measures
- **Random User Agents**: Rotates browser user agents
- **Request Delays**: Human-like delays between requests
- **Cloudscraper Integration**: Bypasses Cloudflare protection
- **Session Management**: Maintains persistent sessions
- **Rate Limiting**: Respects site rate limits

### Backend Change Detection
The bot monitors for:
- Cloudflare challenges
- CAPTCHA implementation
- Rate limiting headers
- API endpoint changes
- JavaScript modifications
- Security header changes
- Queue system activation

## 📊 Monitoring Priority System

Products are prioritized on a scale of 1-10:

- **10 (Ultra High)**: Charizard UPC, Special Delivery promos
- **9 (Very High)**: Crown Zenith ETB, 151 Booster Boxes
- **8 (High)**: Premium Collections, Celebrations
- **7 (Medium-High)**: Regular ETBs, Booster Boxes
- **6 (Medium)**: Collection Boxes
- **5 (Low)**: Single packs, accessories

## 🐦 Twitter Accounts Monitored

Default accounts:
- @PokemonTCGDrops
- @PokemonCenter
- @PokeStockAlerts
- @TCGRestocks
- @wario64
- @Lunchables__

Add more using the `!twitter_add` command.

## 📈 Performance Optimization

### Resource Management
- Async/await for non-blocking operations
- Connection pooling for HTTP requests
- Efficient memory management with caching limits
- Automatic cleanup of old data

### Error Handling
- Exponential backoff for failed requests
- Automatic retry with tenacity
- Graceful degradation when APIs fail
- Comprehensive logging

## 🔍 Troubleshooting

### Common Issues

#### Bot Not Starting
- Verify Discord token is correct
- Check channel IDs are valid
- Ensure bot has proper permissions

#### No Notifications
- Check products are configured correctly
- Verify URLs are valid
- Check logs for errors
- Ensure monitoring is not paused

#### Twitter Not Working
- Verify all Twitter API keys
- Check API rate limits
- Ensure accounts exist

#### Security Alerts
- Review security monitor logs
- Check if sites have implemented new protections
- May need to update scraping logic

## 📝 Logs

Logs are stored in `pokemon_restock_bot.log` with rotation:
- Max size: 10MB
- Backup count: 5
- Format: timestamp - module - level - message

View logs using:
```bash
tail -f pokemon_restock_bot.log
```

Or use the Discord command:
```
!logs 50
```

## 🤝 Contributing

Contributions are welcome! Please:
1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Push to the branch
5. Open a Pull Request

## ⚖️ Legal Disclaimer

This bot is for educational purposes. Please:
- Respect website Terms of Service
- Don't overload servers
- Use official APIs when available
- Follow rate limiting guidelines
- Respect robots.txt files

## 📧 Support

For issues or questions:
- Open a GitHub issue
- Join our Discord server
- Contact via Twitter

## 🏆 Credits

- Discord.py for Discord integration
- Tweepy for Twitter API
- BeautifulSoup for HTML parsing
- Cloudscraper for anti-bot bypass
- Aiohttp for async HTTP requests

## 📄 License

MIT License - See LICENSE file for details

---

**Remember**: Gotta catch 'em all... when they're in stock! 🎮🔴⚪