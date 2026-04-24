"""Test client that pretends to be the Raspberry Pi defect sensor.

Single-session kiosk: connects to /ws/pi, which auto-attaches to whichever
detection session is currently running. No session ID needed — just click
'Confirm & Start' in the UI first.

Usage:
    python tools/fake_pi.py --count 5 [--interval 0.3] [--host localhost] [--port 8000]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

import websockets


async def run(count: int, interval: float, host: str, port: int) -> int:
    url = f"ws://{host}:{port}/ws/pi"
    print(f"connecting to {url}")

    try:
        async with websockets.connect(url) as ws:
            # Server closes with 1008 if no session is active; surface that.
            for i in range(1, count + 1):
                await ws.send(json.dumps({"type": "increment"}))
                print(f"  sent increment {i}/{count}")
                if interval > 0 and i < count:
                    await asyncio.sleep(interval)
            print("done")
        return 0
    except websockets.exceptions.ConnectionClosedError as e:
        print(f"connection closed by server: {e}", file=sys.stderr)
        print("(is a detection session actually running in the UI?)", file=sys.stderr)
        return 2
    except OSError as e:
        print(f"network error: {e}", file=sys.stderr)
        return 3


def main() -> int:
    p = argparse.ArgumentParser(description="Fake Raspberry Pi defect sensor.")
    p.add_argument("--count", type=int, default=5, help="Number of defects to emit (default 5)")
    p.add_argument("--interval", type=float, default=0.3, help="Seconds between increments (default 0.3)")
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()

    return asyncio.run(run(args.count, args.interval, args.host, args.port))


if __name__ == "__main__":
    sys.exit(main())
