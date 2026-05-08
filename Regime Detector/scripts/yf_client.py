#!/usr/bin/env python3
"""
Yahoo Finance client for Macro Regime Detector (no API key required).

Drop-in replacement for FMPClient. Treasury rates return None so the
yield_curve_calculator falls back to the SHY/TLT proxy automatically.
"""

import sys
from datetime import datetime, timedelta
from typing import Optional

try:
    import yfinance as yf
except ImportError:
    print("ERROR: yfinance not found. Install with: pip install yfinance", file=sys.stderr)
    sys.exit(1)


class YFinanceClient:
    """Yahoo Finance client matching FMPClient interface."""

    def __init__(self, **kwargs):
        self.cache = {}
        self.api_calls_made = 0
        self.rate_limit_reached = False

    def get_historical_prices(self, symbol: str, days: int = 600) -> Optional[dict]:
        cache_key = f"prices_{symbol}_{days}"
        if cache_key in self.cache:
            return self.cache[cache_key]

        start = (datetime.today() - timedelta(days=days + 10)).strftime("%Y-%m-%d")
        ticker = yf.Ticker(symbol)
        df = ticker.history(start=start, auto_adjust=True)
        self.api_calls_made += 1

        if df.empty:
            return None

        # yfinance returns oldest-first; reverse to most-recent-first
        historical = [
            {"date": d.strftime("%Y-%m-%d"), "close": float(row["Close"])}
            for d, row in df.iloc[::-1].iterrows()
        ]

        result = {"symbol": symbol, "historical": historical}
        self.cache[cache_key] = result
        return result

    def get_treasury_rates(self, days: int = 600) -> Optional[list[dict]]:
        # Returns None — yield_curve_calculator will use SHY/TLT as proxy
        return None

    def get_api_stats(self) -> dict:
        return {
            "cache_entries": len(self.cache),
            "api_calls_made": self.api_calls_made,
            "rate_limit_reached": self.rate_limit_reached,
        }
