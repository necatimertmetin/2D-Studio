"""2D's internal generation API consumers use published English v1 URLs."""
import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from server.v1_routes import V1_COMPAT_PATHS  # noqa: E402


def test_2d_generation_callers_use_real_versioned_endpoints():
    backend = Path(__file__).resolve().parents[2]
    targets = ["twod/image.py", "twod/task_tools.py", "twod/video.py"]
    used = set()
    for path in targets:
        tree = ast.parse((backend / path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                url = node.value
                if url.startswith("/api/"):
                    assert url.startswith("/api/v1/"), (path, url)
                    assert url in V1_COMPAT_PATHS.values(), (path, url)
                    used.add(url)
    assert len(used) >= 3
