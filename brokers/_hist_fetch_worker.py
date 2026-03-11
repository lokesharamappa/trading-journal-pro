"""
Subprocess worker for fetching historical trades from Zerodha Console.

Called by app.py via subprocess to avoid Playwright/Streamlit event loop
conflicts on Windows. Outputs JSON result to stdout.

Usage:
    python -m brokers._hist_fetch_worker <from_date> <to_date> <creds_json>
"""
import json
import sys


def main():
    if len(sys.argv) < 4:
        print(json.dumps({"error": "Usage: <from_date> <to_date> <creds_json>"}))
        sys.exit(1)

    from_date = sys.argv[1]
    to_date = sys.argv[2]
    creds = json.loads(sys.argv[3])

    try:
        from brokers.zerodha_console import ZerodhaConsole

        console = ZerodhaConsole(
            user_id=creds["user_id"],
            password=creds["password"],
            totp_secret=creds["totp_secret"],
        )
        console.login()
        df = console.fetch_historical_trades(
            from_date=from_date,
            to_date=to_date,
            progress_callback=lambda msg: sys.stderr.write(msg + "\n"),
        )

        if df is not None and not df.empty:
            # Convert to JSON-serializable format
            result = df.to_dict(orient="records")
            # Convert timestamps to strings
            for row in result:
                for k, v in row.items():
                    if hasattr(v, "isoformat"):
                        row[k] = v.isoformat()
            print(json.dumps({"trades": result, "count": len(result)}))
        else:
            print(json.dumps({"trades": [], "count": 0}))

    except Exception as e:
        import traceback
        print(json.dumps({
            "error": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc(),
        }))
        sys.exit(1)


if __name__ == "__main__":
    main()
