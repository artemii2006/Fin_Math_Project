# BTC Data Passport

The **Binance spot BTCUSDT** daily closing-price sample covers **January 1, 2022 through December 31, 2025**, inclusive. It contains **1,461 candles and 1,460 daily log returns**. Observed prices are quoted in USDT per BTC. The model expresses the BTC price in USD.

## Source and coverage

| Field | Value |
| --- | --- |
| Source | [Binance Public Data monthly BTCUSDT archives](https://data.binance.vision/?prefix=data/spot/monthly/klines/BTCUSDT/1d/) |
| Instrument | Binance spot BTCUSDT |
| Frequency and time zone | One candle per calendar day, including weekends, at the `1d` interval in UTC |
| Dating | `date_utc` is the candle's opening date in UTC. `close` is the price at the end of that day |
| Units | `open`, `high`, `low`, and `close` are in USDT per BTC. `volume_btc` is in BTC, `quote_volume_usdt` is in USDT, and `trades` is a trade count |
| Analysis series | `close` from the [cleaned CSV](../data/btcusdt_daily/btcusdt_daily.csv) |
| Return coverage | January 2, 2022 through December 31, 2025. Each return is dated by its second close |
| Provenance | The 48 monthly ZIP archives and their `.CHECKSUM` files are stored in `data/btcusdt_daily/raw/`. Archive URLs, checksums, and download times are recorded in `data/btcusdt_daily/manifest.json` |

The project downloader `finmath/btc_data.py` prepared the cleaned CSV. It converts candle opening times to UTC and accounts for Binance Spot's switch from milliseconds to microseconds on January 1, 2025. [Binance Spot data format](https://github.com/binance/binance-public-data#spot)

## Cleaning and verification

| Check | Result |
| --- | --- |
| SHA-256 of raw archives | All 48 matched the saved Binance `.CHECKSUM` files and manifest |
| SHA-256 of cleaned CSV | Matched the manifest |
| Cleaned CSV against the raw candles | All 1,461 rows matched across the eight retained fields after conversion |
| Daily date sequence | Zero missing dates and zero duplicates. Candles begin at midnight UTC and are sorted by date |
| Schema and valid values | Zero violations in the numeric fields, checks for positive and correctly ordered OHLC values, and checks for nonnegative volumes and trade counts |

The dataset retains every observed candle, including days with extreme price moves. The loader raises an error if a date is missing or duplicated, or if rows are out of order.

## Return characteristics

| Metric | Value |
| --- | ---: |
| Mean daily log return | 0.04164% |
| Daily volatility | 2.6947% |
| Annualized volatility | 51.4829% |
| Pearson kurtosis | 7.332 |

| Lag in calendar days | Return ACF | Absolute-return ACF |
| ---: | ---: | ---: |
| 1 | −0.0237 | 0.1675 |
| 5 | 0.0019 | 0.0717 |
| 10 | −0.0319 | 0.0457 |
| 20 | −0.0322 | 0.0075 |

Daily volatility was **2.69%** and the mean daily log return was **0.04164%**. Pearson kurtosis was **7.33**, above the normal-distribution benchmark of **3**, reflecting the contribution of large price moves.

Returns on adjacent days showed weak linear dependence (**−0.0237**). Absolute returns were positively correlated (**0.1675**), with weaker correlations at the longer lags shown. This pattern is consistent with short-term volatility clustering.

## Use in the model

- Preliminary calibration targets the scale of return volatility. Absolute-return autocorrelation is reserved for validation outside the fitting objective. The full historical series has already been examined in project diagnostics and serves as an exploratory sample.
- The series represents one spot pair on one venue. Comparisons use the original USDT quotes and treat USDT as an approximation to USD for the return characteristics.
- Comparisons use daily observations. A closing price is available to forecasts after its candle ends.

## Reproduction

Run the following command from the project root.

```bash
python3 -m finmath.calculate_btc_statistics
```
