"""Start Bill Ahead:  python app.py        (your own data)
                     python app.py --demo (18 months of made-up data)
"""
import argparse
import tempfile
from pathlib import Path

from billahead import create_app
from billahead.demo import fill_with_demo_data

ROOT = Path(__file__).parent


def main():
    parser = argparse.ArgumentParser(description="Know your electricity bill before it arrives.")
    parser.add_argument("--demo", action="store_true", help="try it with made-up data; yours is not touched")
    parser.add_argument("--port", type=int, default=5050)
    args = parser.parse_args()

    if args.demo:
        with tempfile.TemporaryDirectory() as folder:
            app = create_app(Path(folder) / "demo.db", demo=True)
            fill_with_demo_data(app)
            serve(app, args.port)
    else:
        first_bills = ROOT / "data" / "cleaned_electricity.csv"
        serve(create_app(ROOT / "billahead.db", first_bills=first_bills), args.port)


def serve(app, port):
    print(f"\nBill Ahead is running. Open http://127.0.0.1:{port} in your browser.")
    print("Press Ctrl+C here to stop it.\n")
    app.run(host="127.0.0.1", port=port)


if __name__ == "__main__":
    main()
