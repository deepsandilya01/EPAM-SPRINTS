from __future__ import annotations

import os
import pathlib
import sys

import uvicorn

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    print("=" * 60)
    print(f"  RE:Flow Supply Chain Engine running on http://127.0.0.1:{port}")
    print(f"  Interactive Demo UI : http://127.0.0.1:{port}/")
    print(f"  Graph API           : http://127.0.0.1:{port}/api/v1/graph")
    print(f"  Validation Audit    : http://127.0.0.1:{port}/api/v1/validation")
    print(f"  Benchmark API       : http://127.0.0.1:{port}/api/v1/benchmark/tracing")
    print("=" * 60)
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=port, reload=True)
