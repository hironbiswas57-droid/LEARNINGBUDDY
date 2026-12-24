"""Prints the API description that the frontend client is generated from: python tools/openapi.py > openapi.json"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from learnmate.app import build_app  # noqa: E402

if __name__ == "__main__":
    print(json.dumps(build_app().openapi(), indent=1))
