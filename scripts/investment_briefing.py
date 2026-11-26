"""Generate the market-data and technical input for a scheduled briefing."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from datetime import datetime, timedelta
import json
import logging
import math
import sys
from zoneinfo import ZoneInfo

import pandas as pd

from data_provider import DataFetcherManager
from src.core.trading_calendar import get_market_for_stock, is_market_open
from src.services.stock_list_parser import ParseStatus, parse_analysis_target
from src.stock_analyzer import StockTrendAnalyzer


BEIJING = ZoneInfo("Asia/Shanghai")
MARKET_TIMEZONES = {"cn": BEIJING, "us": ZoneInfo("America/New_York")}
SLOT_MARKETS = {"08:00": "cn", "12:00": "cn", "20:00": "us"}
logger = logging.getLogger(__name__)


def finite_values(values):
    return {
        key: None if isinstance(value, float) and not math.isfinite(value) else value
        for key, value in values.items()
    }


def previous_session(market, today):
    session = today - timedelta(days=1)
    while not is_market_open(market, session):
        session -= timedelta(days=1)
    return session


def analyze_stock(code, manager, session_date, include_quote):
    stock = {"code": code}
    if include_quote:
        try:
            quote = manager.get_realtime_quote(code, log_final_failure=False)
            stock["quote"] = finite_values(quote.to_dict()) if quote else None
        except Exception:
            logger.exception("Quote failed for %s", code)
            stock["quote"] = None

    # The current session may be in progress. Keep partial bars out of daily indicators.
    end = session_date
    start = end - timedelta(days=120)
    try:
        frame, source = manager.get_daily_data(
            code, start_date=start.isoformat(), end_date=end.isoformat()
        )
        if frame.empty:
            stock["history_status"] = "unavailable"
            return stock

        dates = pd.to_datetime(frame["date"], errors="coerce")
        history = frame.loc[dates.dt.date.le(end)].sort_values("date").drop_duplicates("date")
        if history.empty:
            stock["history_status"] = "unavailable"
            return stock

        latest = history.iloc[-1]
        stock.update(
            history_status="ok" if len(history) >= 20 else "insufficient",
            daily_is_stale=pd.Timestamp(latest["date"]).date() != session_date,
            daily_source=source,
            daily_session=pd.Timestamp(latest["date"]).date().isoformat(),
            daily_bar=finite_values({
                field: float(latest[field])
                for field in ("open", "high", "low", "close", "volume")
                if field in latest and pd.notna(latest[field])
            }),
            daily_rows=len(history),
        )
        if len(history) >= 20:
            stock["technical"] = finite_values(StockTrendAnalyzer().analyze(history, code).to_dict())
    except Exception:
        logger.exception("Daily analysis failed for %s", code)
        stock["history_status"] = "failed"
    return stock


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot", choices=SLOT_MARKETS, required=True, help="Beijing briefing slot")
    parser.add_argument("--stocks", required=True, help="Comma-separated analysis codes")
    args = parser.parse_args()

    market = SLOT_MARKETS[args.slot]
    codes = list(dict.fromkeys(code.strip() for code in args.stocks.split(",") if code.strip()))
    markets = {
        "cn" if parse_analysis_target(code).asset_type == ParseStatus.INDEX
        else get_market_for_stock(code)
        for code in codes
    }
    if markets != {market}:
        parser.error(f"Provide supported {market} codes for slot {args.slot}")

    now = datetime.now(BEIJING)
    session_date = now.astimezone(MARKET_TIMEZONES[market]).date()
    result = {
        "slot": args.slot,
        "market": market,
        "market_date": session_date.isoformat(),
        "started_at": now.isoformat(timespec="seconds"),
        "market_open_on_date": is_market_open(market, session_date),
        "stocks": [],
    }
    with redirect_stdout(sys.stderr):
        if result["market_open_on_date"]:
            completed_session = previous_session(market, session_date)
            result["expected_daily_session"] = completed_session.isoformat()
            manager = DataFetcherManager()
            with ThreadPoolExecutor(max_workers=min(4, len(codes))) as pool:
                results = [
                    pool.submit(analyze_stock, code, manager, completed_session, args.slot != "08:00")
                    for code in codes
                ]
                result["stocks"] = [item.result() for item in results]

    result["generated_at"] = datetime.now(BEIJING).isoformat(timespec="seconds")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
