"""Two description sets for the financial tools.

``NAIVE`` descriptions are vague and easily confused with one another — they are
the "before" state. ``PRECISE`` descriptions state exactly what each tool
returns, when to use it, and (critically) when NOT to use it, pointing at the
correct sibling tool. The tool-selection eval (``eval/tool_selection_eval.py``)
quantifies the accuracy gap between the two.
"""

from __future__ import annotations

# ----------------------------------------------------------------------------
# Vague descriptions — the kind that cause an agent to pick the wrong tool.
# ----------------------------------------------------------------------------
NAIVE_DESCRIPTIONS: dict[str, str] = {
    "get_stock_quote": "Gets stock data for a company.",
    "get_price_history": "Returns stock prices.",
    "get_company_profile": "Gets information about a company.",
    "get_company_financials": "Returns financial data for a company.",
    "get_dividend_history": "Gets dividend data.",
    "search_symbols": "Searches for stocks.",
    "list_restricted_securities": "Lists securities.",
    "get_position_limits": "Gets limits for a fund.",
}

# ----------------------------------------------------------------------------
# Precise descriptions — explicit scope, disambiguation, and parameters.
# ----------------------------------------------------------------------------
PRECISE_DESCRIPTIONS: dict[str, str] = {
    "get_stock_quote": (
        "Return the LATEST single price quote for one ticker: current price, "
        "day change (absolute and percent), trading volume, and market "
        "capitalization. Use for 'what is X trading at now' / current-price "
        "questions. Do NOT use for a time series of past prices (use "
        "get_price_history) or for revenue/earnings (use get_company_financials). "
        "Parameter: symbol — a ticker such as 'AAPL'."
    ),
    "get_price_history": (
        "Return a TIME SERIES of historical daily OHLCV bars (open, high, low, "
        "close, volume) for one ticker over a period. Use for trends, charting, "
        "volatility, or 'how has X moved over the last N months'. Do NOT use for "
        "just the current price (use get_stock_quote). Parameters: symbol; "
        "period — one of 1mo, 3mo, 6mo, 1y, 2y, 5y."
    ),
    "get_company_profile": (
        "Return DESCRIPTIVE reference data about a company: legal name, GICS "
        "sector and industry, listing exchange, country, employee count, and a "
        "business summary. Use to learn what a company does or which sector it "
        "belongs to. Do NOT use for prices (get_stock_quote) or accounting "
        "figures (get_company_financials). Parameter: symbol."
    ),
    "get_company_financials": (
        "Return summary ANNUAL financial-statement figures for a company: "
        "revenue, net income, total assets, total liabilities, EPS, and profit "
        "margin. Use for fundamentals, profitability, and balance-sheet "
        "questions. Do NOT use for share price (get_stock_quote) or dividends "
        "(get_dividend_history). Parameter: symbol."
    ),
    "get_dividend_history": (
        "Return the DIVIDEND payment history for one ticker: each ex-dividend "
        "date and cash amount, plus the trailing dividend yield. Use for income, "
        "yield, or payout questions. Do NOT use for earnings or net income "
        "(get_company_financials). Parameter: symbol."
    ),
    "search_symbols": (
        "Resolve a company NAME or partial ticker into matching ticker symbols. "
        "Use first when the user names a company but not its ticker, to discover "
        "the symbol other tools require. Do NOT use when a ticker is already "
        "known. Parameter: query — a company name or symbol fragment."
    ),
    "list_restricted_securities": (
        "Return the firm's RESTRICTED SECURITIES list — tickers that funds may "
        "not initiate or increase a position in — with the reason and effective "
        "date for each. Use for restricted-list / trading-prohibition checks. "
        "Do NOT use for per-fund concentration limits (get_position_limits). "
        "Takes no parameters."
    ),
    "get_position_limits": (
        "Return the concentration limits for one named fund: the maximum "
        "single-position percentage and maximum single-sector percentage of net "
        "asset value. Use for concentration / limit checks on a specific fund. "
        "Do NOT use for the restricted list (list_restricted_securities). "
        "Parameter: fund — a fund name such as 'Growth Fund'."
    ),
}
