"""Build a Wikipedia index and record what it cost, in eval/results/index.json.

python -m eval.measure_index DUMP OUT_DIR    (OUT_DIR must be empty or absent)
"""

import json
import resource
import subprocess
import sys
import time
from pathlib import Path

from analysis.analyser import analyse
from contracts import FIELDS
from index import open_index

OUT = Path(__file__).resolve().parent / "results" / "index.json"


def main(dump: str, out_dir: str) -> None:
    start = time.perf_counter()
    subprocess.run([sys.executable, "-m", "ingest.wiki", dump, out_dir], check=True)
    minutes, seconds = divmod(round(time.perf_counter() - start), 60)
    # macOS reports bytes, Linux kibibytes
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024)

    reader = open_index(out_dir)
    postings = positions = 0
    for doc_id in range(reader.num_docs):
        doc = reader.doc(doc_id)
        for field in FIELDS:
            terms = [t.term for t in analyse(getattr(doc, field)) if not t.stop]
            postings += len(set(terms))
            positions += len(terms)
    files = reader.manifest["files"]
    packed = files["postings.bin"]["bytes"] + files["positions.bin"]["bytes"]
    plain = 4 * (2 * postings + positions)  # doc id and count per posting, one per position

    result = {
        "Corpus": f"Simple English Wikipedia, {reader.num_docs:,} articles",
        "Index size on disk": f"{sum(f['bytes'] for f in files.values()) / 1e6:,.0f} MB",
        "Time to read the dump and build": f"{minutes} min {seconds} s",
        "Peak memory while building": f"{peak / 1e6:,.0f} MB",
        "Postings and positions, compressed": f"{packed / 1e6:,.0f} MB",
        "Same at 4 bytes per number": f"{plain / 1e6:,.0f} MB ({plain / packed:.1f} times larger)",
    }
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(OUT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main(*sys.argv[1:])
