"""Short trace of historical sigma, option valuation, and actual hedge fills.

Run python3 -m finmath.demo_volatility. A small debugging example, not research.
"""

from dataclasses import replace

from finmath.demo_integrated import partial_fill_config
from finmath.simulation import run
from finmath.volatility import RollingVolatilityConfig


def main():
    config = replace(partial_fill_config(), steps=6,
                     initial_history=(98.0, 102.0, 100.0),
                     volatility_config=RollingVolatilityConfig(window=3))
    result = run(config, seed=7)
    print("Debug example: 3-return window; initial sigma 50%; no option cash settlement.")
    print("step source      n  sigma_% next_%  option_value option_delta requested filled")
    for record in result.records:
        report = record.hedge_reports[0]
        book = report.decision.option_book
        vol = record.volatility
        print(f"{record.step:4d} {vol.source:10s} {vol.observations:2d} "
              f"{100*vol.annualized:7.2f} {100*record.closing_volatility.annualized:6.2f} "
              f"{book.value:12.5f} {book.delta_btc:12.5f} "
              f"{report.requested_btc:9.5f} {report.filled_btc:6.5f}")
    print("sigma_% is used now; next_% includes this close and is used on the next step.")


if __name__ == "__main__":
    main()
