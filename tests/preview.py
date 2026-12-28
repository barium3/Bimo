"""Optional Playwright integration test using an installed Bimo package and a local browser."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

from bimo import Bimo
from bimo.web import server


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pen = Bimo.load(os.environ["BIMO_TEST_ASSETS"], threads=1)
    point = pen.explore(seed=17, amount=.35)
    ink = pen.compose("沐⿰", style=point)["ink"]
    (out / "mu-test.json").write_text(json.dumps(ink), encoding="utf-8")
    with server(pen) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            subprocess.run(["node", str(Path(__file__).with_name("browser.cjs")),
                            "http://" + srv.expected + "/", str(out)], check=True, timeout=110)
        finally:
            srv.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
