"""
Configuration for Strategy Testing Framework
"""

import os
from dotenv import load_dotenv

# Load environment variables from parent .env (searches parent directories automatically)
load_dotenv()

# =====================================================
# SUPABASE CONFIGURATION
# =====================================================

SUPABASE_URL = os.getenv('SUPABASE_URL', '')
SUPABASE_SERVICE_ROLE_KEY = os.getenv('SUPABASE_SERVICE_ROLE_KEY', '')

if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    raise ValueError("Missing SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY in .env")

# =====================================================
# VALIDATION THRESHOLDS (USER REQUIREMENTS)
# =====================================================

# Win rate threshold for production deployment
MIN_WIN_RATE = 0.55  # 55%

# Minimum confidence score on signal (0.0 to 1.0)
MIN_CONFIDENCE = 0.8  # 80%

# Minimum Sharpe ratio (risk-adjusted return)
MIN_SHARPE = 1.0

# Maximum acceptable drawdown (negative value)
MAX_DRAWDOWN = -0.25  # -25%

# Minimum number of trades to validate statistically
MIN_TRADES = 30

# Minimum robustness score from Monte Carlo (0.0 to 1.0)
MIN_ROBUSTNESS = 0.6  # 60%

# Production readiness score threshold (0-100)
MIN_PRODUCTION_SCORE = 70.0

# =====================================================
# DATA CONFIGURATION
# =====================================================

# Years of daily historical data to backtest
DAILY_YEARS = 5

# Months of intraday historical data to backtest
INTRADAY_MONTHS = 3

# Number of Monte Carlo simulations
MONTE_CARLO_RUNS = 1000

# =====================================================
# BACKTESTING PARAMETERS
# =====================================================

# Initial cash for portfolio
INITIAL_CASH = 10000.0

# Trading commission as percentage (0.1% = 0.001)
COMMISSION = 0.001

# Slippage as percentage (0.05% = 0.0005)
SLIPPAGE = 0.0005

# Position size (1.0 = 100% of cash)
POSITION_SIZE = 1.0

# Hold period for auto-exit (days) - if strategy doesn't provide exit signals
HOLD_PERIOD = 10

# Stop Loss as percentage (e.g., 0.05 = 5% stop loss)
STOP_LOSS = 0.05  # 5%

# Take Profit as percentage (e.g., 0.10 = 10% take profit)
TAKE_PROFIT = 0.10  # 10%

# Enable/disable SL/TP (set to False to use time-based exit only)
USE_SL_TP = True

# =====================================================
# MONTE CARLO NOISE LEVELS
# =====================================================

# Different noise levels to test robustness
NOISE_LEVELS = [0.0, 0.01, 0.02, 0.05]  # 0%, 1%, 2%, 5%

# Bootstrap sample percentage
BOOTSTRAP_SAMPLE_PCT = 0.8

# =====================================================
# DATA STORAGE
# =====================================================

# Cache directory for historical data
CACHE_DIR = os.path.join(os.path.dirname(__file__), 'data', 'cache')

# Results directory
RESULTS_DIR = os.path.join(os.path.dirname(__file__), 'results')

# Create directories if they don't exist
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(RESULTS_DIR, exist_ok=True)

# =====================================================
# LOGGING
# =====================================================

LOG_LEVEL = 'INFO'
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'

# =====================================================
# TELEGRAM BOT CONFIGURATION
# =====================================================

# Telegram Bot (create via @BotFather)
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID', '')

# Admin chat ID(s) for notifications (comma-separated)
ADMIN_CHAT_ID = os.getenv('ADMIN_CHAT_ID', '')
ADMIN_CHAT_IDS = os.getenv('ADMIN_CHAT_IDS', ADMIN_CHAT_ID)

# Telegram Payments provider token (from @BotFather -> Payments)
TELEGRAM_PAYMENT_PROVIDER_TOKEN = os.getenv('TELEGRAM_PAYMENT_PROVIDER_TOKEN', '')

# =====================================================
# STRIPE CONFIGURATION (Alternative to Telegram Payments)
# =====================================================

STRIPE_SECRET_KEY = os.getenv('STRIPE_SECRET_KEY', '')
STRIPE_PUBLISHABLE_KEY = os.getenv('STRIPE_PUBLISHABLE_KEY', '')
STRIPE_WEBHOOK_SECRET = os.getenv('STRIPE_WEBHOOK_SECRET', '')

# =====================================================
# SUBSCRIPTION PRICING (SAR)
# =====================================================

PRICE_PREMIUM_MONTHLY = 99  # SAR
PRICE_PRO_MONTHLY = 199  # SAR
PRICE_PREMIUM_YEARLY = 990  # SAR (2 months free)

# Free tier limits
FREE_ALERTS_PER_MONTH = 5

# =====================================================
# SCHEDULER CONFIGURATION
# =====================================================

# Timezone for scheduling (US Eastern for market hours)
SCHEDULER_TIMEZONE = 'US/Eastern'

# Scan times (Eastern Time, Mon-Fri only)
SCAN_TIMES = [
    '09:35',  # Post-market-open (5 mins after)
    '10:30',  # Mid-morning
    '13:00',  # Midday
    '15:30',  # Pre-close (30 mins before)
]

# =====================================================
# EMAIL CONFIGURATION (Optional)
# =====================================================

SMTP_SERVER = os.getenv('SMTP_SERVER', '')
SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
SMTP_USERNAME = os.getenv('SMTP_USERNAME', '')
SMTP_PASSWORD = os.getenv('SMTP_PASSWORD', '')
ALERT_RECIPIENTS = [r.strip() for r in os.getenv('ALERT_RECIPIENTS', '').split(',') if r.strip()]

# =====================================================
# ALERT CONFIGURATION
# =====================================================

# Default watchlist for alerts (used if DB is empty)
DEFAULT_WATCHLIST = ['AAPL', 'NVDA', 'MSFT', 'GOOGL', 'AMZN', 'META', 'TSLA']

# Alert schedule time (market open) - for legacy scheduler
ALERT_TIME = '09:30'

# Minimum confidence for sending alerts
ALERT_MIN_CONFIDENCE = 0.68  # 68%

# Minimum robustness for sending alerts
ALERT_MIN_ROBUSTNESS = 0.60  # 60%
