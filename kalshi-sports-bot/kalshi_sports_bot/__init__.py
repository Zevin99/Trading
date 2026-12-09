"""kalshi_sports_bot — de-vig sports betting bot (reconstructed skeleton).

Strategy: compare the Kalshi price of a sports market to the no-vig consensus implied
by real sportsbooks (via The Odds API), and flag/trade the gap. Paper by default;
live requires --mode live + LIVE_TRADING_ENABLED=true + the kill switch clear + real keys.
"""
__all__ = ["config", "kalshi_client", "odds", "engine", "farm_feed"]
