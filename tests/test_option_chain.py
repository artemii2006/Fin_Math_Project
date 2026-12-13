"""Actual trades -> authoritative positions -> constrained hedges -> settlement."""

from dataclasses import replace
import json
from math import nan
from statistics import mean
import unittest

from finmath.agents import Fundamentalist, SpotDealer
from finmath.hedging import HedgeSpec, hedge_journal_rows
from finmath.market import Portfolio
from finmath.options.market import OptionAccountSpec, OptionMarketSpec, SimpleOptionMarket, OptionMarketContext
from finmath.options.positions import OptionContract
from finmath.options.pricing import OptionType
from finmath.options.trading import OptionBook, OptionTrade, settle_option_books
from finmath.simulation import Participant, SimulationConfig, run


def market_spec(**changes):
    p = dict(investor_id="investor", mm_id="mm", base_vol=0.5,
             volatility_source="market", strike=100, expiry_years=3/365,
             contract_id="call", option_fee_rate=0.02)
    p.update(changes)
    return OptionMarketSpec("finmath.options.market:make_option_market", json.dumps(p))


def hedger(trader_id):
    return HedgeSpec(trader_id, "finmath.options.integration:make_hedger", 1000, 0.1,
                     json.dumps(dict(positions=[], volatility_source="market", slippage_bps=200)))


def config(**changes):
    cfg = SimulationConfig(participants=(
        Participant(Fundamentalist("spot", 110, 0.015, 0.5), 1000, 1),
        Participant(SpotDealer("dealer", 5, 1, 2, (0.4,)), 1000, 5),
    ), steps=6, burn_in=0, fee_rate=0.001, initial_history=(100.0,),
        hedgers=(hedger("mm"),), option_accounts=(OptionAccountSpec("investor", 1000),),
        option_markets=(market_spec(),))
    return replace(cfg, **changes)


class OptionChainTests(unittest.TestCase):
    def test_actual_fill_populates_hedger_and_shares_remaining_btc_depth(self):
        record = run(config(), 7).records[0]
        trade = record.option_trades[0]
        report = record.hedge_reports[0]
        self.assertEqual(report.decision.option_book.position_source, "ledger")
        self.assertEqual(report.decision.option_book.positions[0].quantity, -1)
        self.assertLess(report.decision.option_delta_btc, 0)
        self.assertAlmostEqual(report.before.cash, 1000 + trade["total_premium"])
        self.assertAlmostEqual(report.filled_btc, 0.25)
        self.assertGreater(report.unfilled_btc, 0)
        self.assertAlmostEqual(record.volume_btc, 0.4)
        self.assertEqual(sum(p.quantity for a in record.option_positions for p in a.positions), 0)

    def test_both_fee_accounts_conserve_cash_at_every_step(self):
        result = run(config(), 7)
        initial = sum(a.cash for a in result.initial_accounts)
        initial_btc = sum(a.btc for a in result.initial_accounts)
        for r in result.records:
            self.assertAlmostEqual(sum(a.cash for a in r.accounts) + r.fees_collected
                                   + r.option_fees_collected, initial)
            self.assertAlmostEqual(sum(a.btc for a in r.accounts), initial_btc)
        self.assertGreater(result.records[-1].option_fees_collected, 0)

    def test_expiry_settles_once_at_final_mark_and_stays_out_of_hedge_cash(self):
        result = run(config(), 7)
        r = result.records[2]
        self.assertEqual(len(r.option_settlements), 2)
        self.assertAlmostEqual(sum(s["payoff"] for s in r.option_settlements), 0)
        self.assertTrue(all(s["S_T"] == r.closing_spot for s in r.option_settlements))
        self.assertTrue(all(not a.positions for a in r.option_positions))
        report = r.hedge_reports[0]
        payment = sum(s["payoff"] for s in r.option_settlements if s["trader_id"] == "mm")
        self.assertLess(payment, 0)
        self.assertAlmostEqual(report.settlement_cash_flow, payment)
        self.assertAlmostEqual(report.after.cash + payment, report.after_settlement.cash)
        self.assertEqual(report.decision.option_delta_btc, 0)
        for later in result.records[3:]:
            self.assertEqual(later.option_settlements, ())
            self.assertEqual(later.hedge_reports[0].decision.option_delta_btc, 0)
        row = hedge_journal_rows(result.records)[2]
        self.assertAlmostEqual(row["settlement_cash_flow"], payment)

    def test_option_and_hedge_prices_share_the_flow_provisional_mark(self):
        r = run(config(dealer_anchor="order_flow", price_mark="flow_reference", flow_impact=0.03), 7).records[0]
        observed = r.option_ivs[0]
        report = r.hedge_reports[0]
        self.assertEqual(observed["spot"], report.decision_spot)
        self.assertNotAlmostEqual(observed["spot"], r.trades[0].price)

    def test_two_books_aggregate_positions_and_fees_without_double_counting(self):
        cfg = config(option_markets=(market_spec(), market_spec(contract_id="call2", expiry_years=4/365)))
        result = run(cfg, 7)
        self.assertEqual(len(result.records[0].hedge_reports[0].decision.option_book.positions), 2)
        self.assertEqual(len(result.records[2].option_settlements), 2)
        self.assertEqual(len(result.records[3].option_settlements), 2)
        for r in result.records:
            self.assertAlmostEqual(sum(a.cash for a in r.accounts) + r.fees_collected
                                   + r.option_fees_collected, 4000)
        self.assertEqual(result, run(cfg, 7))
        self.assertEqual(len(result.option_plugins), 2)
        self.assertTrue(all(p.module_sha256 for p in result.option_plugins))

    def test_long_option_account_keeps_residual_risk_without_short_btc(self):
        cfg = config(option_accounts=(), hedgers=(hedger("mm"), replace(hedger("investor"), initial_btc=0)))
        r = run(cfg, 7).records[0]
        report = next(h for h in r.hedge_reports if h.before.trader_id == "investor")
        self.assertGreater(report.decision.option_delta_btc, 0)
        self.assertGreater(report.requested_btc, 0)
        self.assertEqual(report.filled_btc, 0)
        self.assertEqual(report.after.btc, 0)
        self.assertGreater(report.residual_delta_at_decision, 0)

    def test_off_grid_expiry_uses_first_endpoint_and_records_original_expiry(self):
        result = run(config(option_markets=(market_spec(expiry_years=2.5/365),)), 7)
        self.assertEqual(result.records[1].option_settlements, ())
        event = result.records[2].option_settlements[0]
        self.assertEqual(event["expiry_years"], 2.5/365)
        self.assertAlmostEqual(event["time_years"], 3/365)

    def test_registration_and_mixed_position_sources_fail_explicitly(self):
        with self.assertRaises(ValueError):
            config(option_accounts=(OptionAccountSpec("mm", 1000),))
        with self.assertRaisesRegex(ValueError, "Unregistered"):
            run(config(option_accounts=()), 7)
        with self.assertRaises(ValueError):
            OptionMarketSpec("invalid", "{}")
        with self.assertRaises(ValueError):
            OptionMarketSpec("finmath.options.market:make_option_market", '{"x": NaN}')
        with self.assertRaises(ValueError):
            OptionMarketSpec("finmath.options.market:make_option_market", "{}", initial_cash=100)


class OptionLedgerFailureTests(unittest.TestCase):
    def setUp(self):
        self.contract = OptionContract("c", OptionType.CALL, 100, 1)
        self.portfolios = {"a": Portfolio(100, 0), "b": Portfolio(100, 0)}

    def test_invalid_iv_and_self_trade_do_not_partly_transfer_premium(self):
        book = OptionBook()
        with self.assertRaises(ValueError):
            book.apply_trade(OptionTrade(0,"a","b",self.contract,1,10), self.portfolios, iv_for_book=0)
        self.assertEqual((self.portfolios['a'].cash,self.portfolios['b'].cash), (100,100))
        self.assertEqual(book.positions, {})
        with self.assertRaises(ValueError):
            OptionTrade(0,"a","a",self.contract,1,10)
        with self.assertRaises(ValueError):
            OptionTrade(0,"a","b",self.contract,nan,10)

    def test_contract_id_collision_cannot_move_more_cash(self):
        book = OptionBook()
        book.apply_trade(OptionTrade(0,"a","b",self.contract,1,10),self.portfolios,0.5)
        bad = replace(self.contract, strike=200)
        with self.assertRaises(ValueError):
            book.apply_trade(OptionTrade(1,"a","b",bad,1,10),self.portfolios,0.5)
        self.assertEqual(self.portfolios['a'].cash,90)
        self.assertEqual(len(book.trades),1)

    def test_multiple_book_shortfall_is_atomic(self):
        books = [OptionBook(),OptionBook()]
        p = {"a":Portfolio(100,0),"b":Portfolio(100,0),"poor":Portfolio(0,0)}
        books[0].apply_trade(OptionTrade(0,"a","b",self.contract,1,0),p,0.5)
        books[1].apply_trade(OptionTrade(0,"a","poor",replace(self.contract,id="c2"),1,0),p,0.5)
        with self.assertRaisesRegex(ValueError,"shortfall"):
            settle_option_books(books,1,110,p)
        self.assertEqual([x.cash for x in p.values()],[100,100,0])
        self.assertTrue(all(book.get_positions("a") for book in books))
        self.assertTrue(all(not book.settled_contracts for book in books))

    def test_disagreement_changes_valuations_not_quotes_by_an_unused_parameter(self):
        ids = [f"i{i}" for i in range(10)]
        portfolios = {t:Portfolio(1000,0) for t in ids + ["mm"]}
        p = dict(investor_ids=ids, mm_id="mm", strike=100, expiry_years=1,
                 demand_mode="valuation", D=0.8, seed=7)
        market = SimpleOptionMarket(p,OptionBook())
        self.assertAlmostEqual(mean(market.forecast_factors),1)
        ctx = OptionMarketContext(0,0,1/365,100,(100,),{}, {},portfolios)
        self.assertGreater(len(market.on_step(ctx).trades),0)
        agreed = SimpleOptionMarket(dict(p,D=0),OptionBook())
        self.assertEqual(agreed.on_step(ctx).trades,())
        with self.assertRaisesRegex(ValueError,"D requires"):
            SimpleOptionMarket(dict(p,demand_mode="market_order"),OptionBook())


if __name__ == '__main__':
    unittest.main()
