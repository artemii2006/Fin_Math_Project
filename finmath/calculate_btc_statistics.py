"""Print return, volatility, kurtosis and autocorrelation statistics for BTCUSDT.
"""

from pathlib import Path
from statistics import stdev

from finmath.btc_comparison import lag_correlation, log_returns, stylized_facts
from finmath.btc_data import load_daily


def main() -> None:
    candles, _ = load_daily(Path("data/btcusdt_daily"))
    closing_prices = [candle["close"] for candle in candles]
    daily_returns = log_returns(closing_prices)
    absolute_returns = [abs(daily_return) for daily_return in daily_returns]
    statistics = stylized_facts(daily_returns, step_years=1 / 365)

    print(f"{len(closing_prices)} daily closing prices and {len(daily_returns)} daily returns")
    print(f"Mean daily log return is {statistics['mean_daily_return']:.5%}")
    print(f"Daily volatility is {stdev(daily_returns):.4%}")
    print(f"Annualized volatility is {statistics['annualized_volatility']:.4%}")
    print(f"Pearson kurtosis is {statistics['pearson_kurtosis']:.3f}")

    print(f"{'Lag (days)':>10} | {'Return ACF':>15} | {'Absolute-return ACF':>23}")
    for lag in (1, 5, 10, 20):
        return_acf = lag_correlation(daily_returns, lag)
        absolute_return_acf = lag_correlation(absolute_returns, lag)
        print(f"{lag:>10} | {return_acf:>15.4f} | {absolute_return_acf:>23.4f}")


if __name__ == "__main__":
    main()
