# PatternStocks Bot

A production-ready Telegram bot that automates chart pattern detection in US stocks. Save hours of daily scanning work with AI-powered pattern recognition.

## Features

- **14 Pattern Detection Strategies** - Head & Shoulders, Double Top/Bottom, Bull Flag, Cup & Handle, and more
- **Smart Watchlist System** - Users manage their own watchlists, bot only scans stocks being watched
- **Pattern Validation Tracking** - Monitor if detected patterns play out as expected
- **Expected Behavior Insights** - Bullish/bearish direction with typical movement ranges
- **Subscription System** - Free tier (5 alerts/month) + Premium (unlimited)
- **Market Intelligence** - NYSE/NASDAQ hours awareness, holiday detection, data staleness checks

## Quick Deploy to Railway

### 1. Fork/Clone Repository

```bash
git clone https://github.com/yourusername/pattern-alert-bot.git
cd pattern-alert-bot
```

### 2. Create Railway Project

1. Go to [Railway.app](https://railway.app)
2. Click "New Project" → "Deploy from GitHub repo"
3. Select your repository

### 3. Add Environment Variables

In Railway dashboard, go to **Variables** and add:

| Variable | Description |
|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | From @BotFather |
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key |
| `ADMIN_CHAT_ID` | Your Telegram user ID |
| `POLAR_ACCESS_TOKEN` | From polar.sh -> Settings |
| `POLAR_ORGANIZATION_ID` | Your Polar organization ID |

### 4. Deploy

Railway will automatically:
- Detect Python project
- Install dependencies from `requirements.txt`
- Run `python run_bot.py` (from Procfile)

## Bot Commands

| Command | Description |
|---------|-------------|
| `/start` | Register and get started |
| `/watchlist` | View your stock watchlist |
| `/watch AAPL NVDA` | Add stocks to watchlist |
| `/unwatch AAPL` | Remove from watchlist |
| `/subscribe` | Upgrade to premium |
| `/status` | Check subscription & alerts |
| `/history` | View alert history |
| `/patterns` | List available patterns |
| `/stop` | Pause notifications |
| `/resume` | Resume notifications |

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Telegram Bot Layer                       │
│          /start /watchlist /subscribe /status               │
└─────────────────────────┬───────────────────────────────────┘
                          │
    ┌─────────────────────┼─────────────────────┐
    │                     │                     │
    ▼                     ▼                     ▼
┌────────────┐    ┌──────────────┐    ┌────────────────┐
│  Watchlist │    │   Payment    │    │    Admin       │
│  Manager   │    │   Handler    │    │   Commands     │
└─────┬──────┘    └──────────────┘    └────────────────┘
      │
      ▼
┌─────────────────────────────────────────────────────────────┐
│              Smart Scanner (APScheduler)                    │
│    4x daily: 9:35 AM, 10:30 AM, 1:00 PM, 3:30 PM ET        │
│    Only scans stocks in user watchlists (deduplicated)      │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                Alert Dispatcher                             │
│    Sends alerts only to users watching that stock           │
│    Respects subscription tier & free tier limits            │
└─────────────────────────┬───────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                  Supabase Database                          │
│    users | subscriptions | watchlists | alerts | stocks     │
└─────────────────────────────────────────────────────────────┘
```

## Project Structure

```
├── bot/
│   ├── app.py              # Main bot application
│   ├── handlers/
│   │   ├── commands.py     # User commands
│   │   ├── watchlist.py    # Watchlist management
│   │   ├── payments.py     # Subscription payments
│   │   └── admin.py        # Admin commands
│   └── services/
│       ├── alert_dispatcher.py  # Alert sending
│       └── subscription.py      # Subscription logic
├── scheduler/
│   └── jobs.py             # APScheduler jobs (4 daily scans)
├── alerts/
│   └── scanner.py          # Pattern detection engine
├── framework/
│   ├── backtester.py       # VectorBT backtesting
│   ├── monte_carlo.py      # Robustness validation
│   ├── var_calculator.py   # Risk metrics
│   └── market_calendar.py  # NYSE/NASDAQ hours
├── strategies/
│   └── ported/             # 14 pattern strategies
├── database/
│   └── client.py           # Supabase client
├── config.py               # Configuration
├── run_bot.py              # Entry point
├── requirements.txt        # Dependencies
├── Procfile               # Railway process
└── railway.toml           # Railway config
```

## Scheduled Jobs

| Job | Time (ET) | Description |
|-----|-----------|-------------|
| Post-open scan | 9:35 AM | 5 mins after market open |
| Mid-morning scan | 10:30 AM | Mid-morning patterns |
| Midday scan | 1:00 PM | Lunch reversal patterns |
| Pre-close scan | 3:30 PM | 30 mins before close |
| Renewal reminders | 10:00 AM | 3-day expiry notice |
| Daily summary | 5:00 PM | Admin stats report |
| Monthly reset | 1st 00:01 | Reset free tier counters |

## Local Development

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Install dependencies
pip install -r requirements.txt

# Copy environment variables
cp .env.example .env
# Edit .env with your values

# Run bot
python run_bot.py
```

## Cost Estimate

| Service | Cost |
|---------|------|
| Railway | ~$5-10/month |
| Supabase | Free tier |
| Telegram API | Free |
| yfinance | Free |
| **Total** | **~$5-10/month** |

Break-even: 1 premium subscriber (99 SAR ≈ $26)

## Support

- Issues: GitHub Issues
- Telegram: @PatternAlertSupport

---

**Version**: 2.0.0
**Last Updated**: January 2026
**Status**: Production Ready
# Deployment trigger - All critical bugs fixed
