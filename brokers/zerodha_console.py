"""
Zerodha Kite Login — fetch today's trades via enctoken.
========================================================
Logs in to kite.zerodha.com with user_id + password + TOTP,
obtains enctoken, and uses Kite OMS API to fetch today's trades.
Also supports fetching historical trades from Zerodha Console
via a hybrid curl_cffi + Playwright approach.
No daily access-token refresh needed.

Flow:
  1. Login to kite.zerodha.com/api/login  (user_id + password)
  2. Complete 2FA via /api/twofa           (TOTP or PIN)
  3. Extract 'enctoken' from response cookies
  4. Use enctoken to call Kite OMS /trades endpoint
  5. For historical trades: establish Console session, use Playwright
     to call Console tradebook API with CSRF token
"""

import json
import logging
from datetime import datetime, timedelta

import pandas as pd
from curl_cffi import requests as cffi_requests

from exceptions import BrokerAPIError, BrokerAuthError, BrokerConnectionError

log = logging.getLogger(__name__)

try:
    import pyotp
    PYOTP_AVAILABLE = True
except ImportError:
    PYOTP_AVAILABLE = False

KITE_LOGIN_URL = "https://kite.zerodha.com/api/login"
KITE_TWOFA_URL = "https://kite.zerodha.com/api/twofa"
KITE_TRADES_URL = "https://kite.zerodha.com/oms/trades"
KITE_POSITIONS_URL = "https://kite.zerodha.com/oms/portfolio/positions"
KITE_HOLDINGS_URL = "https://kite.zerodha.com/oms/portfolio/holdings"
KITE_QUOTE_LTP_URL = "https://kite.zerodha.com/oms/quote/ltp"


class ZerodhaConsole:
    """Login to Zerodha via TOTP and fetch today's trades using enctoken."""

    def __init__(self, user_id: str, password: str, totp_secret: str = "",
                 pin: str = ""):
        self.user_id = user_id
        self.password = password
        self.totp_secret = totp_secret
        self.pin = pin
        # curl_cffi impersonates Chrome TLS fingerprint to bypass Cloudflare
        self.session = cffi_requests.Session(impersonate="chrome")
        self.enctoken = None

    def login(self) -> str:
        """Login to Zerodha and obtain enctoken. Returns enctoken string."""
        # Warm up session — visit login page to get initial cookies
        try:
            self.session.get("https://kite.zerodha.com/", timeout=15)
        except Exception:
            pass  # Non-critical, just for cookies

        # Step 1: Login with user_id + password
        resp = self.session.post(KITE_LOGIN_URL, data={
            "user_id": self.user_id,
            "password": self.password,
        }, headers={
            "Referer": "https://kite.zerodha.com/",
            "X-Kite-Version": "3.0.0",
        }, timeout=15)

        if resp.status_code != 200:
            raise BrokerAuthError("Zerodha", f"Login failed (HTTP {resp.status_code}): {resp.text[:200]}")

        data = resp.json()
        if data.get("status") != "success":
            msg = data.get("message", "Unknown error")
            raise BrokerAuthError("Zerodha", f"Login failed: {msg}")

        request_id = data["data"]["request_id"]

        # Step 2: Two-factor authentication
        twofa_value = ""
        twofa_type = "totp"

        if self.totp_secret:
            if not PYOTP_AVAILABLE:
                raise ImportError(
                    "pyotp package required for TOTP. Run: pip install pyotp"
                )
            # Sanitize: strip spaces, dashes, newlines, uppercase
            clean_secret = (
                self.totp_secret.strip()
                .replace(" ", "").replace("-", "")
                .replace("\n", "").replace("\r", "")
                .upper()
            )
            # Remove any base32 padding so we can re-pad correctly
            clean_secret = clean_secret.rstrip("=")

            # Check for non-base32 chars (valid: A-Z, 2-7)
            import re
            invalid = re.findall(r"[^A-Z2-7]", clean_secret)
            if invalid:
                # Secret may be hex-encoded — convert to base32
                import base64
                import binascii
                try:
                    raw_bytes = binascii.unhexlify(
                        self.totp_secret.strip().replace(" ", "")
                    )
                    clean_secret = base64.b32encode(raw_bytes).decode("utf-8").rstrip("=")
                except Exception:
                    raise BrokerAuthError(
                        "Zerodha",
                        f"TOTP secret contains invalid base32 characters: "
                        f"{set(invalid)}. Expected only A-Z and 2-7. "
                        f"Please re-copy the secret from your authenticator setup."
                    )

            # Pad to multiple of 8 (base32 requirement)
            pad = len(clean_secret) % 8
            if pad:
                clean_secret += "=" * (8 - pad)

            totp = pyotp.TOTP(clean_secret)
            twofa_value = totp.now()
            twofa_type = "totp"
        elif self.pin:
            twofa_value = self.pin
            twofa_type = "pin"
        else:
            raise BrokerAuthError(
                "Zerodha",
                "Either TOTP Secret or PIN is required for two-factor auth. "
                "Set one of them in Settings → Zerodha."
            )

        resp = self.session.post(KITE_TWOFA_URL, data={
            "user_id": self.user_id,
            "request_id": request_id,
            "twofa_value": twofa_value,
            "twofa_type": twofa_type,
            "skip_session": "",
        }, headers={
            "Referer": "https://kite.zerodha.com/",
            "X-Kite-Version": "3.0.0",
        }, timeout=15)

        if resp.status_code != 200:
            raise BrokerAuthError("Zerodha", f"2FA failed (HTTP {resp.status_code}): {resp.text[:200]}")

        # Extract enctoken from cookies
        self.enctoken = resp.cookies.get("enctoken")
        if not self.enctoken:
            # Try from response headers or json
            data = resp.json()
            if data.get("status") != "success":
                raise BrokerAuthError("Zerodha", f"2FA failed: {data.get('message', 'Unknown error')}")
            # Some versions return enctoken in response
            self.enctoken = data.get("data", {}).get("enctoken", "")

        if not self.enctoken:
            raise BrokerAuthError(
                "Zerodha",
                "Could not obtain enctoken after login. "
                "Check credentials and try again."
            )

        # Set enctoken cookie for Console domain as well
        self.session.cookies.set("enctoken", self.enctoken, domain=".zerodha.com")

        return self.enctoken

    def fetch_today_trades(self) -> pd.DataFrame:
        """Fetch today's trades from Kite OMS using enctoken.
        Returns a standardized DataFrame."""
        if not self.enctoken:
            self.login()

        headers = {
            "Authorization": f"enctoken {self.enctoken}",
        }

        resp = self.session.get(KITE_TRADES_URL, headers=headers)

        if resp.status_code == 403:
            # Token expired, try re-login
            self.login()
            headers["Authorization"] = f"enctoken {self.enctoken}"
            resp = self.session.get(KITE_TRADES_URL, headers=headers)

        if resp.status_code != 200:
            raise BrokerAPIError(
                "Zerodha", f"Kite OMS error (HTTP {resp.status_code}): {resp.text[:300]}"
            )

        data = resp.json()
        if data.get("status") != "success":
            raise BrokerAPIError("Zerodha", f"Kite OMS error: {data.get('message', resp.text[:200])}")

        records = data.get("data", [])
        if not records:
            return pd.DataFrame()

        df = pd.DataFrame(records)
        return self._standardize(df)

    def fetch_positions(self) -> pd.DataFrame:
        """Fetch current positions from Kite OMS using enctoken.
        Returns a standardized DataFrame compatible with the Open Positions page."""
        if not self.enctoken:
            self.login()

        headers = {"Authorization": f"enctoken {self.enctoken}"}
        resp = self.session.get(KITE_POSITIONS_URL, headers=headers)

        if resp.status_code == 403:
            self.login()
            headers["Authorization"] = f"enctoken {self.enctoken}"
            resp = self.session.get(KITE_POSITIONS_URL, headers=headers)

        if resp.status_code != 200:
            raise BrokerAPIError("Zerodha", f"Kite OMS error (HTTP {resp.status_code}): {resp.text[:300]}")

        data = resp.json()
        if data.get("status") != "success":
            raise BrokerAPIError("Zerodha", f"Kite OMS error: {data.get('message', resp.text[:200])}")

        net = data.get("data", {}).get("net", [])
        if not net:
            return pd.DataFrame()

        df = pd.DataFrame(net)
        std = self._standardize_positions(df)
        # Filter out squared-off positions (qty=0) — only return truly open ones
        if not std.empty and "qty" in std.columns:
            std = std[std["qty"] != 0].reset_index(drop=True)
        return std

    def fetch_holdings(self) -> pd.DataFrame:
        """Fetch holdings from Kite OMS using enctoken."""
        if not self.enctoken:
            self.login()

        headers = {"Authorization": f"enctoken {self.enctoken}"}
        resp = self.session.get(KITE_HOLDINGS_URL, headers=headers)

        if resp.status_code == 403:
            self.login()
            headers["Authorization"] = f"enctoken {self.enctoken}"
            resp = self.session.get(KITE_HOLDINGS_URL, headers=headers)

        if resp.status_code != 200:
            raise BrokerAPIError("Zerodha", f"Kite OMS error (HTTP {resp.status_code}): {resp.text[:300]}")

        data = resp.json()
        if data.get("status") != "success":
            raise BrokerAPIError("Zerodha", f"Kite OMS error: {data.get('message', resp.text[:200])}")

        records = data.get("data", [])
        if not records:
            return pd.DataFrame()

        df = pd.DataFrame(records)
        return self._standardize_holdings(df)

    def fetch_ltp(self, instruments: list) -> dict:
        """Fetch last traded prices for given instruments.

        Args:
            instruments: List of 'EXCHANGE:SYMBOL' strings,
                         e.g. ['NFO:NIFTY2530622500CE', 'NSE:RELIANCE']

        Returns:
            Dict mapping instrument string -> LTP float.
            e.g. {'NFO:NIFTY2530622500CE': 125.50, 'NSE:RELIANCE': 2300.0}
        """
        if not instruments:
            return {}
        if not self.enctoken:
            self.login()

        headers = {"Authorization": f"enctoken {self.enctoken}"}
        # Kite OMS accepts multiple 'i' query params
        params = "&".join(f"i={inst}" for inst in instruments)
        url = f"{KITE_QUOTE_LTP_URL}?{params}"

        resp = self.session.get(url, headers=headers, timeout=10)
        if resp.status_code == 403:
            self.login()
            headers["Authorization"] = f"enctoken {self.enctoken}"
            resp = self.session.get(url, headers=headers, timeout=10)

        if resp.status_code != 200:
            log.warning(f"LTP fetch failed (HTTP {resp.status_code})")
            return {}

        data = resp.json()
        if data.get("status") != "success":
            log.warning(f"LTP fetch error: {data.get('message', '')}")
            return {}

        result = {}
        for key, val in data.get("data", {}).items():
            result[key] = val.get("last_price", 0)
        return result

    def _standardize_positions(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Kite position data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["symbol"] = df.get("tradingsymbol", "")
        std["exchange"] = df.get("exchange", "")
        std["instrument_type"] = df.get("instrument_type", "")
        std["product"] = df.get("product", "")
        std["qty"] = pd.to_numeric(df.get("quantity", 0))
        std["buy_qty"] = pd.to_numeric(df.get("buy_quantity", 0))
        std["sell_qty"] = pd.to_numeric(df.get("sell_quantity", 0))
        std["buy_price"] = pd.to_numeric(df.get("buy_price", 0))
        std["sell_price"] = pd.to_numeric(df.get("sell_price", 0))
        std["avg_price"] = pd.to_numeric(df.get("average_price", 0))
        std["ltp"] = pd.to_numeric(df.get("last_price", 0))
        std["multiplier"] = pd.to_numeric(df.get("multiplier", 1))
        std["pnl"] = pd.to_numeric(df.get("pnl", 0))
        api_unrealized = pd.to_numeric(df.get("unrealised", 0))
        std["realized_pnl"] = pd.to_numeric(df.get("realised", 0))
        # Kite API's 'unrealised' can be 0 after market hours even when
        # positions are open. Compute manually as fallback.
        manual_unrealized = std["qty"] * (std["ltp"] - std["avg_price"]) * std["multiplier"]
        std["unrealized_pnl"] = api_unrealized.where(
            api_unrealized != 0, manual_unrealized
        )
        std["overnight_qty"] = pd.to_numeric(df.get("overnight_quantity", 0))
        std["is_carry_forward"] = std["overnight_qty"] != 0
        std["broker"] = "Zerodha"
        std["day_change"] = std["ltp"] - std["avg_price"]
        std["day_change_pct"] = std.apply(
            lambda r: (r["day_change"] / r["avg_price"] * 100)
            if r["avg_price"] != 0 else 0, axis=1
        )
        return std

    def _standardize_holdings(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Kite holdings data to journal standard format."""
        if df.empty:
            return df
        std = pd.DataFrame()
        std["symbol"] = df.get("tradingsymbol", "")
        std["exchange"] = df.get("exchange", "")
        std["isin"] = df.get("isin", "")
        std["qty"] = pd.to_numeric(df.get("quantity", 0))
        std["avg_price"] = pd.to_numeric(df.get("average_price", 0))
        std["ltp"] = pd.to_numeric(df.get("last_price", 0))
        std["invested_value"] = std["qty"] * std["avg_price"]
        std["current_value"] = std["qty"] * std["ltp"]
        std["pnl"] = std["current_value"] - std["invested_value"]
        std["pnl_pct"] = std.apply(
            lambda r: (r["pnl"] / r["invested_value"] * 100)
            if r["invested_value"] != 0 else 0, axis=1
        )
        std["day_change"] = pd.to_numeric(df.get("day_change", 0))
        std["day_change_pct"] = pd.to_numeric(df.get("day_change_percentage", 0))
        std["broker"] = "Zerodha"
        return std

    def _standardize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Console tradebook response to journal standard format."""
        if df.empty:
            return df

        std = pd.DataFrame()

        # trade_id
        std["trade_id"] = df.get("trade_id", df.get("trade_no", ""))

        # trade_date — Console returns various date column names
        date_col = None
        for col in ["fill_timestamp", "trade_date", "order_timestamp",
                     "order_execution_time"]:
            if col in df.columns:
                date_col = col
                break
        if date_col:
            std["trade_date"] = pd.to_datetime(df[date_col], errors="coerce")
        else:
            std["trade_date"] = pd.NaT

        # symbol
        std["symbol"] = df.get("tradingsymbol",
                        df.get("symbol",
                        df.get("instrument", "")))

        # exchange
        std["exchange"] = df.get("exchange", "")

        # instrument_type
        std["instrument_type"] = df.get("instrument_type",
                                 df.get("series", ""))

        # side (buy/sell)
        side_col = None
        for col in ["trade_type", "transaction_type", "side", "type"]:
            if col in df.columns:
                side_col = col
                break
        if side_col:
            std["side"] = df[side_col].astype(str).str.strip().str.upper()
            std["side"] = std["side"].replace({"B": "BUY", "S": "SELL"})
        else:
            std["side"] = "BUY"

        # qty
        qty_col = None
        for col in ["quantity", "filled_quantity", "qty", "traded_quantity"]:
            if col in df.columns:
                qty_col = col
                break
        std["qty"] = pd.to_numeric(
            df[qty_col] if qty_col else 0, errors="coerce"
        ).fillna(0).abs()

        # price
        price_col = None
        for col in ["price", "average_price", "avg_price", "trade_price"]:
            if col in df.columns:
                price_col = col
                break
        std["price"] = pd.to_numeric(
            df[price_col] if price_col else 0, errors="coerce"
        ).fillna(0)

        # product / order_type
        std["product"] = df.get("product", "")
        std["order_type"] = df.get("order_type", "")

        # broker
        std["broker"] = "Zerodha"

        # segment from exchange
        exchange_segment = {
            "NSE": "Equity", "BSE": "Equity",
            "NFO": "F&O", "BFO": "F&O",
            "MCX": "Commodity", "CDS": "Currency",
        }
        std["segment"] = std["exchange"].map(exchange_segment).fillna("Other")

        # margin_type from product
        product_margin = {
            "MIS": "MIS (Intraday)", "NRML": "NRML (Overnight)",
            "CNC": "CNC (Delivery)", "CO": "CO", "BO": "BO",
        }
        if "product" in std.columns:
            std["margin_type"] = std["product"].map(product_margin).fillna(
                std["product"]
            )
        else:
            std["margin_type"] = ""

        return std

    # ─── Historical Trades via Console ──────────────────────────────────

    def _establish_console_session(self):
        """Visit Console to establish session cookies (kf_session, session).
        Returns the public_token (used as CSRF token) and list of cookies."""
        if not self.enctoken:
            self.login()
        # Ensure enctoken is set on the parent domain
        self.session.cookies.set("enctoken", self.enctoken,
                                 domain=".zerodha.com", path="/")
        resp = self.session.get("https://console.zerodha.com/",
                                allow_redirects=True, timeout=20)
        if resp.status_code != 200:
            raise BrokerConnectionError(
                "Zerodha", f"Failed to reach Console (HTTP {resp.status_code})")

        # Extract public_token (= CSRF token)
        public_token = None
        cookies = []
        for cookie in self.session.cookies.jar:
            cookies.append({
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain or ".zerodha.com",
                "path": cookie.path or "/",
            })
            if cookie.name == "public_token":
                public_token = cookie.value

        if not public_token:
            raise BrokerAuthError("Zerodha", "Could not obtain CSRF token from Console session")

        return public_token, cookies

    def fetch_historical_trades(self, from_date, to_date,
                                segments=None,
                                progress_callback=None) -> pd.DataFrame:
        """Fetch historical trades from Zerodha Console tradebook API.

        Uses a hybrid approach:
          1. curl_cffi login (bypasses Cloudflare TLS fingerprinting)
          2. Visit Console to establish session + get CSRF token
          3. Playwright headless browser calls Console API with CSRF token

        Args:
            from_date: Start date (date object or 'YYYY-MM-DD' string)
            to_date: End date (date object or 'YYYY-MM-DD' string)
            segments: List of segments to fetch. Default: ['FO', 'EQ', 'COM']
                      Valid values: 'EQ' (Equity), 'FO' (F&O), 'COM' (Commodity)
            progress_callback: Optional callable(message: str) for progress updates

        Returns:
            Standardized DataFrame of trades, ready for save_trades().
        """
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise ImportError(
                "Playwright is required for historical trade fetch. "
                "Run: pip install playwright && python -m playwright install chromium"
            )

        if segments is None:
            segments = ["FO", "EQ", "COM"]

        # Normalize dates to date objects for chunking
        if isinstance(from_date, str):
            from_date = datetime.strptime(from_date, "%Y-%m-%d").date()
        if isinstance(to_date, str):
            to_date = datetime.strptime(to_date, "%Y-%m-%d").date()

        def _progress(msg):
            log.info(msg)
            if progress_callback:
                progress_callback(msg)

        # Build 7-day date chunks (Console API caps results per request)
        CHUNK_DAYS = 7
        date_chunks = []
        chunk_start = from_date
        while chunk_start <= to_date:
            chunk_end = min(chunk_start + timedelta(days=CHUNK_DAYS - 1), to_date)
            date_chunks.append((chunk_start.strftime("%Y-%m-%d"),
                                chunk_end.strftime("%Y-%m-%d")))
            chunk_start = chunk_end + timedelta(days=1)

        total_chunks = len(date_chunks) * len(segments)
        _progress(f"Date range split into {len(date_chunks)} chunk(s) "
                  f"× {len(segments)} segment(s) = {total_chunks} API calls")

        # Step 1: Login + establish Console session
        _progress("Logging into Zerodha...")
        if not self.enctoken:
            self.login()
        _progress("Establishing Console session...")
        csrf_token, cookies = self._establish_console_session()

        # Step 2: Playwright — transfer cookies and call tradebook API
        _progress("Launching headless browser for Console API...")
        all_trades = []
        import time as _time

        MAX_RETRIES = 5       # retry PENDING chunks up to 5 times
        RETRY_DELAY = 8       # seconds between retries

        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=["--ignore-certificate-errors", "--no-sandbox"],
            )
            context = browser.new_context(ignore_https_errors=True)
            context.add_cookies(cookies)
            page = context.new_page()

            # Navigate to Console tradebook (establishes JS session)
            page.goto("https://console.zerodha.com/reports/tradebook",
                       timeout=30000)
            page.wait_for_load_state("networkidle", timeout=20000)

            if "kite.zerodha.com" in page.url:
                browser.close()
                raise BrokerAuthError(
                    "Zerodha",
                    "Console session expired — redirected to Kite login. "
                    "Please try again."
                )

            _first_call = [True]  # mutable flag for diagnostic logging

            def _fetch_one_page(api_url):
                """Call Console tradebook API, return (trades, state, pagination)."""
                result = page.evaluate(
                    """async ([url, csrf]) => {
                        try {
                            const resp = await fetch(url, {
                                headers: { 'X-CSRFToken': csrf },
                                credentials: 'include',
                            });
                            const text = await resp.text();
                            return { status: resp.status, text: text };
                        } catch(e) {
                            return { status: 0, text: e.message };
                        }
                    }""",
                    [api_url, csrf_token],
                )

                # Log first API response for diagnostics
                if _first_call[0]:
                    _first_call[0] = False
                    resp_preview = result.get("text", "")[:300]
                    _progress(f"  [DEBUG] First API call: HTTP {result['status']}, "
                              f"response: {resp_preview}")

                if result["status"] == 200:
                    data = json.loads(result["text"])
                    payload = data.get("data", {})
                    state = (payload.get("state", "?")
                             if isinstance(payload, dict) else "?")
                    trades = (payload.get("result", [])
                              if isinstance(payload, dict) else [])
                    pagination = (payload.get("pagination", {})
                                  if isinstance(payload, dict) else {})
                    return (trades if isinstance(trades, list) else [],
                            state, pagination)
                return [], f"HTTP_{result['status']}", {}

            def _fetch_chunk(base_url):
                """Fetch ALL pages for a tradebook chunk URL."""
                # Page 1
                trades, state, pagination = _fetch_one_page(base_url)
                if state != "SUCCESS" or not trades:
                    return trades, state

                all_chunk_trades = list(trades)
                total_pages = 1

                # Parse pagination to determine if more pages exist
                if isinstance(pagination, dict) and pagination:
                    _progress(f"  Pagination: {pagination}")
                    total_pages = (pagination.get("total_pages")
                                   or pagination.get("totalPages")
                                   or pagination.get("pages")
                                   or 1)

                # Fetch remaining pages
                for pg in range(2, int(total_pages) + 1):
                    sep = "&" if "?" in base_url else "?"
                    pg_url = f"{base_url}{sep}page={pg}"
                    pg_trades, pg_state, _ = _fetch_one_page(pg_url)
                    if pg_trades:
                        _progress(f"    page {pg}: {len(pg_trades)} trades")
                        all_chunk_trades.extend(pg_trades)
                    else:
                        _progress(f"    page {pg}: 0 trades (state={pg_state})")
                        break

                if total_pages > 1:
                    _progress(f"  Total across {total_pages} pages: "
                              f"{len(all_chunk_trades)} trades")
                return all_chunk_trades, state

            # ── Pass 1: fetch all chunks, collect PENDING ones ──
            pending_chunks = []   # list of (seg, chunk_from, chunk_to, api_url)

            for seg in segments:
                seg_total = 0
                for chunk_from, chunk_to in date_chunks:
                    _progress(f"Fetching {seg} trades ({chunk_from} to {chunk_to})...")
                    try:
                        api_url = (f"/api/reports/tradebook?from_date={chunk_from}"
                                   f"&to_date={chunk_to}&segment={seg}")
                        trades, state = _fetch_chunk(api_url)
                        if trades:
                            _progress(f"  {seg} ({chunk_from}→{chunk_to}): "
                                      f"{len(trades)} trades")
                            seg_total += len(trades)
                            all_trades.extend(trades)
                        elif state == "PENDING":
                            _progress(f"  {seg} ({chunk_from}→{chunk_to}): "
                                      f"PENDING (will retry)")
                            pending_chunks.append(
                                (seg, chunk_from, chunk_to, api_url))
                        else:
                            _progress(f"  {seg} ({chunk_from}→{chunk_to}): "
                                      f"0 trades (state={state})")
                    except Exception as e:
                        _progress(f"  {seg} ({chunk_from}→{chunk_to}): Error — {e}")
                if seg_total:
                    _progress(f"  {seg} total: {seg_total} trades")

            # ── Pass 2+: retry PENDING chunks with delays ──
            for attempt in range(1, MAX_RETRIES + 1):
                if not pending_chunks:
                    break
                _progress(f"Retry {attempt}/{MAX_RETRIES}: "
                          f"{len(pending_chunks)} PENDING chunk(s), "
                          f"waiting {RETRY_DELAY}s...")
                _time.sleep(RETRY_DELAY)

                still_pending = []
                for seg, chunk_from, chunk_to, api_url in pending_chunks:
                    try:
                        trades, state = _fetch_chunk(api_url)
                        if trades:
                            _progress(f"  ✅ {seg} ({chunk_from}→{chunk_to}): "
                                      f"{len(trades)} trades")
                            all_trades.extend(trades)
                        elif state == "PENDING":
                            still_pending.append(
                                (seg, chunk_from, chunk_to, api_url))
                        else:
                            _progress(f"  {seg} ({chunk_from}→{chunk_to}): "
                                      f"0 trades (state={state})")
                    except Exception as e:
                        _progress(f"  {seg} ({chunk_from}→{chunk_to}): "
                                  f"Error — {e}")
                pending_chunks = still_pending

            if pending_chunks:
                _progress(f"⚠ {len(pending_chunks)} chunk(s) still PENDING "
                          f"after {MAX_RETRIES} retries")

            browser.close()

        if not all_trades:
            _progress("No historical trades found for the selected range.")
            return pd.DataFrame()

        _progress(f"Raw trades collected: {len(all_trades)}")

        # Log raw field names from the first trade for diagnostics
        if all_trades:
            sample = all_trades[0]
            _progress(f"  Raw API fields: {list(sample.keys())}")
            # Check for order_id variants
            for key in ("order_id", "order_no", "oms_order_id",
                         "order_number", "orderId"):
                if key in sample:
                    _progress(f"  order_id key found: '{key}' = "
                              f"'{sample[key]}'")

        # Deduplicate by trade_id (pagination or retries may return overlaps)
        df = pd.DataFrame(all_trades)
        if "trade_id" in df.columns:
            before_dedup = len(df)
            df = df.drop_duplicates(subset=["trade_id"], keep="first")
            if len(df) < before_dedup:
                _progress(f"  Deduplicated: {before_dedup} → {len(df)} "
                          f"({before_dedup - len(df)} duplicates removed)")

        # Qty balance diagnostic — log symbols with buy ≠ sell
        if "tradingsymbol" in df.columns and "trade_type" in df.columns:
            df["_qty"] = pd.to_numeric(
                df.get("quantity", 0), errors="coerce").fillna(0).abs()
            mismatches = []
            for sym, grp in df.groupby("tradingsymbol"):
                bq = grp.loc[grp["trade_type"].str.upper() == "BUY", "_qty"].sum()
                sq = grp.loc[grp["trade_type"].str.upper() == "SELL", "_qty"].sum()
                if bq != sq:
                    mismatches.append(
                        f"{sym}: buy={bq:g} sell={sq:g} diff={bq-sq:+g}")
            if mismatches:
                _progress(f"  ⚠ Qty mismatch in {len(mismatches)} symbol(s) "
                          f"from Console: {'; '.join(mismatches[:5])}")
            else:
                _progress(f"  ✅ All {df['tradingsymbol'].nunique()} symbols "
                          f"have balanced buy/sell qty")
            df = df.drop(columns=["_qty"])

        _progress(f"Processing {len(df)} trades...")
        return self._standardize_console_trades(df)

    def fetch_pnl_report(self, from_date, to_date,
                         segments=None,
                         progress_callback=None) -> dict:
        """Fetch realized P&L report from Zerodha Console.

        Uses the /api/reports/pnl/summary endpoint which returns the
        authoritative P&L from Zerodha, including option expiry settlements
        that don't appear in the tradebook, plus exact charges breakdown.

        The Console P&L API is asynchronous: the first request triggers
        report generation (returns state=PENDING), and subsequent polls
        return the actual data (state=SUCCESS).

        Args:
            from_date: Start date (date object or 'YYYY-MM-DD' string)
            to_date: End date (date object or 'YYYY-MM-DD' string)
            segments: List of segments. Default: ['FO', 'EQ']
            progress_callback: Optional callable(message: str)

        Returns:
            dict with keys:
              total_pnl (float), segment_pnl (dict),
              charges (list of dicts), raw_data (dict)
        """
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise ImportError(
                "Playwright is required. "
                "Run: pip install playwright && python -m playwright install chromium"
            )

        if segments is None:
            segments = ["FO", "EQ", "COM"]

        if isinstance(from_date, str):
            from_date = datetime.strptime(from_date, "%Y-%m-%d").date()
        if isinstance(to_date, str):
            to_date = datetime.strptime(to_date, "%Y-%m-%d").date()

        def _progress(msg):
            log.info(msg)
            if progress_callback:
                progress_callback(msg)

        _progress("Logging into Zerodha for P&L report...")
        if not self.enctoken:
            self.login()
        _progress("Establishing Console session...")
        csrf_token, cookies = self._establish_console_session()

        result = {
            "total_pnl": 0.0,
            "segment_pnl": {},
            "charges": [],
            "raw_data": {},
        }

        _progress("Launching headless browser for Console P&L API...")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=["--ignore-certificate-errors", "--no-sandbox"],
            )
            context = browser.new_context(ignore_https_errors=True)
            context.add_cookies(cookies)
            page = context.new_page()

            page.goto("https://console.zerodha.com/reports/pnl",
                       timeout=30000)
            page.wait_for_load_state("networkidle", timeout=20000)

            if "kite.zerodha.com" in page.url:
                browser.close()
                raise BrokerAuthError(
                    "Zerodha",
                    "Console session expired — redirected to Kite login.")

            from_str = from_date.strftime("%Y-%m-%d")
            to_str = to_date.strftime("%Y-%m-%d")

            MAX_POLLS = 8
            POLL_INTERVAL = 3  # seconds

            for seg in segments:
                _progress(f"Fetching P&L summary for {seg} "
                          f"({from_str} to {to_str})...")
                api_url = (f"/api/reports/pnl/summary?segment={seg}"
                           f"&from_date={from_str}&to_date={to_str}")

                seg_result = None
                for attempt in range(MAX_POLLS):
                    try:
                        resp = page.evaluate(
                            """async ([url, csrf]) => {
                                try {
                                    const r = await fetch(url, {
                                        headers: { 'X-CSRFToken': csrf },
                                        credentials: 'include',
                                    });
                                    return {
                                        status: r.status,
                                        text: await r.text(),
                                    };
                                } catch(e) {
                                    return { status: 0, text: e.message };
                                }
                            }""",
                            [api_url, csrf_token],
                        )

                        if resp["status"] != 200:
                            _progress(f"  {seg}: HTTP {resp['status']} "
                                      f"— {resp['text'][:200]}")
                            break

                        data = json.loads(resp["text"])
                        payload = data.get("data", {})
                        state = payload.get("state", "UNKNOWN")

                        if state == "SUCCESS":
                            seg_result = payload.get("result", {})
                            _progress(f"  {seg}: SUCCESS (poll {attempt+1})")
                            break
                        elif state == "PENDING":
                            _progress(f"  {seg}: PENDING "
                                      f"(poll {attempt+1}/{MAX_POLLS})...")
                            import time
                            time.sleep(POLL_INTERVAL)
                        else:
                            _progress(f"  {seg}: state={state}")
                            break

                    except Exception as e:
                        _progress(f"  {seg}: Error — {e}")
                        break

                if seg_result and isinstance(seg_result, dict):
                    # Extract P&L
                    pnl_data = seg_result.get("pnl", {})
                    realized = float(pnl_data.get("realized_profit", 0) or 0)
                    unrealized = float(
                        pnl_data.get("unrealized_profit", 0) or 0)

                    result["segment_pnl"][seg] = {
                        "realized": realized,
                        "unrealized": unrealized,
                    }
                    result["total_pnl"] += realized

                    # Extract charges
                    charges_list = seg_result.get("charges", [])
                    for ch in charges_list:
                        if isinstance(ch, dict) and ch.get("tax_amount", 0):
                            result["charges"].append({
                                "segment": seg,
                                "head": ch.get("account_head", ""),
                                "amount": float(ch.get("tax_amount", 0)),
                            })

                    result["raw_data"][seg] = seg_result
                    _progress(f"  {seg} realized: {realized:,.2f}, "
                              f"unrealized: {unrealized:,.2f}")
                else:
                    _progress(f"  {seg}: No data returned "
                              f"(report may still be processing)")

            browser.close()

        _progress(f"Total realized P&L from Console: "
                  f"{result['total_pnl']:,.2f}")
        return result

    # MCX lot multipliers: maps base commodity name → units per lot.
    # The Console tradebook sometimes reports MCX qty in lots (not units).
    # e.g. CRUDEOIL qty=3 means 3 lots = 300 barrels, price is per barrel.
    MCX_LOT_MULT = {
        "CRUDEOIL": 100,        # 100 barrels
        "CRUDEOILM": 10,        # 10 barrels (mini)
        "SILVER": 30,           # 30 kg
        "SILVERM": 5,           # 5 kg
        "SILVERMIC": 1,         # 1 kg
        "GOLD": 10,             # 100g lot, price per 10g → 10 price-units
        "GOLDM": 1,             # 10g lot, price per 10g → 1 price-unit
        "GOLDPETAL": 1,         # 1g lot, price per gram
        "GOLDGUINEA": 1,        # 1g lot
        "NATURALGAS": 1250,     # 1250 mmBtu
        "NATGASMINI": 250,      # 250 mmBtu
        "COPPER": 2500,         # 2500 kg
        "COPPERM": 250,         # 250 kg (mini)
        "ZINC": 5000,           # 5000 kg
        "ZINCMINI": 1000,       # 1000 kg
        "LEAD": 5000,           # 5000 kg
        "LEADMINI": 1000,       # 1000 kg
        "ALUMINIUM": 5000,      # 5000 kg
        "ALUMINI": 1000,        # 1000 kg (mini)
        "MENTHAOIL": 360,       # 360 kg
        "COTTONCANDY": 25,      # 25 bales
    }

    @staticmethod
    def _mcx_base_name(tradingsymbol: str) -> str:
        """Extract base commodity name from MCX tradingsymbol.

        e.g. 'CRUDEOIL26MARFUT' → 'CRUDEOIL',
             'SILVERMIC26APRFUT' → 'SILVERMIC'
        """
        import re
        m = re.match(r"([A-Z]+?)(\d{2})", tradingsymbol)
        return m.group(1) if m else tradingsymbol.rstrip("0123456789")

    @classmethod
    def _normalize_mcx_qty(cls, symbol: str, qty: float) -> float:
        """Normalize MCX quantity from lots to units if needed.

        The Console tradebook API is inconsistent: it sometimes reports
        MCX quantities in lots and sometimes in actual units.
        Heuristic: if qty is NOT a multiple of the lot multiplier, it
        must be in lots (since MCX only allows whole-lot trading).
        """
        base = cls._mcx_base_name(symbol)
        mult = cls.MCX_LOT_MULT.get(base, 1)
        if mult <= 1:
            return qty
        if qty > 0 and qty % mult != 0:
            log.info(f"MCX qty normalize: {symbol} qty={qty} → "
                     f"{qty * mult} (×{mult}, was in lots)")
            return qty * mult
        return qty  # already in units (or exact multiple)

    def _standardize_console_trades(self, df: pd.DataFrame) -> pd.DataFrame:
        """Convert Console tradebook API response to journal standard format.

        Console fields: trade_date, trade_type, quantity, price, tradingsymbol,
        order_execution_time, exchange, segment, instrument_type, order_id,
        trade_id, strike, expiry_date, isin, series
        """
        if df.empty:
            return df

        std = pd.DataFrame()

        # trade_id
        std["trade_id"] = df.get("trade_id", "").astype(str)

        # trade_date — prefer order_execution_time (has time), fallback to trade_date
        if "order_execution_time" in df.columns:
            std["trade_date"] = pd.to_datetime(
                df["order_execution_time"], errors="coerce")
        elif "trade_date" in df.columns:
            std["trade_date"] = pd.to_datetime(
                df["trade_date"], errors="coerce")
        else:
            std["trade_date"] = pd.NaT

        # symbol
        std["symbol"] = df.get("tradingsymbol", "")

        # exchange — Console returns "NSE" for both EQ and FO
        std["exchange"] = df.get("exchange", "")

        # instrument_type
        std["instrument_type"] = df.get("instrument_type",
                                 df.get("series", ""))

        # side
        if "trade_type" in df.columns:
            std["side"] = df["trade_type"].astype(str).str.strip().str.upper()
            std["side"] = std["side"].replace({"B": "BUY", "S": "SELL"})
        else:
            std["side"] = "BUY"

        # qty
        std["qty"] = pd.to_numeric(
            df.get("quantity", 0), errors="coerce").fillna(0).abs()

        # price
        std["price"] = pd.to_numeric(
            df.get("price", 0), errors="coerce").fillna(0)

        # Normalize MCX quantities from lots to units
        is_mcx = (df.get("exchange", "") == "MCX") | (
            df.get("segment", "") == "COM")
        if is_mcx.any():
            symbols = df.loc[is_mcx, "tradingsymbol"].astype(str)
            qtys = std.loc[is_mcx, "qty"]
            std.loc[is_mcx, "qty"] = [
                self._normalize_mcx_qty(sym, q)
                for sym, q in zip(symbols, qtys)
            ]

        # order_id
        std["order_id"] = df.get("order_id", "").astype(str)

        # product — Console doesn't return product, leave empty
        std["product"] = ""
        std["order_type"] = ""

        # broker
        std["broker"] = "Zerodha"

        # segment from Console's segment field
        seg_map = {"EQ": "Equity", "FO": "F&O", "COM": "Commodity",
                   "CD": "Currency"}
        if "segment" in df.columns:
            std["segment"] = df["segment"].map(seg_map).fillna("Other")
        else:
            std["segment"] = "Other"

        # margin_type placeholder
        std["margin_type"] = ""

        return std
