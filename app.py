"""Start Bill Ahead:  python app.py        (your own data)
                     python app.py --demo (18 months of made-up data)
"""
import argparse
import socket
import tempfile
import threading
import webbrowser
from pathlib import Path

from billahead import create_app
from billahead.demo import fill_with_demo_data

ROOT = Path(__file__).parent


def main():
    parser = argparse.ArgumentParser(description="Know your electricity bill before it arrives.")
    parser.add_argument("--demo", action="store_true", help="try it with made-up data; yours is not touched")
    parser.add_argument("--port", type=int, default=5050)
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser by itself")
    args = parser.parse_args()

    if args.demo:
        with tempfile.TemporaryDirectory() as folder:
            app = create_app(Path(folder) / "demo.db", demo=True)
            fill_with_demo_data(app)
            serve(app, args)
    else:
        first_bills = ROOT / "data" / "cleaned_electricity.csv"
        serve(create_app(ROOT / "billahead.db", first_bills=first_bills), args)


def free_port(first):
    """The first port nobody is using, so a second copy of the app doesn't fail to start."""
    for port in range(first, first + 10):
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise SystemExit(f"Ports {first} to {first + 9} are all in use. Close another copy of the app first.")


def serve(app, args):
    port = free_port(args.port)
    address = f"http://localhost:{port}"
    print(f"\nBill Ahead is running at {address}")
    print("Keep this window open while you use it. Close it to stop the app.\n", flush=True)
    if not args.no_browser:
        threading.Timer(1, webbrowser.open, [address]).start()
    app.run(host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
