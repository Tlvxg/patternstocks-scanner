"""
Historical Data Loader - Fetches and caches OHLCV data from yfinance
"""

import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import os
import pickle
import logging
from typing import List, Dict, Optional

import config

logger = logging.getLogger(__name__)


class DataLoader:
    """Load and cache historical OHLCV data from yfinance"""

    def __init__(self, cache_dir: Optional[str] = None):
        """
        Initialize DataLoader.

        Args:
            cache_dir: Directory to cache downloaded data (default: config.CACHE_DIR)
        """
        self.cache_dir = cache_dir or config.CACHE_DIR
        os.makedirs(self.cache_dir, exist_ok=True)
        logger.info(f"✅ DataLoader initialized with cache: {self.cache_dir}")

    def load_daily(self, symbol: str, years: int = 5) -> pd.DataFrame:
        """
        Load daily OHLCV data for the past N years.

        Args:
            symbol: Stock symbol (e.g., 'AAPL')
            years: Number of years of historical data (default: 5)

        Returns:
            DataFrame with columns: open, high, low, close, volume
            Index: DatetimeIndex
        """
        cache_key = f"{symbol}_daily_{years}y"

        # Try to load from cache
        cached_data = self._load_from_cache(cache_key)
        if cached_data is not None:
            logger.info(f"📂 Loaded {symbol} daily data from cache ({len(cached_data)} candles)")
            return cached_data

        try:
            # Download from yfinance
            logger.info(f"📥 Downloading {symbol} daily data from yfinance ({years} years)...")
            end = datetime.now()
            start = end - timedelta(days=years * 365)

            data = yf.download(symbol, start=start, end=end, progress=False)

            # Handle yfinance API inconsistency
            if isinstance(data, tuple):
                data = data[0]

            if data.empty:
                raise ValueError(f"No data returned for symbol {symbol}")

            # Flatten multi-level columns (yfinance returns tuples for single symbols)
            if isinstance(data.columns, pd.MultiIndex):
                # Take the first level of the MultiIndex (the price type)
                data.columns = [col[0] if isinstance(col, tuple) else col for col in data.columns]

            # Standardize column names (lowercase)
            data.columns = [str(c).lower() for c in data.columns]

            # Ensure required columns exist
            required_cols = ['open', 'high', 'low', 'close', 'volume']
            missing_cols = [col for col in required_cols if col not in data.columns]
            if missing_cols:
                raise ValueError(f"Missing columns: {missing_cols}")

            # Cache the data
            self._save_to_cache(cache_key, data)
            logger.info(f"✅ Downloaded {symbol}: {len(data)} candles ({data.index[0].date()} to {data.index[-1].date()})")

            return data

        except Exception as e:
            logger.error(f"❌ Failed to download {symbol}: {e}")
            raise

    def load_intraday(
        self,
        symbol: str,
        months: int = 3,
        interval: str = '5m'
    ) -> pd.DataFrame:
        """
        Load intraday OHLCV data.

        Note: yfinance limits intraday data to recent data (usually ~60 days).
        We download in chunks to get more history.

        Args:
            symbol: Stock symbol (e.g., 'AAPL')
            months: Approximate number of months to fetch
            interval: Interval ('1m', '5m', '15m', '30m', '60m')

        Returns:
            DataFrame with columns: open, high, low, close, volume
            Index: DatetimeIndex
        """
        cache_key = f"{symbol}_intraday_{months}m_{interval}"

        # Try to load from cache
        cached_data = self._load_from_cache(cache_key)
        if cached_data is not None:
            logger.info(f"📂 Loaded {symbol} intraday data from cache ({len(cached_data)} candles)")
            return cached_data

        try:
            logger.info(f"📥 Downloading {symbol} intraday data ({months}m, interval={interval})...")

            # yfinance intraday is limited, so we use "1mo", "3mo" periods
            period_map = {
                1: '1mo',
                3: '3mo',
                6: '6mo',
                12: '1y'
            }
            period = period_map.get(months, '3mo')

            data = yf.download(symbol, interval=interval, period=period, progress=False)

            # Handle yfinance API inconsistency
            if isinstance(data, tuple):
                data = data[0]

            if data.empty:
                raise ValueError(f"No intraday data returned for {symbol}")

            # Flatten multi-level columns
            if isinstance(data.columns, pd.MultiIndex):
                data.columns = [col[0] if isinstance(col, tuple) else col for col in data.columns]

            # Standardize column names
            data.columns = [str(c).lower() for c in data.columns]

            # Cache the data
            self._save_to_cache(cache_key, data)
            logger.info(f"✅ Downloaded {symbol} intraday: {len(data)} candles")

            return data

        except Exception as e:
            logger.error(f"❌ Failed to download intraday {symbol}: {e}")
            raise

    def load_multi_symbol(
        self,
        symbols: List[str],
        daily: bool = True,
        years: int = 5,
        intraday: bool = False,
        months: int = 3
    ) -> Dict[str, pd.DataFrame]:
        """
        Load data for multiple stocks.

        Args:
            symbols: List of stock symbols
            daily: Whether to load daily data
            years: Years of daily data
            intraday: Whether to load intraday data
            months: Months of intraday data

        Returns:
            Dict of {symbol: DataFrame}
        """
        data_dict = {}

        for symbol in symbols:
            try:
                if daily:
                    data_dict[symbol] = self.load_daily(symbol, years=years)
                if intraday:
                    intraday_data = self.load_intraday(symbol, months=months)
                    if daily and symbol in data_dict:
                        # Combine both (not implemented - just use one)
                        pass
                    else:
                        data_dict[symbol] = intraday_data
            except Exception as e:
                logger.warning(f"⚠️  Failed to load {symbol}: {e}")
                continue

        logger.info(f"✅ Loaded data for {len(data_dict)}/{len(symbols)} symbols")
        return data_dict

    def _load_from_cache(self, key: str) -> Optional[pd.DataFrame]:
        """
        Load data from cache if it exists and is fresh (< 24 hours old).

        Args:
            key: Cache key (e.g., "AAPL_daily_5y")

        Returns:
            DataFrame if found and fresh, None otherwise
        """
        cache_file = os.path.join(self.cache_dir, f"{key}.pkl")

        if not os.path.exists(cache_file):
            return None

        # Check if cache is < 24 hours old
        file_age_seconds = datetime.now().timestamp() - os.path.getmtime(cache_file)
        if file_age_seconds > 86400:  # 24 hours
            logger.info(f"📂 Cache expired for {key}")
            os.remove(cache_file)
            return None

        try:
            with open(cache_file, 'rb') as f:
                data = pickle.load(f)
            return data
        except Exception as e:
            logger.warning(f"⚠️  Failed to load cache {key}: {e}")
            return None

    def _save_to_cache(self, key: str, data: pd.DataFrame) -> None:
        """
        Save data to cache.

        Args:
            key: Cache key
            data: DataFrame to cache
        """
        cache_file = os.path.join(self.cache_dir, f"{key}.pkl")

        try:
            with open(cache_file, 'wb') as f:
                pickle.dump(data, f)
            logger.debug(f"💾 Cached {key}")
        except Exception as e:
            logger.warning(f"⚠️  Failed to save cache {key}: {e}")

    def clear_cache(self, pattern: Optional[str] = None) -> None:
        """
        Clear cache files.

        Args:
            pattern: Optional pattern to match (e.g., "AAPL" clears AAPL_*.pkl)
        """
        try:
            if pattern:
                files = [f for f in os.listdir(self.cache_dir) if pattern in f and f.endswith('.pkl')]
            else:
                files = [f for f in os.listdir(self.cache_dir) if f.endswith('.pkl')]

            for f in files:
                os.remove(os.path.join(self.cache_dir, f))

            logger.info(f"✅ Cleared {len(files)} cache files")
        except Exception as e:
            logger.error(f"❌ Failed to clear cache: {e}")

    def get_cache_stats(self) -> Dict[str, int]:
        """Get cache statistics."""
        try:
            files = [f for f in os.listdir(self.cache_dir) if f.endswith('.pkl')]
            total_size = sum(
                os.path.getsize(os.path.join(self.cache_dir, f))
                for f in files
            )
            return {
                'cached_files': len(files),
                'total_size_mb': total_size / (1024 * 1024)
            }
        except Exception as e:
            logger.error(f"❌ Failed to get cache stats: {e}")
            return {'cached_files': 0, 'total_size_mb': 0}
