# Optional Spot Dynamics

`run(config, seed)` and legacy defaults remain available. The optional rules
below define a candidate for further calibration, not a final model of BTC.

## Quick start

```python
from finmath.presets import liquidity_config
from finmath.simulation import run

config = liquidity_config(public_news=True, smooth_trends=True)
result = run(config, seed=101)
print(result.realized_volatility)
```

The candidate contains 35 fundamentalists, 35 trend followers, 20 noise traders,
and 30 dealers: 120 agents, each type above 10%. Initial aggregate cash is
120,000 model currency units and aggregate BTC is 240, matching earlier
composition diagnostics.

## Executed-flow reference

With `dealer_anchor="order_flow"`:

```text
Q = executed buyer-initiated BTC - executed seller-initiated BTC
D = max(total posted bid quantity, total posted ask quantity, flow_depth_floor_btc)
m_next = m * exp(flow_impact * Q / D)
```

Only actual fills enter Q; requested but unexecuted demand is excluded.
Balanced flow and no trading leave the reference unchanged. The half-spread
is not automatically added to the reference for each transaction.
`flow_impact` is the log-reference change for a net volume equal to D.
The depth floor prevents division by zero or vanishing quoted depth.
This is a chosen impact mechanism, not an empirically established law;
its parameters require calibration and sensitivity analysis.

## Execution prices and marks

With `price_mark="flow_reference"`, the post-flow reference is the closing mark
for BTC valuations and subsequent signals. This does not imply a trade occurred
at that price.

| Field | Meaning |
|---|---|
| `Trade.price` | Actual execution price used for cash transfers |
| `StepRecord.last_trade_price` | Last known actual transaction price |
| `StepRecord.closing_spot` | Selected closing mark |
| `next_flow_reference` | Reference after the current flow |
| `signed_flow_btc`, `quoted_depth_btc` | Inputs to the update |

Legacy `price_mark="last_trade"` retains its closing-price convention.
Flow marking requires the order-flow dealer anchor. Marking never rebooks
trades, fees, or cash flows. It exposes the updated reference without an extra
last-print delay in strategy feedback. Both mark and transaction-price series
are retained so apparent improvements cannot be attributed solely to changing
the observed price definition.

## Relative signals and quotes

With `Fundamentalist.relative_signal=True`:

```text
demand_btc = aggressiveness * log(value / spot)
```

The coefficient is BTC per unit log gap. Near price 100, coefficient 0.5
approximately corresponds locally to an absolute-gap coefficient of 0.005 per
currency unit. Its interpretation remains stable under a change of currency
units. The absolute mode remains available.

With `SpotDealer.relative_quotes=True`:

```text
skew = -inventory_sensitivity * (btc - target_btc)
bid_i = mid * exp(skew - half_spread - i*level_spacing)
ask_i = mid * exp(skew + half_spread + i*level_spacing)
```

Spreads, spacing, and skew are log-price quantities. Candidate half-spread and
spacing are 0.001, approximately 10 basis points; sensitivity is 0.0002 per BTC.
Quotes are positive and scale with the currency unit. Existing cash and BTC
constraints still apply at execution.

Candidate `flow_impact=0.5`, initial depth D=9 BTC, and total fundamentalist
response 35*0.5=17.5 BTC imply a local response scale around 0.5*17.5/9=0.97.
This is an equilibrium tuning heuristic, not a volatility fit or proof of
stability for the full model.

## Finite-capital noise traders

```text
w = clip(N(target_weight, weight_noise), 0, 1)
desired_btc = w * (cash + btc*spot) / spot
demand = desired_btc - current_btc
```

An activity probability allows an agent to skip a step. Orders are capped by
maximum size, cash including fees, BTC holdings, and the limit price. New demand
can arise at a flat price, but a matching trade is not guaranteed. There is no
outside cash or coin injection, automatic inventory refill, or free decay.

The preset uses target weight 1/11, noise SD 0.03, cap 0.05 BTC, slippage 0.02,
and activity probability 0.8. Noise uses a separate RNG, independent of global
state and news draws. The diagnostic `noise_no_order` category aggregates
skipped activity, zero demand, and resource limitations; the random target is
not reconstructed by reading future RNG state.

## Optional public information

With `fundamental_anchor="public_news"` and `news_volatility=0.35`:

```text
log_factor += -0.5*sigma**2*dt + sigma*sqrt(dt)*Z,  Z ~ N(0,1)
value_i(t) = initial_value_i * exp(log_factor)
```

Information arrives before the step's orders. Relative valuations are preserved.
BTC price is not directly multiplied by the factor; information affects it
through demand, trades, and reference updates. This is an exogenous,
constant-variance information process, without imposed heavy tails or clustering.
The resulting volatility scale cannot be attributed exclusively to interactions
between agents. Sigma 35% is illustrative, not calibrated. With `public_news=False`,
preset fundamental valuations remain fixed.

## Smoothed trend response

With `TrendFollower.signal_scale=0.05`:

```text
demand = trade_size_btc * tanh(log(spot / past) / signal_scale)
```

Weak trends produce small orders and strong trends approach the maximum size.
`signal_scale=None` retains the sign-based response. Lookback, resource limits,
and available history are still checked.

## Validation and findings

```bash
python3 -m unittest discover -s tests -v
python3 -m finmath.spot_validation
```

Five development stages use 30 seeds each, 101–130, for 1,760 steps with burn-in
300, leaving 1,460 returns. Candidate choices were explored on seed 7. These
are development-stage comparisons, not one-factor causal experiments or formal
hypothesis tests. Model seeds are fresh, but the empirical data were already explored.

`output/spot_validation/` stores run metrics, summaries, paths, ACF, plots, and
configuration/source manifests. Both marks and actual transaction prices are
examined, with activity, volume, and cash/BTC reconciliation. Between-seed
5th–95th percentiles are not effect confidence intervals.

| Measure | Legacy | Public news + smooth trend | BTCUSDT |
|---|---:|---:|---:|
| Median annualised volatility | 1.88% | 39.28% | 51.48% |
| Median lag-1 return ACF | 0.425 | 0.017 | -0.024 |
| Median lag-1 actual-print return ACF | 0.425 | 0.027 | -0.024 |
| Median Pearson kurtosis | 1.01 | 3.15 | 7.33 |
| Mean share of steps without trades | 7.79% | 0% | — |

None of the 30 candidate runs had a post-burn-in no-trade step. This is a
configuration-specific result, not a general activity guarantee. Flow-only
control without liquidity and information changes was worse: median inactivity
77.95%. News without trend smoothing produced ACF around -0.001 and volatility
45.67%, but was not selected by a formal calibration procedure.

Maximum cash and BTC reconciliation errors were around 1.5e-10 model currency
units and 1.4e-12 BTC. Marking created no cash or coins, and legacy seed 7 exactly
reproduced its saved price path.

Residual dependence remains at other lags. Heavy tails are not reproduced;
clustering and robustness require separate assessment. The volatility scale
partly reflects an explicitly exogenous input. Parameters are uncalibrated,
and dealer execution is not a full LOB. Changes in interval duration require
consistent changes to decision frequency and parameter interpretation.
For option-book integration, see [INTEGRATED_OPTIONS.md](INTEGRATED_OPTIONS.md).
