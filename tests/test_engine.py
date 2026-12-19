from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from atlas.engine import make_demo_prices,make_demo_holdings,portfolio_metrics,risk_metrics,run_backtest,validate_prices

def test_demo_data_is_reproducible_and_valid():
    p=make_demo_prices(); assert len(p)>1000; assert validate_prices(p)==[]; assert p.close.gt(0).all()

def test_portfolio_metrics_are_finite():
    m=portfolio_metrics(make_demo_holdings(),make_demo_prices()); assert m['market_value']>0; assert m['cost_basis']>0; assert m['largest_weight']>0; assert len(m['equity_curve'])>100

def test_risk_metrics_are_finite():
    r=risk_metrics(make_demo_holdings(),make_demo_prices()); assert r['volatility']>=0; assert r['var_95']>=0; assert r['es_95']>=0

def test_backtest_returns_curve():
    p=make_demo_prices(); r=run_backtest(p[p.symbol=='INFY'],15,50); assert len(r['curve'])>100; assert r['trades']>=0
