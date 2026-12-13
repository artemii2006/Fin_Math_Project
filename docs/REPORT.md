# Agent-Based Model of the BTC Spot Market

## Purpose of the Model

The spot module represents the market for the underlying asset, where traders
and dealers interact through orders and trades. It provides price histories,
portfolio states, and an execution mechanism for an external hedging agent.
This connects the behaviour of participants in the underlying market to the
options module: hedging orders execute in the same market and consume the same
liquidity.

Agents make decisions using information available at the time of the decision.
No spot agent is assigned a rule that changes implied volatility when
disagreement increases. Whether such a relationship emerges in the integrated
model must be tested separately after incorporating option expectations,
trading, and IV calculations.

## Participants and Market State

The configuration studied contains 120 spot agents: 35 fundamentalists,
35 trend followers, 20 noise traders, and 30 dealers. Each agent has a cash
balance C_i and BTC holdings B_i. Portfolio wealth at the marking price p_t is
W_i,t = C_i,t + B_i,t p_t. Borrowing and short BTC positions are prohibited.
Trades transfer cash and BTC between accounts; fees are recorded in a separate
account.

The fundamentalist, trend-following, and noise-based motivations for trading
are consistent with the approach of Chiarella, Iori, and Perelló [1]. Our
implementation represents these motivations as separate agent classes.
The heuristic demand rules include order-size limits, portfolio checks,
and limit-price rules. The utility
optimisation and full limit order book mechanism of [1] are not implemented.

## Fundamentalists and the Origin of Valuations

A fundamentalist compares the observed price with a subjective valuation v_i,t.
In relative-signal mode, the desired change in holdings is

    q_i,t = clip(a_i ln(v_i,t / p_t), -q_max, q_max).

A positive value indicates a purchase and a negative value indicates a sale.
The limit price equals v_i,t: before fees, the agent does not buy above or sell
below its valuation. Order size is additionally constrained by available cash
or BTC. The subjective valuation is not interpreted as an observable intrinsic
value of Bitcoin.

The initial model price is 100, and the valuations of the 35 fundamentalists
are assigned on a grid:

    v_i,0 = 99 + 2i / 34,  i = 0, ..., 34.

Thus, initial valuations range within ±1% of the initial price reference.
Symmetry avoids imposing an initial upward or downward bias in the average
belief relative to this reference. The ±1% range is an experimental assumption,
not an estimate of disagreement among real investors. It is neither derived
from daily BTC volatility nor attributed to a literature source.

An initial level of 100 provides a convenient scale for model prices.
The empirical comparison uses logarithmic returns, which remain unchanged
when every price in a series is multiplied by the same positive constant.
Consequently, model and empirical price levels need not coincide. This does
not imply that model cash balances are calibrated to real investor balances
or that the empirical price series directly determines investor valuations.

Three valuation modes are available. In fixed mode, valuations remain constant.
In public_news mode, all initial valuations are multiplied by a common factor F_t:

    ln F_t = ln F_(t-1) - 0.5 sigma_news^2 dt
             + sigma_news sqrt(dt) Z_t,  Z_t ~ N(0,1).

In this case, v_i,t = v_i,0 F_t. News changes valuations and orders; the market
price itself is not directly multiplied by F_t. The common factor preserves
differences between log valuations, so this mode does not model individual
learning or changes in relative disagreement. In the diagnostic moving_average
mode, the difference between the average known price over a window and the
initial price is added to the initial valuations. This mode uses market history
rather than an independent estimate of fundamental value.

## Trend Followers and Noise Traders

A trend follower uses the price change over L observed intervals. In the
smoothed version, its demand is

    q_i,t = b_i tanh(ln(p_t / p_(t-L)) / s_i).

A weak trend produces a small order, while the absolute order size approaches
b_i for a strong trend. The limit price is p_t(1 + epsilon_i) for a purchase
and p_t(1 - epsilon_i) for a sale. The parameter epsilon_i bounds the permitted
deviation of the execution price. If insufficient history is available, the
agent does not trade. The original rule based on the sign of the price
change is also retained.

A noise trader draws a random target share of wealth to hold in BTC:

    w_i,t = clip(mu_i + sigma_w,i Z_i,t, 0, 1),
    B_target = w_i,t W_i,t / p_t,
    q_i,t = clip(B_target - B_i,t, -q_max, q_max).

The agent makes a decision with a specified activity probability. This rule
generates random demand under finite capital; no additional cash or BTC is
credited to the agent. Random portfolio targets are a project extension.

## Dealers and Order Execution

A dealer posts finite bid and ask quantities around a reference price m_t.
Its inventory deviation from its target is I_i,t = B_i,t - B_i,target.
In relative-quote mode, quotes at level k are

    bid_i,k = m_t exp(-lambda_i I_i,t - h_i - k d_i),
    ask_i,k = m_t exp(-lambda_i I_i,t + h_i + k d_i).

Excess BTC inventory shifts both quotes downward, encouraging sales; an
inventory shortage shifts them upward. Quote generation accounts for available
cash and BTC. Inventory risk provides the general motivation for inventory-based
market making [2], but this heuristic rule does not implement the optimal
strategy in [2].

The matching mechanism uses finite-depth dealer quotes and incoming
price-limited IOC (immediate-or-cancel) orders. Purchases match the lowest
available asks, and sales match the highest available bids. At equal prices,
quote submission order is preserved. Each fill is constrained by the remaining
incoming order, the remaining opposing quote, the seller's BTC holdings, and
the buyer's cash. Trades execute at the opposing quote price, and the initiating
trader pays the fee.

Any unfilled remainder of the incoming order is cancelled. Dealer quotes are
refreshed before the next step. The mechanism therefore rules out a full
continuous limit order book, the accumulation of ordinary traders' passive
orders across steps, and the execution of dealer quotes against one another.
Self-trading is prohibited.

## Reference Price and Marking Price

In the order_flow variant studied, the reference price is updated using
executed order flow:

    Q_t = total executed buyer-initiated volume
          - total executed seller-initiated volume,
    D_t = max(total posted bid volume,
              total posted ask volume, D_min),
    m_(t+1) = m_t exp(eta Q_t / D_t).

Executed spot orders from hedgers are included in Q_t when hedgers are connected.
Unexecuted demand is excluded. The dependence of price impact on flow and depth
is motivated by market microstructure research [3]. However, Q_t is not identical
to the OFI measure in [3], which also captures other order book events.
The exponential specification and the coefficient eta are assumptions of our model.

In flow_reference mode, the updated reference serves as the closing marking
price for the step. It is used to revalue portfolios and construct subsequent
signals. Actual trade prices are stored separately: marking does not imply
that a trade executed at the reference price and does not change cash balances.
The analysis separately examines returns of the marking price and of the
series of last transaction prices recorded at each step.

## Simulation Sequence and Hedger Integration

Each call to run(config, seed) creates fresh portfolios and random number
generator states. A simulation step proceeds as follows:

1. Freeze the available history and update valuations if public news is enabled.
2. All dealers post quotes based on the common state at the beginning of the step.
3. Ordinary traders form decisions using the same available history.
4. Their orders execute in random order through the market mechanism.
5. Connected hedgers receive a common snapshot after ordinary trades and submit orders.
6. Hedging orders execute against the remaining depth without refreshing quotes.
7. Calculate total executed flow and update the marking price.
8. Return execution reports to hedgers and record trades, accounts, and the closing price.

A hedger may receive a partial fill or no fill. It does not observe the future
final price of the current step when making its decision. The hedging interface
does not itself calculate Black–Scholes values, Greeks, premiums, collateral,
or expiry payments; these are responsibilities of the options module.
Option positions are connected through `OptionBookHedger`,
which recalculates Black–Scholes values, Greeks, and aggregate delta within
the same run, then submits hedging orders to the shared BTC market. The journal
records decision-time option valuations and actual executed quantities.
The book is supplied at launch; option trading and contract cash settlement
are not implemented.

## Parameters of the Configuration Studied

The values below describe a tested candidate model rather than a final
calibration of the integrated options system. If a different baseline is used
in the combined report, this table must be replaced with its actual parameters.

| Parameter | Value | Origin |
|---|---:|---|
| Initial model price | 100 | Choice of scale |
| Number of fundamentalists / trend followers / noise traders / dealers | 35 / 35 / 20 / 30 | Experimental configuration |
| Initial fundamentalist valuations | 99–101, evenly spaced grid | Model assumption |
| Fundamentalist response a | 0.5 BTC per unit log valuation gap | Model assumption |
| Maximum order size for fundamentalists and noise traders | 0.05 BTC | Model assumption |
| Trend-following order scale b | 0.01 BTC | Model assumption |
| Trend lookback L | 5 intervals | Model assumption |
| Smoothing scale s | 0.05 | Model assumption |
| Permitted price deviation for trend followers and noise traders | 2% | Model assumption |
| Mean target BTC wealth share of a noise trader | 1/11 | Consistent with its initial portfolio at price 100 |
| Standard deviation of the random target share | 0.03 | Model assumption |
| Noise trader activity probability | 0.8 | Model assumption |
| Initial cash per spot agent | 1000 model currency units | Model assumption |
| Initial BTC holdings of an ordinary trader / dealer | 1 / 5 BTC | Model assumption |
| Dealer target inventory | 5 BTC | Model assumption |
| Half-spread h / quote-level spacing d | 0.001 / 0.001 in log-price units | Model assumption |
| Inventory sensitivity lambda | 0.0002 per BTC | Model assumption |
| Dealer quote-level sizes | 0.1 and 0.2 BTC on each side | Model assumption |
| Flow impact eta / minimum depth | 0.5 / 1 BTC | Model assumption |
| Taker fee | 0.001 of traded notional | Model assumption; not an estimate of an exchange fee |
| Annualised sigma_news when news is enabled | 0.35 | Illustrative exogenous parameter |
| Interval length | 1/365 of a year | Alignment with daily data |

## Preliminary Technical and Empirical Validation

Technical checks cover execution, budget constraints, reproducibility, history
recording, and hedging agent integration. At the time of writing, all 161
automated tests pass. Across the exploratory runs, the maximum absolute
reconciliation error was approximately 1.5 × 10^-10 model currency units for
cash including collected fees, and approximately 1.4 × 10^-12 BTC for total
BTC holdings. This supports the numerical consistency of the accounting,
but does not establish the model's economic adequacy.

The preliminary empirical comparison uses Binance spot BTCUSDT daily closing
prices from 1 January 2022 to 31 December 2025: 1,461 prices and 1,460 logarithmic
returns. The empirical instrument is quoted in USDT. The comparison concerns
returns rather than an equivalence between model currency units and USDT.

Each configuration studied was run for 1,760 steps using 30 different seeds,
101–130. The first 300 steps were excluded from the statistics, leaving 1,460
returns after burn-in. The standard deviation of daily returns was annualised
by multiplying by sqrt(365). The choice of statistics is motivated by the
literature on the properties of financial returns [4].

| Measure | Original configuration | Candidate: public news and smoothed trend | BTCUSDT |
|---|---:|---:|---:|
| Annualised volatility, median across runs | 1.88% | 39.28% | 51.48% |
| Return ACF at lag 1, median across runs | 0.425 | 0.017 | -0.024 |
| Pearson kurtosis, median across runs | 1.01 | 3.15 | 7.33 |
| Share of steps without trades, mean across runs | 7.79% | 0% | — |

Dependence between consecutive returns weakened in the candidate: its lag-1
ACF moved closer in absolute value to that of the empirical series. For the
series of last actual transaction prices recorded at each step, the median
lag-1 return ACF is 0.027. These observations indicate preliminary qualitative
agreement for one property, rather than a formal validation of the entire
dependence structure. Structure remains at other lags; the absence of
dependence across all lags has not been established. The heavy tails of
empirical BTC returns have not yet been reproduced.

The development stages being compared differ in several mechanisms
simultaneously. The improvement therefore cannot be attributed to a single
parameter. Configurations were selected through exploratory analysis, and the
empirical data had already been examined; this period cannot be treated as an
untouched validation sample. Parameters have not been estimated through a
formal calibration procedure, and the table does not replace hypothesis tests
for the overall project.

## Limitations and Scope of the Conclusions

The spot module provides reproducible trade execution under finite resources
and supports external hedging. Its main limitations are the simplified dealer
market, the absence of short positions and borrowing, and assumed subjective
valuations and behavioural parameters. With public news enabled, part of the
variability is explicitly exogenous; fully endogenous volatility is not claimed.
Sensitivity to the width of the 99–101 valuation range has not been separately
examined within this module.

Complete options trading, calibration of the overall system, tests of the
options hypotheses, and the final assessment of reproduced empirical properties
belong to the integrated model. The technical and exploratory results presented
here do not replace these stages.

## References for This Section

[1] Chiarella, C., Iori, G., & Perelló, J. (2009). The impact of heterogeneous
trading rules on the limit order book and order flows. Journal of Economic
Dynamics and Control, 33(3), 525–537.
[DOI](https://doi.org/10.1016/j.jedc.2008.08.001).
[Preprint](https://arxiv.org/abs/0711.3581).

[2] Avellaneda, M., & Stoikov, S. (2008). High-frequency trading in a limit order
book. Quantitative Finance, 8(3), 217–224.
[DOI](https://doi.org/10.1080/14697680701381228).

[3] Cont, R., Kukanov, A., & Stoikov, S. (2014). The price impact of order book
events. Journal of Financial Econometrics, 12(1), 47–88.
[DOI](https://doi.org/10.1093/jjfinec/nbt003).

[4] Cont, R. (2001). Empirical properties of asset returns: stylized facts and
statistical issues. Quantitative Finance, 1(2), 223–236.
[DOI](https://doi.org/10.1080/713665670).
