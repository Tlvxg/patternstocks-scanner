"""
Structured Logging Utility for PattrenStocks Bot

Provides:
- Console logging with colors and timestamps
- File logging for errors (logs/error.log)
- Context information (file, function, line)
- Telegram admin notifications for critical errors (optional)
"""

import logging
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any
from functools import wraps

# ANSI color codes for console output
class Colors:
    RESET = '\033[0m'
    RED = '\033[91m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    MAGENTA = '\033[95m'
    CYAN = '\033[96m'
    GRAY = '\033[90m'
    BOLD = '\033[1m'


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colors for console output."""

    LEVEL_COLORS = {
        logging.DEBUG: Colors.GRAY,
        logging.INFO: Colors.GREEN,
        logging.WARNING: Colors.YELLOW,
        logging.ERROR: Colors.RED,
        logging.CRITICAL: Colors.BOLD + Colors.RED,
    }

    def format(self, record):
        # Add color based on level
        color = self.LEVEL_COLORS.get(record.levelno, Colors.RESET)

        # Format timestamp
        timestamp = datetime.fromtimestamp(record.created).strftime('%Y-%m-%d %H:%M:%S')

        # Get caller info
        caller_info = f"{record.filename}:{record.lineno}"

        # Build the message
        level_name = record.levelname.ljust(8)

        # Color the level name
        colored_level = f"{color}{level_name}{Colors.RESET}"

        # Format: [timestamp] LEVEL    [file:line] message
        formatted = f"{Colors.GRAY}[{timestamp}]{Colors.RESET} {colored_level} {Colors.CYAN}[{caller_info}]{Colors.RESET} {record.getMessage()}"

        # Add exception info if present
        if record.exc_info:
            formatted += f"\n{Colors.RED}{self.formatException(record.exc_info)}{Colors.RESET}"

        return formatted


class FileFormatter(logging.Formatter):
    """Formatter for file output (no colors)."""

    def format(self, record):
        timestamp = datetime.fromtimestamp(record.created).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        caller_info = f"{record.filename}:{record.funcName}:{record.lineno}"

        formatted = f"[{timestamp}] {record.levelname.ljust(8)} [{caller_info}] {record.getMessage()}"

        if record.exc_info:
            formatted += f"\n{self.formatException(record.exc_info)}"

        return formatted


class TelegramHandler(logging.Handler):
    """
    Handler that sends critical errors to Telegram admin.
    Only activates if ADMIN_CHAT_ID and TELEGRAM_BOT_TOKEN are set.
    """

    def __init__(self, bot_token: str = None, chat_id: str = None):
        super().__init__(level=logging.ERROR)
        self.bot_token = bot_token or os.getenv('TELEGRAM_BOT_TOKEN')
        self.chat_id = chat_id or os.getenv('ADMIN_CHAT_ID')
        self._last_message_time = 0
        self._rate_limit_seconds = 60  # Don't spam admin

    def emit(self, record):
        if not self.bot_token or not self.chat_id:
            return

        # Rate limiting
        import time
        current_time = time.time()
        if current_time - self._last_message_time < self._rate_limit_seconds:
            return

        try:
            import requests

            # Format error message
            timestamp = datetime.fromtimestamp(record.created).strftime('%Y-%m-%d %H:%M:%S')
            message = (
                f"*Bot Error Alert*\n\n"
                f"*Time:* `{timestamp}`\n"
                f"*Level:* `{record.levelname}`\n"
                f"*Location:* `{record.filename}:{record.lineno}`\n"
                f"*Function:* `{record.funcName}`\n\n"
                f"*Error:*\n```\n{record.getMessage()[:500]}\n```"
            )

            if record.exc_info:
                tb = ''.join(traceback.format_exception(*record.exc_info))
                message += f"\n*Traceback:*\n```\n{tb[:1000]}\n```"

            url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            requests.post(url, json={
                'chat_id': self.chat_id,
                'text': message,
                'parse_mode': 'Markdown'
            }, timeout=5)

            self._last_message_time = current_time

        except Exception:
            pass  # Don't let logging errors crash the bot


def setup_logging(
    name: str = 'patternstocks',
    level: int = logging.INFO,
    log_dir: str = 'logs',
    enable_telegram: bool = True
) -> logging.Logger:
    """
    Set up structured logging with console and file handlers.

    Args:
        name: Logger name
        level: Logging level
        log_dir: Directory for log files
        enable_telegram: Enable Telegram notifications for errors

    Returns:
        Configured logger
    """
    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # Avoid duplicate handlers
    if logger.handlers:
        return logger

    # Create logs directory
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # Console handler with colors
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(ColoredFormatter())
    logger.addHandler(console_handler)

    # File handler for errors only
    error_file = log_path / 'error.log'
    file_handler = logging.FileHandler(error_file, encoding='utf-8')
    file_handler.setLevel(logging.ERROR)
    file_handler.setFormatter(FileFormatter())
    logger.addHandler(file_handler)

    # All logs file (rotating)
    all_file = log_path / 'bot.log'
    all_handler = logging.FileHandler(all_file, encoding='utf-8')
    all_handler.setLevel(logging.DEBUG)
    all_handler.setFormatter(FileFormatter())
    logger.addHandler(all_handler)

    # Telegram handler for critical errors
    if enable_telegram and os.getenv('ADMIN_CHAT_ID'):
        telegram_handler = TelegramHandler()
        telegram_handler.setLevel(logging.CRITICAL)
        logger.addHandler(telegram_handler)

    return logger


def get_logger(name: str = None) -> logging.Logger:
    """
    Get a logger instance.

    Args:
        name: Logger name (defaults to 'patternstocks')

    Returns:
        Logger instance
    """
    if name:
        return logging.getLogger(f'patternstocks.{name}')
    return logging.getLogger('patternstocks')


def log_function_call(logger: logging.Logger = None):
    """
    Decorator to log function calls with arguments and results.

    Usage:
        @log_function_call()
        def my_function(arg1, arg2):
            ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            _logger = logger or get_logger(func.__module__)
            func_name = func.__name__

            # Log call
            _logger.debug(f"Calling {func_name} with args={args[:3]}..., kwargs={list(kwargs.keys())}")

            try:
                result = func(*args, **kwargs)
                _logger.debug(f"{func_name} returned successfully")
                return result
            except Exception as e:
                _logger.error(f"{func_name} raised {type(e).__name__}: {e}", exc_info=True)
                raise

        return wrapper
    return decorator


def log_async_function_call(logger: logging.Logger = None):
    """
    Decorator to log async function calls.
    """
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            _logger = logger or get_logger(func.__module__)
            func_name = func.__name__

            _logger.debug(f"Calling async {func_name}")

            try:
                result = await func(*args, **kwargs)
                _logger.debug(f"{func_name} completed successfully")
                return result
            except Exception as e:
                _logger.error(f"{func_name} raised {type(e).__name__}: {e}", exc_info=True)
                raise

        return wrapper
    return decorator


# Initialize default logger on module import
_default_logger = None

def init_default_logger():
    """Initialize the default logger if not already done."""
    global _default_logger
    if _default_logger is None:
        _default_logger = setup_logging()
    return _default_logger


# Convenience functions
def debug(msg: str, *args, **kwargs):
    init_default_logger().debug(msg, *args, **kwargs)

def info(msg: str, *args, **kwargs):
    init_default_logger().info(msg, *args, **kwargs)

def warning(msg: str, *args, **kwargs):
    init_default_logger().warning(msg, *args, **kwargs)

def error(msg: str, *args, **kwargs):
    init_default_logger().error(msg, *args, **kwargs)

def critical(msg: str, *args, **kwargs):
    init_default_logger().critical(msg, *args, **kwargs)
