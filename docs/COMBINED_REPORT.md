# Investor Disagreement and Bitcoin Option Pricing

## Abstract

We study a heterogeneous-agent BTC market linked to European option trading and constrained delta hedging. Fundamentalists, trend followers, and inventory-sensitive dealers generate research spot orders. Option investors differ in their volatility forecasts; noise traders appear only in separate development configurations. Executed option trades transfer premiums and create matched positions, and hedge orders consume the same BTC liquidity as ordinary orders. A rolling historical-volatility estimate supplies the common pricing input, and expired contracts settle in cash on the shared accounts. We combine implementation checks with Binance BTC/USDT daily data for 2022–2025. Spot calibration matches the 2022–2024 volatility target closely, while the 2025 comparison exposes substantial volatility and tail discrepancies. Across 450 independent runs, high disagreement lowers ATM IV and raises option volume. The negative depth contrast amplifies a negative disagreement effect on average, rather than weakening a positive premium. Model accounting, empirical fit, and economic hypotheses are assessed separately.

## Research Question and Scope

The main question is whether greater disagreement about future volatility changes option implied volatility and trading volume, and whether liquidity moderates that relationship. The transmission mechanism is heterogeneous valuations, purchase decisions, executed positions, and BTC hedging. No agent has a rule that mechanically raises implied volatility when disagreement increases.

The report covers the shared market engine, option pricing and accounting, BTC calibration and validation, and the statistical design. It distinguishes spot development configurations, controlled integration examples, and the factorial research specification. These configurations serve different purposes and their populations and run lengths are reported separately.

## Literature Review and Modelling Rationale

**Heterogeneous expectations.** Chiarella, Iori, and Perelló [1] investigate
how trading behaviour affects prices and order flow in an agent-based limit
order market. Agents combine fundamentalist, chartist, and noise components,
and order sizes follow utility-based portfolio demand. Their simulations
associate chartist behaviour with heavy tails and volatility clustering.
This motivates our use of heterogeneous trading rules and composition
comparisons. Our implementation instead separates the behaviours into
heuristic strategy classes and uses dealer execution. The paper's results
therefore motivate mechanisms to investigate; they do not establish that
our simplified model reproduces those properties.

**Dealer inventory risk.** Avellaneda and Stoikov [2] study quote placement
by a risk-averse market maker facing stochastic prices and order arrivals.
They derive inventory-dependent reservation prices and approximate bid/ask
rules using stochastic control. In their numerical comparison, inventory-aware
quoting reduces the dispersion of profit and terminal inventory relative to
symmetric quoting, with some reduction in mean profit. This supports the
economic rationale for shifting our dealer's quotes against excess inventory.
Our prescribed inventory-skew rule does not solve their optimisation problem;
its coefficients and any stabilising effects require separate justification
and measurement in our simulation.

**Flow, depth, and price impact.** Cont, Kukanov, and Stoikov [3] examine
how order book events relate to short-horizon price changes using data on
50 US stocks. They find an approximately linear relation between order-flow
imbalance and price changes, with a slope inversely related to market depth.
This motivates making the model's price impact depend on flow relative to
liquidity. Their imbalance includes limit-order submissions and cancellations,
whereas our Q includes only signed executed taker volume. Our exponential
reference update and depth definition are modelling choices, not estimates
transferred from the paper or a fitted law for BTC.

**Empirical validation targets.** Cont [4] reviews statistical regularities
across financial return series using empirical distributional and dependence
analysis. The review identifies heavy tails, weak linear return dependence
at many sampling scales, and persistence in volatility-related quantities.
These findings motivate examining return ACF and distributional shape rather
than judging a simulated price path visually. They are not universal numerical
targets for every asset or frequency: the relevant properties must first be
measured in our BTCUSDT sample. Matching one lag or a volatility level does
not establish agreement with the full set of stylized facts.

Together, these sources motivate behavioural heterogeneity, inventory-sensitive
liquidity provision, flow-dependent price adjustment, and empirical diagnostics.
They do not supply the numerical values of our assumed behavioural parameters.
The report therefore distinguishes literature-based motivation from calibration
and from experimental assumptions.

**Option valuation and disagreement.** Black and Scholes [5] provide the valuation benchmark used for prices, Greeks, and premium-to-IV inversion. Our discrete, resource-constrained market does not satisfy all assumptions of continuous replication. Buraschi and Jiltsov [6] model option markets with heterogeneous beliefs and model uncertainty, and examine the relevance of disagreement for option prices and volume. Their framework motivates our principal question; our heuristic forecast dispersion is not an implementation of their equilibrium model. David [7] studies speculation and risk sharing under heterogeneous beliefs, while Hong and Stein [8] review links between disagreement, prices, and volume. These sources motivate the direction of the hypotheses rather than guaranteeing their signs in this simulation.

**Replication costs and model scope.** Leland [9] analyses replication with transaction costs; this motivates recording hedge costs and execution constraints explicitly. We use standard Black–Scholes calculations described by Hull [10], without implementing Leland's adjusted replication scheme. LeBaron [11] surveys agent-based financial models, and Farmer and Foley [12] discuss their role in representing interacting economic agents. These methodological sources support simulation-based investigation, rather than providing fitted behavioural coefficients.

**BTC-specific empirical benchmarks.** Hotta et al. [13] study cryptocurrency risk forecasting with daily BTC/USDT data. Tang et al. [14] examine Bitcoin return regularities, including dependence in volatility proxies at a different sampling frequency. Our daily absolute-return ACF is measured directly from the project sample. Woebbeking [15] studies cryptocurrency volatility markets and motivates the research specification's 30-day ATM IV benchmark. These studies guide instrument and metric choices; their numerical estimates are not transplanted into our calibration.

## Participants and Market State

The shared research configuration is `finmath.research_model.build_config`: 35 fundamental BTC traders, 25 trend BTC traders, 40 option investors, 19 BTC dealers, and one hedging option dealer. These are 120 unique funded accounts. The twenty market makers in the research protocol comprise the nineteen BTC dealers and the option dealer; the latter also submits BTC hedge orders. There are no noise traders in this research population. The configurations described next are separate development and technical controls, with their own recorded populations.

The spot candidate generated by `liquidity_config` contains 120 agents:
35 fundamentalists, 35 trend followers, 20 noise traders, and 30 dealers.
The legacy configuration used in the comparison below instead contains
45 fundamentalists, 45 trend followers, and 30 dealers, with no noise traders.
The complete-chain demonstration adds fourteen funded option investors and one hedging option market maker, giving 135 accounts. A separate supplied-book check has 121 accounts: the 120 spot agents and one hedger. All funded accounts enter the aggregate reconciliation. Each agent has a cash
balance C_i and BTC holdings B_i. Reported spot equity at the marking price p_t is
W_i,t = C_i,t + B_i,t p_t; it excludes the value of option positions. Borrowing and short BTC positions are prohibited.
Trades transfer cash and BTC between accounts; fees are recorded in a separate
account.

The fundamentalist, trend-following, and noise-based motivations for trading
are consistent with the approach of Chiarella, Iori, and Perelló [1]. Our
implementation represents these motivations as separate agent classes.
The heuristic demand rules include order-size limits, portfolio checks,
and limit-price rules. The utility optimisation and full limit order book
mechanism of [1] are not implemented.

## Fundamentalists and the Origin of Valuations

A fundamentalist compares the observed price with a subjective valuation v_i,t.
In relative-signal mode, the desired change in holdings is

    q_i,t = clip(a_i ln(v_i,t / p_t), -q_max, q_max).

A positive value indicates a purchase and a negative value indicates a sale;
`clip` truncates demand to the stated lower and upper bounds.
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

The volumes defining D_t are the quotes originally posted at the start of
the step, not the remaining depth after ordinary trades or hedges. This
normalising depth is distinct from the remaining liquidity available for fills.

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

## Dynamic Historical Volatility

The common loop computes a moving historical volatility from completed
step-closing marks. With a full window of n = 30 log returns and interval
duration dt, the estimator is

    r_k = ln(p_k) - ln(p_(k-1)),
    sigma_raw = sqrt(sum((r_k - mean(r))^2) / (n - 1)) / sqrt(dt),
    sigma_input = max(sigma_floor, sigma_raw).

The positive pricing floor is 0.0001 in annualised units. Until 30 completed
returns are available, the input is an explicitly labelled initial value of
0.5, with no reported raw estimate. A full window with zero variance retains
a raw value of zero and a separate floor flag. The window, initial value,
and floor are modelling assumptions, not calibrated BTC parameters.

At the start of each interval, `volatility` uses only prices through its
opening. This estimate is passed to the option module even though its pricing
spot is observed later, after ordinary trades. Once ordinary and hedge orders
have executed and the closing mark is final, `closing_volatility` includes
that new close. It becomes the next interval's decision estimate. Thus neither
the provisional current return nor the future hedge-impacted close enters the
sigma used to form the current hedge.

The initial known history may contribute to early windows. In the standard
preset it contains five synthetic returns, so the first full estimate is
available after 25 simulated closes. Burn-in removes analysis observations;
it does not reset the estimator or portfolio state. This dynamic input is
distinct from `SimulationResult.realized_volatility`, which measures sample
volatility over all retained returns after a run. It is also distinct from
implied volatility obtained by inverting a traded option price.

## Pricing, Greeks, and Implied Volatility

European option prices follow Black–Scholes [5, 10] with continuous carry q:

    C = S exp(-q T) N(d1) - K exp(-r T) N(d2)
    P = K exp(-r T) N(-d2) - S exp(-q T) N(-d1)
    d1 = (ln(S/K) + (r - q + 0.5 sigma^2) T) / (sigma sqrt(T))
    d2 = d1 - sigma sqrt(T)

Units match the spot engine: spot, strike, quoted premium, and intrinsic payoff are in model currency per BTC of underlying notional; quantity in contracts; multiplier in BTC per
contract; time in years; rate and volatility annualised. At T = 0 the price
function returns intrinsic value; the Greeks function raises an error, because
Greeks are undefined at expiry. Analytical Greeks follow the conventions:
delta = dPrice/dS, gamma = d^2Price/dS^2, vega per 1.00 change in sigma,
theta per one year of calendar time, rho per 1.00 change in r.

Implied volatility is recovered from a traded premium by safeguarded
Newton–Raphson with a bisection fallback. The solver checks no-arbitrage
bounds before iterating: max(S exp(-q T) - K exp(-r T), 0) to S exp(-q T) for
a call, and symmetric bounds for a put. Prices outside the bounds, or T <= 0,
raise an error rather than returning a meaningless number. The choice of
Black–Scholes is a scope decision. Heston and Leland are not implemented. Recovered IV is a Black–Scholes benchmark measure; a single-contract demonstration does not establish an implied-volatility surface.

## Disagreement in Volatility Forecasts

Let D denote forecast disagreement. The raw forecast-factor generator uses

    raw_i = exp(D z_i - D^2 / 2),  z_i ~ N(0, 1).

Before flooring, this construction fixes the population expectation at one, but it does not fix a finite sample's arithmetic mean. The integrated valuation market therefore normalizes the generated factors:

    factor_i = raw_i / mean_j(raw_j),
    sigma_i = 0.50 * factor_i.

In the research configuration, the actual cross-sectional mean investor forecast is fixed at 0.50 at every step and factor combination, within 1e-10 numerical tolerance. The demo mode separately supports an investor baseline that follows historical sigma. D controls heterogeneity; at D = 0 all forecasts coincide. A local seeded generator makes the draw reproducible. The research maker uses the common lagged historical sigma, which can vary while investor forecasts remain fixed. Its pricing rule does not contain D. The 50% investor mean is an experimental control, not a fitted BTC option-market expectation. Investors compare their own Black–Scholes values with the maker's two-sided quotes: they buy above ask and sell below bid, subject to depth and premium funding. Disagreement can change which investors trade without an explicit disagreement-to-IV rule. Fixing the mean forecast does not eliminate selection effects or the nonlinear relationship between volatility and option value.

An earlier diagnostic of the unnormalized generator used ten seeds and forty forecasts per D at a 50% baseline. Dispersion increased in the expected order for all ten seeds. Median absolute sample-mean deviations were 0.71 percentage points at D = 0.25 and 1.54 at D = 0.50. This diagnostic explains the integrated market's cross-sectional normalization.

## Option Trading and Settlement

An option contract is described by an id, a type, a strike, an absolute
expiry time in years from the simulation start, and a multiplier in BTC per
contract. A position is a signed quantity with the mark-to-model volatility
used for Greeks. The premium convention is:

    cash_premium = filled_contracts * contract.multiplier * price_per_btc

The multiplier is applied exactly once, in the trade record and in the entry
premium of the position. Only actual fills create positions and move
premiums. The buyer pays premium + fee, the seller receives premium, and the
option fee goes to a dedicated fee account, mirroring the spot market's
fees_collected. Both sides receive a position with +q for the long and -q for
the short. Cash is updated on the underlying portfolio; BTC holdings are
untouched. Across the whole chain — spot trades, option premiums, option
fees, and option settlement — the sum

    sum(Portfolio.cash) + Market.fees_collected + OptionBook.fees_collected

is invariant. At expiry, every expired position is settled once:

    call_payment = n * m * max(S_T - K, 0)
    put_payment  = n * m * max(K - S_T, 0)

The shared engine settles all books atomically using the final mark of the first interval endpoint reaching expiry. Declared expiry and actual settlement time are both recorded. Aggregate payer funding is checked across all books before any payment is applied. Settlement is idempotent because closed positions
are removed from the book; a zero-payoff expiry is still recorded. A payer
shortfall is not silently repaired: negative cash is not allowed in the spot
portfolio, so a shortfall fails the run rather than creating money.

## Option Matching and Position Accounting

The option market is a separate quote-driven matching component within the shared loop. BTC execution remains in `Market.execute`; option execution records a contract, counterparties, quantity, per-BTC premium, fee, and time. Only actual option trades transfer cash and create long/short ledger entries. The engine provides each hedger with an immutable snapshot of its own executed positions, including an empty tuple when its book is empty.

The complete-chain `SimpleOptionMarket` demonstration has multiple investors and one maker quoting one European contract. Each investor can buy that contract once. In valuation mode, an investor accepts the maker's ask only if its own valuation and cash permit the purchase. The maker's ask is its Black–Scholes value multiplied by one plus the configured markup. Rejected orders and their reasons are recorded. The unconditional market-order mode is a separate technical control and requires zero disagreement.

This explicit mechanism excludes a continuous option limit order book, resting orders across steps, self-trading, multiple competing option makers, and partial option fills in this demonstration. BTC hedge orders can receive partial fills. The research configuration uses `RollingOptionMarket`, which quotes both sides and supports investor purchases at ask and sales at bid with partial option fills. It issues calls at 95%, 100%, and 105% of spot with a 30-day expiry, renews listings when no eligible 25–35-day contract is within 1% of spot, and preserves old positions until their original expiry. L scales baseline depth of 0.1 contracts per side per listing, with bid funding limits applied afterward; investors request at most 0.01 contracts per step. Quotes for all components are frozen before the first option fill, including on no-trade intervals. This research mode is distinct from the original single-contract demonstration.

The engine-owned position ledger validates contract specifications and updates both counterparties. Invalid trades do not leave partial premium transfers. Expired positions close once, including zero-payoff expiries. An unfunded aggregate settlement stops the run before any payment; the model has no implicit credit, default haircut, collateral, or liquidation mechanism.

## Simulation Sequence and Hedger Integration

Each call to run(config, seed) creates fresh portfolios and random number
generator states. A simulation step proceeds as follows:

1. Freeze the available history and its historical-volatility estimate;
   update fundamental valuations if public news is enabled.
2. All dealers post quotes using the selected reference and their own inventories;
   dealer order is randomised to determine priority at equal quote prices.
3. Ordinary traders form decisions using the same available history.
4. Their orders execute in random order through the market mechanism. Then
   the separate option market records actual premium transfers and positions.
5. All connected hedgers receive the same public snapshot after ordinary trades
   and submit decisions before any hedge executes.
6. Randomise hedger execution priority and execute their orders against remaining
   depth without refreshing quotes; retain order sequence within each decision.
7. Calculate total executed flow and update the marking price; incorporate
   the completed close into the volatility estimate for the next interval.
8. Cash-settle expired option positions atomically at the final mark, then
   return execution reports and save trades, positions, accounts, and the close.

A hedger may receive a partial fill or no fill. It does not observe the future
final price of the current step when making its decision. In flow-reference
mode, its decision price is the reference updated by ordinary executed flow
only; the final mark subsequently includes hedge flow as well. In last-trade
mode, the decision price is the current last traded price.

The integrated adapter `OptionBookHedger` uses executed ledger positions when
an option market is connected, or supplied `OptionPosition` objects otherwise, to calculate Black–Scholes prices, Greeks, and aggregate delta at this
decision price and time. For a zero-based step index j, the hedge-phase clock
is (j + 1) dt. Contract expiry is absolute time since the start of the run;
remaining maturity is max(expiry_years - time_years, 0). Signed quantities
and BTC-per-contract multipliers scale each position's value and Greeks.
In the default `volatility_source="market"` mode, this step's lagged historical
sigma is used for each position's Black–Scholes inputs. The supplied contract
and quantity remain unchanged. An explicit `"fixed"` control mode retains
each position's input `current_iv` instead. These hedge-input modes do not invert executed premiums. Transaction IV is recorded separately by the option market; investors use the heterogeneous forecasts defined above, while the maker hedges using the common historical sigma.

The hedge plan is calculated from the actual BTC balance:

    target_btc = -option_delta_btc,
    change_btc = target_btc - actual_btc.

Changes smaller than the configured hedge threshold produce no order.
Otherwise, the adapter constructs a price-limited buy or sell using the
spread/slippage allowance. Ordinary spot orders are clipped to available
resources when formed; the hedge adapter submits its requested change and
lets the shared market constrain execution. A negative BTC target may remain
unattainable because the spot engine prohibits short BTC positions.

Each step's `hedge_reports` records requested, filled, and unfilled absolute
BTC quantities, actual cash/BTC before and after the hedge, fees, and individual
trades. `signed_filled_btc` records the net BTC balance change. The next step
recalculates the hedge from actual holdings rather than assuming a full fill.
The journal also records historical sigma at decision time and after closing,
raw sigma, bootstrap/rolling source, observed return count, the floor flag,
and the option adapter's volatility-input mode.
The reported residual is

    residual_delta_at_decision = option_delta_at_decision + actual_btc_after.

This holds the option Greek fixed at decision time; it is not a new delta
calculated at the closing mark. The immutable option-book observation also
refers to decision time. Spot account equity remains cash plus marked BTC;
it excludes option value. Supplied-book demonstrations remain available. The
option-market mode instead records actual trades, premiums, and cash settlement
on the shared accounts. Collateral and liquidation are not modelled.

## Algorithms

Algorithms 1–3 summarise the implemented scheduling, matching, and option-book
hedging rules. The shared execution routine is the same in both ordinary and
hedging phases. A price limit bounds execution; it does not guarantee a fill.

**Algorithm 1. Shared simulation loop (`run(config, seed)`).**

```text
INPUT: configuration, master seed
VALIDATE configuration and account identifiers
CREATE fresh funded accounts, local RNGs, and hedger instances
INITIALISE known history, reference state, and initial account snapshots
volatility <- rolling estimate from known history, or labelled bootstrap
FOR j = 0, ..., steps - 1:
    known_history <- immutable copy of history
    decision_volatility <- volatility
    time <- (j + 1) * dt
    UPDATE subjective valuations using the configured information rule
    reference <- configured dealer anchor using available information
    SHUFFLE dealer priority and generate funded quotes
    BEGIN_STEP(quotes) once; cancel previous quotes
    SAVE any quote-based anchor state needed by the next step
    D <- max(total posted bid BTC, total posted ask BTC, depth_floor)

    ordinary_orders <- decisions using the common known history
    SHUFFLE ordinary_orders
    ordinary_trades <- EXECUTE each order using Algorithm 2
    provisional_spot <- current last trade, or the reference updated
                        by ordinary executed flow in flow-mark mode
    public_snapshot <- provisional_spot, known_history + provisional_spot,
                       remaining quotes, ordinary trades, current time,
                       and decision_volatility from completed prior intervals

    PREPARE and freeze every component's two-sided option quotes before any option fill
    EXECUTE option-market trades and book premiums and positions on shared accounts
    RECORD investor forecast mean, standard deviation, minimum, and baseline
    COLLECT all hedge decisions using public_snapshot, each own account,
        and its immutable executed option positions
    VALIDATE all hedge decisions before the first hedge execution
    SHUFFLE hedger priority; preserve order sequence within each decision
    hedge_trades <- EXECUTE hedge orders using Algorithm 2 on remaining quotes

    Q <- signed executed taker BTC from ordinary_trades and hedge_trades
    IF order-flow anchoring: reference <- reference * exp(impact * Q / D)
    closing_spot <- reference in flow-mark mode, otherwise current last trade
    volatility <- rolling estimate including closing_spot, for the NEXT interval
    SAVE actual post-hedge balances before settlement
    PREPARE all expired option payments using the final mark
    VALIDATE aggregate payer cash; COMMIT all payments and close positions once
    CREATE reports distinguishing post-hedge and post-settlement balances
    NOTIFY every hedger, including agents that submitted no order
    APPEND one closing price and a complete immutable step record
END FOR
RETURN full result; analysis_records retains records[burn_in:]
```

Dealer quotes are not refreshed between execution phases. The provisional
decision price includes no hedge flow; the final reference includes the
combined flow once. Burn-in changes the analysis view, not the simulated
state or portfolio evolution. Invalid decisions and callback errors stop a run
rather than silently removing a replication.

**Algorithm 2. Shared BTC matching (`Market.execute`).**

```text
INPUT: incoming price-limited order and currently remaining dealer quotes
SELECT opposite-side quotes excluding the incoming account's own quotes
SORT by best opposing price; preserve submission priority for price ties
remaining <- requested BTC
FOR each selected quote:
    IF quote violates the incoming limit: BREAK
    buyer, seller <- accounts determined by order side
    buyer_unit_cost <- quote_price, including taker fee if buyer initiated
    quantity <- min(remaining, quote_remaining, seller_BTC,
                    buyer_cash / buyer_unit_cost)
    IF quantity <= 0: CONTINUE
    TRANSFER quantity BTC and its notional; charge the initiating account's fee
    UPDATE both accounts, collected fees, quote_remaining, and remaining
    RECORD Trade at quote_price and update last traded price
    IF remaining = 0: BREAK
END FOR
CANCEL any unfilled incoming remainder and RETURN actual trades
```

**Algorithm 3. Option-book hedge decision (`OptionBookHedger.on_step`).**

```text
INPUT: shared pre-hedge snapshot and own executed ledger positions,
       or explicitly supplied positions when no option ledger is connected
FOR each position:
    sigma <- snapshot historical sigma in market mode, otherwise supplied current_iv
    maturity <- max(absolute_expiry - current_time, 0)
    IF expired: mark inactive and set its valuation/Greeks contribution to zero
    ELSE: COMPUTE Black-Scholes price and Greeks at provisional spot,
          remaining maturity, selected sigma, rate, and carry
    SCALE contributions by signed contract quantity * BTC multiplier
END FOR
option_delta <- sum of signed position deltas
change <- -option_delta - actual BTC holdings
orders <- empty tuple
IF abs(change) >= max(minimum_hedge_change, 1e-12):
    side <- BUY if change > 0, otherwise SELL
    limit <- provisional_spot * (1 + side_sign * total_allowance_bps / 10000)
    orders <- one requested BTC order with quantity abs(change)
RETURN orders, option_delta, and decision-time option-book snapshot
ON_EXECUTION(report): retain report for feedback
```

An empty order tuple is still returned with the decision-time delta and book
observation. Expiry handling in Algorithm 3 deactivates exposure only; it does
not transfer an option payoff.

### Illustrative Partial Execution: Implementation Check

The separate one-step configuration in `output/integrated_partial/` illustrates
Algorithms 2 and 3. It is not a research-scale result. An ordinary order first
buys 0.15 BTC from an ask of 0.4 BTC at price 101. The calculated option delta
is approximately -0.55609970 BTC. With initial holdings of 0.1 BTC, the hedger
requests 0.45609970 BTC, receives 0.25 BTC, and leaves 0.20609970 BTC unfilled.
Actual holdings become 0.35 BTC and cash becomes 974.72475 after the taker fee.
Residual delta at decision time is approximately -0.20609970 BTC. This check
confirms that partial fills are logged. Separate multistep integration tests
verify that subsequent hedge plans use actual holdings after partial execution.

## Parameters of the Configuration Studied

The research configuration uses the spot coefficients below with 35 fundamentalists, 25 trend followers, and 19 BTC dealers, plus 40 funded option investors and one hedging option dealer. Option investors start with 1000 model currency units and no BTC; the option dealer starts with 10000 and 0.1 BTC. Research investor forecasts have a fixed 50% mean, while dealer valuation and hedging use rolling historical sigma. Option rate/carry are zero; spread is 5% and the premium-buyer fee is 1%. Calls use multiplier 1 BTC, 0.1 contracts of baseline quoted depth per side, 0.01-contract investor requests, and a renewable 30-day expiry grid. D and L are the treatments in the factorial specification. The news-volatility parameter is selected separately for this exact configuration by combined-model calibration.

The table below describes the spot candidate generated by
`liquidity_config(public_news=True, smooth_trends=True)`, including the
`smooth_news` development profile. The calibrated spot assessment changes news volatility as specified in the empirical section. These are not the legacy configuration's parameters.

| Parameter | Value | Origin |
|---|---:|---|
| Initial model price | 100 | Choice of scale |
| Known initial price history | 100.5, 100.4, 100.3, 100.2, 100.1, 100.0 | Synthetic prehistory for lookbacks; not output returns |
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
| Historical-volatility window | 30 completed returns | Model assumption |
| Initial annualised volatility before a full window | 0.5 | Bootstrap assumption, explicitly logged |
| Positive volatility floor for pricing | 0.0001 | Numerical modelling choice; raw zero retained |

The supplied-book integration check, generated by `integrated_config()`,
uses this spot candidate and the following additional settings:

| Parameter | Value | Origin |
|---|---:|---|
| Additional option hedgers | 1; total population 121 | Integration demonstration |
| Hedge account initial cash / BTC | 1000 model currency units / 0.1 BTC | Model assumption |
| Supplied option book | One short European call; quantity -1 | Model assumption; no opening option trade |
| Strike / multiplier | 100 / 1 BTC per contract | Model assumption |
| Option volatility-input mode | `market` | Rolling historical sigma from the common loop |
| Stored position `current_iv` | 0.5 | Used only by the optional fixed-input control mode |
| Risk-free rate / carry | 0 / 0 | Model assumption |
| Absolute expiry | (steps + 30)/365 years; 1530/365 for the default run | Chosen to expire after the run |
| Hedge spread / slippage allowance | 0 / 200 basis points | Model assumption |
| Minimum hedge change | 0.0001 BTC | Model assumption |
| Steps / burn-in / retained returns | 1500 / 300 / 1200 | Integration demonstration |
| Seed | 7 | Reproducible demonstration |

The one-step partial-fill demonstration is a separate configuration with one
fundamentalist, one dealer, and one hedge account. It uses last-trade marking,
fixed fundamental valuations, no public-news volatility, one step, and no
burn-in. Its option expiry is 31/365 years. It is a technical example rather
than a research-scale simulation.

The complete-chain option demonstration uses the following distinct settings:

| Parameter | Value |
|---|---:|
| Spot agents / option investors / option maker | 120 / 14 / 1 |
| Investor initial cash / BTC | 1000 / 0 per investor |
| Option maker initial cash / BTC | 10000 / 0.1 |
| Contract | European call; strike 100; multiplier 1 BTC |
| Quantity per accepted investor purchase | 0.1 contracts |
| Disagreement D | 0.4 |
| Maker volatility input | Shared lagged historical sigma |
| Ask markup / option fee | 5% / 1% |
| Rate / carry | 0 / 0 |
| Steps / burn-in / seed | 1500 / 300 / 7 |
| Expiry | Interval 1495 |

Initial valuations, behavioural coefficients, quote sizes, and disagreement values are modelling assumptions. Historical return volatility supplies an empirical calibration target; the behavioural coefficients are not represented as estimates from the cited papers.

## Technical Validation and Spot Development Results

Technical checks cover execution, budget constraints, reproducibility, history
recording, and hedging agent integration. At the time of writing, all 240
automated tests pass. Across the saved spot-only development runs, the maximum
absolute reconciliation error was approximately 1.46 × 10^-10 model currency
units for cash including collected fees, and approximately 1.31 × 10^-12 BTC
for total BTC holdings. This supports the numerical consistency of the accounting,
but does not establish the model's economic adequacy.

The preliminary empirical comparison uses Binance spot BTCUSDT daily closing
prices from 1 January 2022 to 31 December 2025: 1,461 prices and 1,460 logarithmic
returns. The empirical instrument is quoted in USDT. The comparison concerns
returns rather than an equivalence between model currency units and USDT.

The saved `spot_validation` experiment contains five spot-only development
profiles, each with 30 seeds (101–130), for 150 runs in total. No external
hedgers were connected in these experiments. Each run used 1,760 steps.
The first 300 steps were excluded from the statistics, leaving 1,460
returns after burn-in. The standard deviation of daily returns was annualised
by multiplying by sqrt(365). The choice of statistics is motivated by the
literature on the properties of financial returns [4].

| Measure | Original configuration | Candidate: public news and smoothed trend | BTCUSDT |
|---|---:|---:|---:|
| Annualised volatility, median across runs | 1.88% | 39.28% | 51.48% |
| Return ACF at lag 1, median across runs | 0.425 | 0.017 | -0.024 |
| Pearson kurtosis, median across runs | 1.01 | 3.15 | 7.33 |
| Share of steps without trades, mean across runs | 7.79% | 0% | — |

Figure 1 places the two tabulated configurations in the wider development
comparison. It shows why reference-price changes must be assessed jointly
with trading activity: the flow-only control can lose activity even when the
reference update is well defined. The candidate's lower lag-1 ACF should also
be read alongside the dependence remaining at other lags.

![Spot development profiles: autocorrelation, inactivity, volatility, and marking](../output/spot_validation/spot_validation.png)

**Figure 1. Spot-only development diagnostics.** The five profiles are
`legacy`, `flow_only`, `liquidity`, `news`, and `smooth_news`, as defined in
`validation_configs`. Every profile has 120 agents and 30 independent runs
(seeds 101–130), with 1,760 steps and the first 300 discarded, leaving 1,460
daily-interval returns. Top left: pointwise median return ACF over runs.
Top right: mean fraction of retained steps without trades. Bottom left:
median annualised volatility of closing marks and stepwise last transaction
prices; the dashed line is BTCUSDT volatility from daily closes over
2022-01-01–2025-12-31. Bottom right: the first 250 retained price observations
for `smooth_news`, seed 101, distinguishing marks and actual transaction
prices. The legacy and flow-only populations contain 45 fundamentalists,
45 trend followers, and 30 dealers; the other profiles contain 35, 35, 20,
and 30 fundamentalists, trend followers, noise traders, and dealers respectively.
These profiles change multiple mechanisms and are not calibrated models or
one-parameter causal experiments. Source: saved `output/spot_validation/` results.

The tabulated values come from `output/spot_validation/summary.csv` and
`real_metrics.json`, with configurations and provenance in the accompanying
manifest. They describe the saved spot-only experiment, not the 1,500-step
integrated demonstration. Rolling-volatility logging does not enter the
ordinary spot strategies and leaves these spot-only mechanisms unchanged.
A replay of seed 101 for the legacy and
`smooth_news` profiles reproduces their saved run-level statistics.

Dependence between consecutive returns weakened in the candidate: its lag-1
ACF moved closer in absolute value to that of the empirical series. For the
series of last actual transaction prices recorded at each step, the median
lag-1 return ACF is 0.027. These observations indicate preliminary qualitative
agreement for one property, rather than a formal validation of the entire
dependence structure. Structure remains at other lags; the absence of
dependence across all lags has not been established. Empirical BTC returns remain substantially more heavy-tailed than these simulated returns.

Figure 2 compares dependence and distributional shape directly with BTCUSDT.
The remaining ACF trough in the candidate demonstrates why near-zero lag-1
correlation alone is insufficient. The kurtosis distributions also make the
gap to empirical return tails visible, despite the improved volatility scale.

![BTCUSDT versus spot simulations: return ACF and run-level Pearson kurtosis](figures/btc_return_diagnostics.png)

**Figure 2. Empirical gaps in return dependence and kurtosis.** The `legacy`
and `smooth_news` spot-only configurations use the populations described in
Figure 1, each with 30 independent runs, seeds 101–130, 1,760 steps, burn-in
300, and 1,460 retained daily-interval returns. Panel (a) plots the pointwise
median ACF at lags 1–40, with shaded between-run 5th–95th percentiles; these
bands are not confidence intervals. The red curve is the ACF of 1,460 daily
BTCUSDT log returns for the 2022-01-01–2025-12-31 closing-price sample.
Panel (b) shows per-run Pearson kurtosis: boxes indicate quartiles and the
median, whiskers extend to observations within 1.5 interquartile ranges, and
points show all 30 run values. Reference lines indicate empirical BTCUSDT
kurtosis and the normal-distribution value of 3. No hypothesis test is implied.
Source: saved ACF and replication files in `output/spot_validation/` and the
validated BTCUSDT data. Reproduction: `python3 scripts/build_report_figures.py`.

The development stages being compared differ in several mechanisms
simultaneously. The improvement therefore cannot be attributed to a single
parameter. Configurations were selected through exploratory analysis, and the
empirical data had already been examined; this period cannot be treated as an
untouched validation sample. This development comparison precedes the one-parameter spot calibration reported below; it does not identify a causal effect of a single mechanism or replace the option hypothesis analysis.

The integrated execution check is recorded separately in
`output/integrated_options/`. Its 1,500-step seed-7 journal is reproduced by
the current code with dynamic historical-volatility inputs. After discarding
300 steps, the sum of absolute requested hedge quantities is 14.83079017 BTC,
the filled sum is 14.45014931 BTC, and 0.38064086 BTC remains unfilled across
orders. These are cumulative rebalancing volumes, not the final BTC holding.
The first 25 decisions use the labelled bootstrap estimate; subsequent decisions
use rolling estimates. In the retained segment, the pricing input ranges
approximately from 21.91% to 62.00% annualised. These observations describe
one technical integration run, not a hypothesis test or a calibrated baseline.

## Complete-Chain Integration Results

`python3 -m finmath.demo_option_market` executes option trading, ledger-based
hedging, and settlement within the shared `run`. The default run uses 1,500
steps, burn-in 300, seed 7, fourteen investors, D=0.4, quantity 0.1 contracts per
accepted purchase, strike 100, multiplier 1, option fee 1%, and a dealer ask
5% above its historical-volatility BS value. Expiry is at interval 1495.
Investors have 1000 model currency units each; the option maker starts with
10000 and 0.1 BTC. Historical sigma, rates zero, and the long-only BTC constraint
are shared with the hedge adapter. Each investor can buy this contract once.

The saved run in `output/option_market/` contains six actual option trades,
twelve counterparty settlement records, and no active option positions after
expiry. Maximum cash reconciliation error, including both collected-fee
accounts, is approximately 5.82e-11 model currency units. These are technical
checks from one run, not hypothesis tests. The saved spot-only comparisons and
supplied-book hedge diagnostics above remain separate experiments.

Settlement uses the first interval endpoint reaching expiry and that interval's
final mark. The declared expiry and actual settlement time are both logged.
All books' net payments are checked before any account changes. A repeated
settlement cannot pay twice. Hedge reports preserve post-hedge cash separately
from later settlement cash; future hedges use the actual updated balance.
Option IV observations include spot, strike, maturity, and moneyness; only
contracts within the declared 1% spot-ATM tolerance enter the ATM subset.

## Empirical Data and Return Characteristics

The empirical sample uses Binance spot BTC/USDT daily candles from 1 January 2022 through 31 December 2025. It contains 1,461 closing prices and 1,460 close-to-close log returns. The data were assembled from 48 monthly archives. Their checksums were verified, and the daily series was checked for missing dates and duplicates. Hotta et al. [13] also use daily BTC/USDT closing prices from Binance and document heavy tails and weak linear dependence in returns over a different period.

Observed prices are quoted in USDT per BTC. The simulation uses a normalized model currency. We compare dimensionless log returns rather than assume that a model price of 100 is a dollar BTC price. USDT/USD equivalence is not part of the calibration. The observations represent one spot pair on one venue.

The daily log return is `ln(P_t / P_(t−1))`. Annualized volatility is the sample standard deviation of daily returns multiplied by `sqrt(365)`. In the full sample, annualized volatility was 51.48% and Pearson kurtosis was 7.33. Lag-one autocorrelation was −0.024 for returns and 0.167 for absolute returns. Tang et al. [14] examine volatility clustering through the autocorrelation of absolute intraday Bitcoin returns. We use absolute-return autocorrelation as a validation metric and reserve annualized volatility for calibration.

## Spot Calibration

The calibration target was 54.37% annualized volatility, estimated from 1,095 daily Binance BTC/USDT returns for 2022–2024. The initial analysis varied the dealer half-spread in the legacy scenario. The closest value, 0.90 model currency units/BTC, produced median annualized volatility of 13.40%. At a half-spread of 1.20 model currency units/BTC, no trades occurred after burn-in in any of the five runs at that setting.

The updated spot scenario uses relative quotes, a reference price driven by executed order flow, and a smoothed trend response. It contains 35 fundamental traders, 35 trend traders, 20 noise traders, and 30 dealers. We selected one parameter, `news_volatility`, which controls the annualized scale of shocks to fundamental traders’ valuations. The other scenario settings were held fixed. Seven values from 0.00 to 0.75 were examined with five runs per value, using seeds 601–605. Each run contributed 1,095 returns after a 300-step burn-in. We chose the value that minimized the absolute gap between the median annualized volatility of last-execution prices and the historical target.

| Calibration comparison | Selected setting | Median annualized volatility | Gap from target, percentage points |
| --- | ---: | ---: | ---: |
| Legacy spot scenario | Half-spread of 0.90 model currency units/BTC | 13.40% | 40.97 |
| Updated spot scenario | `news_volatility` of 0.75 | 53.94% | 0.43 |
| Binance BTC/USDT target | 2022–2024 | 54.37% | — |

*Table 1. Preliminary calibration results for two distinct spot configurations, compared with the same historical target. The configurations differ in their market dynamics as well as in the fitted parameter.*

The selected news-volatility parameter was the upper endpoint of the tested grid. Across three successive 365-step windows in the five selected calibration runs, median annualized volatility was 71.81%, 48.97%, and 31.99%. The fit over 1,095 steps therefore conceals a substantial change in volatility across the simulated path.

## Validation Against 2025 Data

The fitted scenario was compared with 365 daily BTC/USDT returns for 2025 using 30 new simulation seeds, 701–730. Each simulation used 300 burn-in steps and 365 analysis steps. The fit used the 2022–2024 target, with 2025 used for this comparison. The full historical series had already been examined in project diagnostics. The runs in this section are development checks of the spot configuration. The integrated research specification uses 1,500 steps per run, as distinct from this shorter spot validation batch.

For comparability with observed closing prices, the primary simulated series uses the latest actual execution price at the end of each step. The flow-based closing mark is retained as a secondary comparison. The 5th–95th percentile ranges below describe variation between simulation seeds.

| Metric | BTC/USDT, 2025 | Model median | Model 5th–95th percentiles |
| --- | ---: | ---: | ---: |
| Annualized volatility | 41.67% | 70.96% | 45.87% to 75.11% |
| Absolute-return autocorrelation, lag 1 | 0.175 | 0.056 | −0.010 to 0.257 |
| Absolute-return autocorrelation, lag 5 | 0.082 | 0.013 | −0.048 to 0.233 |
| Absolute-return autocorrelation, lag 20 | −0.042 | 0.016 | −0.069 to 0.175 |
| Return autocorrelation, lag 1 | −0.077 | 0.097 | 0.016 to 0.273 |
| Pearson kurtosis | 5.289 | 2.970 | 2.611 to 4.156 |

*Table 2. Observed BTC/USDT returns and simulated returns based on last execution prices under the fitted spot configuration. Lag lengths are measured in days.*

Lag-one absolute-return autocorrelation was positive in 28 of 30 runs. The observed value of 0.175 lies within the model's interpercentile range, and the model median of 0.056 indicates weaker typical clustering. Median annualized volatility exceeds the 2025 observation by 29.29 percentage points, and the model shows lower kurtosis. The flow-based closing mark gives similar results, with annualized volatility of 71.25% and lag-one absolute-return autocorrelation of 0.057. The fitted spot configuration therefore captures the positive short-lag association qualitatively. Its volatility scale and tail behaviour remain materially different in the 2025 comparison.

## Combined-Model Calibration and Validation Results

The implemented 120-account research model was calibrated separately at D = 0.25 and L = 1.00. Seven news-volatility levels were evaluated with five independent seeds each (301–305): 35 calibration runs, each with 300 burn-in steps and 1095 retained daily returns. The minimum median-volatility gap selects `news_volatility = 0.00`, the lower boundary of the grid. The median annualized last-execution-price volatility is 55.14%, compared with the 2022–2024 BTC/USDT target of 54.37%, a gap of 0.77 percentage points. The fitted parameter is zero news-shock scale; pricing and hedge volatility still vary endogenously with completed BTC returns.

The selected configuration was checked with thirty independent new seeds (401–430), each using 300 burn-in steps and 365 retained daily returns, compared with observed 2025 returns. This shorter historical-window validation is separate from the 1500-step factorial runs. Model ranges below are between-run 5th–95th percentiles, not confidence intervals.

| Metric | BTC/USDT, 2025 | Combined model median | Model 5th–95th percentiles |
|---|---:|---:|---:|
| Annualized volatility | 41.67% | 48.54% | 40.03% to 55.53% |
| Return ACF, lag 1 | -0.077 | -0.741 | -0.784 to -0.652 |
| Absolute-return ACF, lag 1 | 0.175 | 0.746 | 0.635 to 0.790 |
| Pearson kurtosis | 5.289 | 5.748 | 4.146 to 7.719 |

The model reproduces non-Gaussian tail weight qualitatively: median Pearson kurtosis is 5.748, versus 5.289 in BTC, and the empirical value lies within the model's between-run range. This metric is outside the volatility-fitting objective. Absolute returns also exhibit positive short-lag dependence, but the model's typical clustering is substantially stronger. Return ACF is about −0.741 compared with −0.077 in BTC, exposing a pronounced alternating pattern. Thus a close volatility fit and comparable kurtosis coexist with a serious dependence mismatch. The historical period had already been explored, so this remains development validation rather than an untouched holdout.

![Combined-model return diagnostics against BTC/USDT](figures/combined_btc_assessment.png)

**Figure 3. Combined-model validation against BTC/USDT in 2025.** The 120-account research model uses D = 0.25, L = 1.00, selected news volatility zero, 300 burn-in steps, and 365 retained daily last-execution returns per run. Blue boxes show thirty seeds, 401–430: median and quartiles, whiskers at observations within 1.5 interquartile ranges, and points for outliers. Red diamonds mark the observed BTC/USDT value. Panels compare annualized volatility, lag-one ACF of returns and absolute returns, and Pearson kurtosis. The dotted kurtosis line marks the Gaussian value 3. Source: `output/combined_btc_assessment/`; reproduction: `python3 scripts/build_combined_assessment_figure.py`.

The assessment saves the selected configuration and source hash in `assessment.json`, together with the calibration grid, 35 run-level fitting observations, thirty validation observations for each of two price definitions, and empirical comparison tables. The same adapter and selected news coefficient supply the option experiment runner. None of these calibration or validation runs is a final option-hypothesis replication.

## Integrated Experimental Specification

The factorial specification crosses disagreement levels D = 0.00, 0.25, 0.50 with five option quote-depth multipliers L = 0.50, 0.75, 1.00, 1.25, 1.50. It comprises 15 configurations and 30 independent replications per configuration, or 450 seed assignments numbered 1001–1450. Each run has 1500 steps: 300 burn-in steps and 1200 analysis steps. Burn-in observations are excluded from every inferential outcome without resetting portfolios, positions, or volatility history. Calibration, validation, and factorial runs use separate simulation seeds.

The research population specification contains 35 fundamental traders, 25 trend traders, 40 option investors, and 20 market makers (19 BTC dealers plus one hedging option dealer). Each group exceeds 10% of the 120-agent population. This specification is distinct from the 135-account single-contract integration example and the 120-agent spot calibration. Quote-depth treatment L denotes option quote depth, not the realized BTC depth or the trend lookback also denoted L in the spot equations.

The combined-model calibration criterion is the absolute gap between median annualized simulated BTC volatility and the 54.37% 2022–2024 target. The 2025 comparison examines volatility, Pearson kurtosis, and absolute-return dependence; lag-one absolute-return ACF is outside the fitting objective. The spot-only tables and the separate combined-model results above are labelled explicitly; the final runner uses the configuration and selected coefficient from the combined assessment.

The primary option outcome is mean annualized ATM IV within each run after burn-in. The research metric inverts the bid–ask midpoint of the selected near-30-day ATM call, following the benchmark motivation in [15]. It includes eligible quote observations without trades. At least 960 valid observations, 80% of 1200 retained steps, are required for inclusion in the primary IV analysis. Coverage is reported by configuration; missing IV is never replaced with zero. This quote-based metric differs from the execution-based IV in the single-contract demonstration, where the spot-ATM tolerance is 1% and only actual traded premiums enter the IV record.

The second outcome is executed option volume in BTC equivalent per retained step:

    run_volume = sum(filled_contracts * BTC_multiplier) / 1200.

Every completed run contributes one observation, including runs with zero option trades. Repeated time observations within a run are not treated as independent replications. Failed settlements and insufficient IV coverage are tracked explicitly, with configuration-level counts rather than silent removal. Seed assignments, factor levels, IV coverage, mean IV, and volume form the run-level analysis table.

## Factorial Integration Checks

All fifteen D-by-L cells completed a 1500-step integration run with reserved seeds 501–515, excluding the first 300 steps. There were no failed runs. Every cell met the 960-step ATM IV coverage threshold. Mean investor forecasts remained 50% within numerical tolerance, and actual posted option depth increased with L at each level of D. The run-level outcomes, configuration/source hashes, and archived protocol are saved in `output/option_experiment_checks_final/`. [Detailed integration checks](RESEARCH_INTEGRATION_CHECKS.md).

These fifteen runs verify factor transmission, quote availability, and journal compatibility. One seed per cell is not evidence for the three hypotheses; their independent 30-replication design uses final seeds 1001–1450.

## Hypotheses and Statistical Analysis

The three hypotheses link the research question to forecast dispersion, option activity, and liquidity [6–8]. Tests use run-level observations, alpha = 0.05, and Holm adjustment across the three primary comparisons. Both raw and adjusted p-values, effect estimates, and pointwise 95% confidence intervals belong to the analysis output. The specification states the comparison and estimator without assuming that any null hypothesis is rejected.

| Hypothesis | Null and directional alternative | Comparison and effect size |
|---|---|---|
| H1: greater disagreement raises ATM IV | H0: mu_IV,high − mu_IV,low ≤ 0; H1: difference > 0 | One-sided Welch two-sample test comparing D = 0.50 and D = 0.00 at L = 1.00; difference in run means with a 95% CI |
| H2: greater disagreement raises executed option volume | H0: mu_volume,high − mu_volume,low ≤ 0; H1: difference > 0 | One-sided Welch test at L = 1.00; difference in mean run-level BTC-equivalent volume with a 95% CI |
| H3: greater option depth weakens the IV response to disagreement | H0: the depth contrast in the high-minus-low effect is ≥ 0; H1: contrast < 0 | Regression with categorical D-by-depth interactions and HC3 standard errors; contrast and 95% CI |

For H3, let Delta_l denote the fitted high-minus-low disagreement effect at depth l. The directional contrast is the linear trend of Delta_l across the five ordered depth multipliers. With x_l = L_l − mean(L), the reported effect is 0.25 × sum(x_l Delta_l) / sum(x_l²), expressed in ATM IV percentage points per 0.25 increase in L. This equals weights −0.2, −0.1, 0, 0.1, 0.2 applied to the five high-minus-low effects in percentage points. A negative value means that the disagreement effect decreases with depth. Categorical interactions avoid imposing a linear response to the intermediate disagreement level. The sensitivity display reports all five Delta_l values with pointwise confidence intervals, rather than only the contrast.

The two Welch tests accommodate unequal variance; the regression uses heteroskedasticity-robust uncertainty. Independence is defined across seeded replications, while within-run serial dependence is handled by reducing each run to an outcome. Distributional diagnostics and IV coverage accompany inference. The three tests span two statistical types: two-sample mean comparisons and a regression contrast. These hypotheses are economic propositions, not rules embedded in an agent's quote formula.

## Option Experiment Results

The main experiment attempted all 450 planned seeds, 1001–1450: 450 runs completed and 0 failed. The fifteen cells combine three disagreement levels and five option quote-depth levels, with thirty independent seed assignments per cell. Every run has 1500 daily steps and discards the first 300; the remaining 1200 determine the outcomes. Calibration, integration-check, and final-experiment seeds are disjoint. The fixed 120-account research population and news-volatility coefficient zero are identical across cells; only D and L change.

Among completed runs, ATM IV coverage ranges from 1200 to 1200 of 1200 retained intervals. The largest absolute deviation of the realized mean investor forecast from its fixed 0.50 baseline is 1.11e-16. Each observation in the tests is a run-level mean, not an individual step. Trade volume counts actual executions once, in BTC equivalent. Quotes are observed before option execution, including intervals without trades.

| D | L | Completed runs | IV-eligible runs | Mean ATM IV (%) | Mean volume (BTC/step) | Mean posted depth (BTC) |
|---|---|---:|---:|---:|---:|---:|
| 0.0 | 0.5 | 30 | 30 | 27.500 | 0.04941 | 0.2054 |
| 0.25 | 0.5 | 30 | 30 | 25.916 | 0.05845 | 0.2045 |
| 0.5 | 0.5 | 30 | 30 | 23.527 | 0.07587 | 0.2014 |
| 0.0 | 0.75 | 30 | 30 | 41.870 | 0.07053 | 0.3259 |
| 0.25 | 0.75 | 30 | 30 | 39.381 | 0.10354 | 0.3210 |
| 0.5 | 0.75 | 30 | 30 | 32.983 | 0.11936 | 0.3115 |
| 0.0 | 1.0 | 30 | 30 | 51.445 | 0.09474 | 0.4465 |
| 0.25 | 1.0 | 30 | 30 | 48.844 | 0.12643 | 0.4408 |
| 0.5 | 1.0 | 30 | 30 | 42.095 | 0.15342 | 0.4301 |
| 0.0 | 1.25 | 30 | 30 | 63.613 | 0.12186 | 0.5536 |
| 0.25 | 1.25 | 30 | 30 | 57.524 | 0.14698 | 0.5558 |
| 0.5 | 1.25 | 30 | 30 | 49.571 | 0.17915 | 0.5474 |
| 0.0 | 1.5 | 30 | 30 | 68.630 | 0.14525 | 0.6587 |
| 0.25 | 1.5 | 30 | 30 | 65.310 | 0.17088 | 0.6589 |
| 0.5 | 1.5 | 30 | 30 | 56.742 | 0.19972 | 0.6598 |

**Table 3. Factorial option outcomes.** IV eligibility requires at least 960 valid observations per run. Mean IV is reported as annualized percentage volatility; volume is the average executed BTC-equivalent notional per retained step. Posted depth sums available bid and ask notional across listings at the pre-execution snapshot. The final inference eligibility and failure counts follow the frozen protocol.

![Option implied volatility and volume across disagreement and depth](../output/option_experiments/option_outcomes.png)

**Figure 4. Mean option outcomes across the factorial grid.** Each point is the mean of the eligible independent replications in a D-by-L cell. Left: annualized ATM IV from pre-execution bid–ask midpoints. Right: actual executed option volume in BTC equivalent per retained step. Lines identify the five quote-depth multipliers. Each run has 1500 steps with 300 discarded; point estimates are not confidence bands. Source: saved final experiment journals and `cell_summary.csv`.

### Primary hypothesis tests

H1 compares high versus low D in ATM IV at L = 1; H2 compares option volume at the same depth. Both use one-sided Welch tests. H3 uses the categorical D-by-L regression contrast with HC3 standard errors. Its effect is the change in the high-minus-low IV difference per 0.25 increase in L. The primary family contains these three tests; Holm-adjusted p-values determine rejection at 0.05. Confidence intervals are two-sided, pointwise 95% intervals without multiplicity adjustment.

| Test | Effect | Pointwise 95% CI | Statistic | Raw p | Holm p | Directional null rejected? |
|---|---:|---|---:|---:|---:|---|
| H1 | -9.3501 | [-10.5256, -8.1746] | -16.193 | 1.0000 | 1.0000 | No |
| H2 | 0.0587 | [0.0563, 0.0611] | 49.667 | 3.11e-30 | 9.34e-30 | Yes |
| H3 | -2.0985 | [-2.5160, -1.6810] | -9.879 | 3.35e-21 | 6.70e-21 | Yes |

H1 effects use ATM IV percentage points, H2 uses BTC per step, and H3 uses ATM IV percentage points per 0.25 increase in L. A failure to reject a directional null is not evidence that the effect is exactly zero.

H1 does not support the specified proposition that greater disagreement raises ATM IV after the primary-family Holm correction. H2 supports the specified proposition that greater disagreement increases executed option volume after the primary-family Holm correction. H3 supports the specified proposition that the high-minus-low disagreement effect decreases with greater option depth after the primary-family Holm correction. All five estimated high-minus-low IV effects are negative. Consequently, the significant negative H3 contrast indicates that the negative disagreement effect becomes more pronounced on average as depth rises. It does not confirm the original economic interpretation of weakening a positive disagreement premium. The five-point response is not strictly monotonic. The signed estimates and intervals describe the direction and magnitude within this simulation; they do not establish corresponding effects in observed BTC option markets.

### Sensitivity and robustness

| L | High-minus-low ATM IV effect (pp) | Pointwise 95% CI | Adjusted p | Holm family |
|---|---:|---|---:|---|
| 0.5 | -3.9731 | [-4.5432, -3.4031] | 1.0000 | additional depth levels |
| 0.75 | -8.8868 | [-9.7760, -7.9976] | 1.0000 | additional depth levels |
| 1.0 | -9.3501 | [-10.5256, -8.1746] | 1.0000 | primary |
| 1.25 | -14.0418 | [-15.5370, -12.5467] | 1.0000 | additional depth levels |
| 1.5 | -11.8882 | [-13.7395, -10.0369] | 1.0000 | additional depth levels |

The L = 1 comparison belongs to the primary three-test family. The other four depths have their own secondary Holm family. The intermediate D = 0.25 cells enter the regression and outcome plots. The interaction slope must be read with the signed high-minus-low effect at all five depths: a negative slope alone does not establish that a positive effect is being weakened if that effect is negative throughout.

![Sensitivity of the disagreement effect to quote depth](../output/option_experiments/liquidity_sensitivity.png)

**Figure 5. Quote-depth sensitivity.** Points show mean ATM IV at D = 0.50 minus mean ATM IV at D = 0.00, in annualized percentage points, at each of five depth levels. Vertical lines are pointwise 95% Welch confidence intervals across independent run-level observations. The horizontal line marks zero. The primary and secondary p-value corrections are stated separately in the sensitivity table. Source: `liquidity_sensitivity.csv`; seeds 1001–1450 with 1500 steps and 300 discarded per replication.

The studentized permutation robustness p-value for H1 is 1.0000. The studentized permutation robustness p-value for H2 is 0.0001. The run-resampling 95% bootstrap interval for the H3 contrast is [-2.4964, -1.6946]. These robustness calculations use 9999 resamples and the fixed protocol seeds; their intervals and p-values are supplementary to the primary family.

The economic mechanism remains heterogeneous investor values, executed positions, constrained BTC hedging, and subsequent historical-volatility feedback. D is absent from the dealer's quote formula. The midpoint is centered on the historical-volatility Black–Scholes value; disagreement affects later IV through BTC hedge flow and subsequent realized-volatility feedback, rather than a within-step option auction. L changes quoted size before funding constraints. Model-generated effects are conditional on this mechanism, a single option dealer, long-only BTC, and the absence of collateral/liquidation. The strong alternating-return pattern identified in combined-model validation remains an empirical limitation even when hypothesis estimates are precise.

Reproduction: `python3 -m finmath.analyze_option_experiments output/option_experiments/option_run_metrics.csv`, then `python3 scripts/build_option_results_section.py` to generate the report section and the shared-legend figure. Run configuration, source version, calibration assessment, and the frozen protocol are stored in `experiment_manifest.json`; raw compressed journals are retained locally and excluded from Git. Tables and plots are generated from the saved final metrics, without replacing missing IV with zero or using integration-check seeds as hypothesis replications.

## Discussion and Limitations

The shared engine connects funded option purchases, executed ledger positions, BTC hedging, and cash settlement within one chronology. Accounting checks establish conservation and correct position updates; they do not establish economic realism. Dealer execution and heuristic demand simplify actual exchange trading. BTC short selling and borrowing are prohibited, so the journal's residual delta measures an exposure that a theoretical unconstrained hedge could eliminate but the simulated account cannot necessarily offset.

The option demonstration uses one contract and one maker, with at most one purchase per investor. Its recorded trades and settlements establish the technical chain rather than an empirical disagreement effect. The implemented factorial research adapter uses renewable two-sided quotes and a different population, so its outcomes are computed from its pre-execution journal rather than that demonstration's trade-only IV records. In particular, transaction IV and quote-midpoint IV measure different objects.

Dynamic historical sigma is computed from completed closes. This produces changing Black–Scholes inputs, rather than a stochastic-volatility pricing model or exact continuous replication. Public valuation news is an exogenous source of variability. The initial 99–101 valuation range expresses relative heterogeneity around a normalized price of 100; it is not an estimate of BTC's fundamental dollar value.

The calibration results show that a close fit to a volatility target can coexist with poor performance in another period. In the preliminary spot-only calibration, the selected news-volatility value is at the upper grid boundary and simulated volatility changes substantially across consecutive windows. The 2025 comparison exhibits weaker typical volatility clustering and thinner tails than BTC. The combined model reproduces heavy-tailed returns qualitatively and has comparable kurtosis, but greatly overstates short-lag dependence. Broad reproduction of BTC stylized facts is not established. Because the historical series had already been explored, 2025 is a development validation period rather than an untouched holdout.

Option cash flows are funded and explicit, but collateral, liquidation, default recovery, and a full option-marked portfolio wealth measure are outside the accounting model. Reported spot equity excludes option value. These restrictions bound the interpretation of both hedging performance and profitability.

## Conclusion

The model provides an integrated mechanism through which heterogeneous option valuations create funded positions and hedging demand in a shared BTC market. Controlled examples verify partial execution, ledger-based hedging, fee conservation, and one-time settlement. Separate combined-model calibration gives 55.14% volatility against the 54.37% 2022–2024 target. The 2025 comparison gives comparable tail weight but exposes pronounced alternating returns and excessive volatility persistence. The completed factorial experiment uses all 450 planned runs, thirty independent seeds per cell, with full 1200-step ATM IV coverage and no failed simulations. At baseline option depth, high disagreement reduces mean ATM IV by 9.350 percentage points (95% CI −10.526 to −8.175), so H1's proposed increase is not supported. Executed option volume rises by 0.05867 BTC per step (95% CI 0.05626 to 0.06109), supporting H2 after Holm correction. The H3 depth contrast is −2.099 IV percentage points per 0.25 increase in L, with a 95% CI of −2.516 to −1.681. All five IV differences are negative: this is an amplification of a negative effect on average, not confirmation of attenuation of a positive premium. These findings are conditional on prescribed historical-volatility dealer quotes, constrained shared-market hedging, and the model's excessive alternating-return dependence. The accounting evidence, spot validation results, and economic hypotheses address distinct aspects of the model and are interpreted accordingly.

## References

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

[5] Black, F., & Scholes, M. (1973). The pricing of options and corporate
liabilities. Journal of Political Economy, 81(3), 637–654.
[DOI](https://doi.org/10.1086/260062).

[6] Buraschi, A., & Jiltsov, A. (2006). Model uncertainty and option markets
with heterogeneous beliefs. Journal of Finance, 61(6), 2841–2897.
[DOI](https://doi.org/10.1111/j.1540-6261.2006.01006.x).

[7] David, A. (2008). Heterogeneous beliefs, speculation, and the equity
premium. Journal of Finance, 63(1), 41–83.
[DOI](https://doi.org/10.1111/j.1540-6261.2008.01310.x).

[8] Hong, H., & Stein, J. C. (2007). Disagreement and the stock market.
Journal of Economic Perspectives, 21(2), 109–128.
[DOI](https://doi.org/10.1257/jep.21.2.109).

[9] Leland, H. E. (1985). Option pricing and replication with transaction
costs. Journal of Finance, 40(5), 1283–1301.
[DOI](https://doi.org/10.1111/j.1540-6261.1985.tb02383.x).

[10] Hull, J. C. (2018). Options, Futures, and Other Derivatives (10th ed.).
Pearson.

[11] LeBaron, B. (2006). Agent-based computational finance. Handbook of
Computational Economics, 2, 1187–1233.
[DOI](https://doi.org/10.1016/S1574-0021(05)02024-1).

[12] Farmer, J. D., & Foley, D. (2009). The economy needs agent-based
modelling. Nature, 460(7256), 685–686.
[DOI](https://doi.org/10.1038/460685a).

[13] Hotta, L. K., Trucíos, C., Valls Pereira, P. L., & Zevallos, M. (2025). Forecasting Bitcoin and Ethereum risk measures through MSGARCH models: Does the specification matter? Brazilian Review of Finance, 23(1), e202503. [DOI](https://doi.org/10.12660/rbfin.v23n1.2025.92777).

[14] Tang, Y., Arias-Calluari, K., Najafi, M. N., Harré, M. S., & Alonso-Marroquin, F. (2025). Stylized facts of high-frequency Bitcoin time series. Fractal and Fractional, 9(10), 635. [DOI](https://doi.org/10.3390/fractalfract9100635).

[15] Woebbeking, F. (2021). Cryptocurrency volatility markets. Digital Finance, 3, 273–298. [DOI](https://doi.org/10.1007/s42521-021-00037-3).

Data source: [Binance Public Data: monthly BTC/USDT spot archives, daily candles](https://data.binance.vision/?prefix=data/spot/monthly/klines/BTCUSDT/1d/).
