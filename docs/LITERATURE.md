# Literature Notes

These notes support the model description and literature review. Bibliographic
information and relevance were checked against publication pages, abstracts,
and available texts. The notes do not claim a complete derivation of every
result. Cite sources in the report body and distinguish motivating principles
from algorithms actually reproduced in the implementation.

## Heterogeneous trading strategies

Chiarella, C., Iori, G., & Perelló, J. (2009). The impact of heterogeneous
trading rules on the limit order book and order flows. *Journal of Economic
Dynamics and Control, 33*(3), 525–537.

- [DOI](https://doi.org/10.1016/j.jedc.2008.08.001)
- [Preprint](https://arxiv.org/abs/0711.3581)
- Question and method: how fundamentalist, chartist, and noise components
  influence prices and orders in an agent-based limit order market.
- Finding: chartist behaviour is important for heavy tails and volatility
  clustering in the authors' model.
- Use: motivate heterogeneous strategies in `agents.py` and market-composition
  comparisons. Focus on the introduction, expectations, and order formation.
- Difference: this project uses separate heuristic strategies and dealer
  execution, without the paper's utility optimisation or full LOB. Its results
  do not establish that our model reproduces the same statistical properties.
- Citation location: the description of fundamentalists, trend followers,
  noise traders, and the rationale for behavioural heterogeneity.

## Inventory risk and dealer quotes

Avellaneda, M., & Stoikov, S. (2008). High-frequency trading in a limit order
book. *Quantitative Finance, 8*(3), 217–224.

- [DOI](https://doi.org/10.1080/14697680701381228)
- [Author-hosted text](https://math.nyu.edu/inmemoriam/avellaneda/HighFrequencyTrading.pdf)
- Question and method: choosing bid/ask quotes under inventory risk using an
  optimisation problem with stochastic prices and order arrivals.
- Finding: quote placement depends on inventory and the market maker's risk attitude.
- Use: explain why excess BTC inventory shifts quotes down and an inventory
  shortage shifts them up. Read the inventory-risk and reservation-price sections.
- Difference: `SpotDealer` applies a prescribed heuristic shift, not the paper's
  optimal strategy. Our coefficients cannot be attributed to this paper without
  an explicit derivation or parameter mapping.
- Citation location: the economic rationale for inventory-sensitive quotes.

## Order flow, depth, and price impact

Cont, R., Kukanov, A., & Stoikov, S. (2014). The price impact of order book
events. *Journal of Financial Econometrics, 12*(1), 47–88.

- [DOI](https://doi.org/10.1093/jjfinec/nbt003)
- [Preprint](https://arxiv.org/abs/1011.6402)
- Question and method: the relation between price changes and order book
  imbalance, studied using data on 50 US stocks.
- Finding: short-interval price changes are approximately linear in order-flow
  imbalance, with impact decreasing as depth increases.
- Use: motivate the dependence on executed flow and available depth in
  `simulation.py`. Read the OFI definition and depth results.
- Difference: the paper's OFI includes submissions and cancellations, whereas
  our Q contains only signed executed taker volume. Our D also differs from the
  paper's depth measure. The exponential reference update is a project assumption,
  not a fitted BTC law or a formula reproduced from the paper.
- Citation location: reference-price dynamics and their limitations.

## Empirical return properties

Cont, R. (2001). Empirical properties of asset returns: stylized facts and
statistical issues. *Quantitative Finance, 1*(2), 223–236.

- [Taylor & Francis DOI](https://doi.org/10.1080/713665670)
- [Original IOP publisher DOI](https://doi.org/10.1088/1469-7688/1/2/304)
- [Available copy](https://www.finance.martinsewell.com/stylized-facts/dependence/Cont2001.pdf)
- Question and method: a review of distributional and temporal properties of
  financial returns across different instruments.
- Use: motivate checks of tails, return autocorrelation, and absolute-return
  autocorrelation in `btc_comparison.py` and `spot_validation.py`.
- Difference: the article is not about Bitcoin. Properties must first be
  demonstrated in our BTC data and then checked in simulations. Kurtosis alone
  does not establish a particular power-law tail.
- Citation location: empirical validation criteria.

## Completing the project bibliography

The project requires at least eight distinct sources, including at least five
peer-reviewed articles or working papers with DOI/arXiv identifiers. This is a
project-wide requirement. Technical documentation does not replace the required
research literature.

The four publications above support the spot model but do not cover the full
question of disagreement and Bitcoin options. Additional sources should address:

- heterogeneous expectations and option demand or prices;
- option valuation, implied volatility, and hedging;
- empirical properties of the BTC options market;
- the selected calibration and statistical testing methods.

Remove duplicate bibliography entries and connect each source to a specific
research question, method, or modelling choice. Adding a citation does not make
an assumed coefficient a literature estimate. The ±1% valuation range, news
volatility, and price-impact coefficients remain assumptions until supported
by a stated calibration or external estimate.
