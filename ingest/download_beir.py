"""Download a BEIR dataset into data/beir/. Run: python -m ingest.download_beir"""

import hashlib
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{}.zip"
MD5 = {"scifact": "5f7d1de60b170fc8027bb7898e2efca1"}  # from the BEIR README
ROOT = Path(__file__).resolve().parent.parent / "data" / "beir"


def download(name: str = "scifact") -> Path:
    dest = ROOT / name
    if not dest.exists():
        with urllib.request.urlopen(URL.format(name), timeout=120) as response:
            payload = response.read()
        digest = hashlib.md5(payload).hexdigest()
        if digest != MD5[name]:
            raise RuntimeError(f"{name}.zip md5 is {digest}, expected {MD5[name]}")
        ROOT.mkdir(parents=True, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(payload)).extractall(ROOT)
    return dest


if __name__ == "__main__":
    print(download())
