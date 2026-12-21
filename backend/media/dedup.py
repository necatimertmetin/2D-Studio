"""Deduplicate byte-identical media without modifying the files."""
import hashlib
from collections import Counter


def unique_indices(paths):
    sizes = []
    for path in paths:
        try:
            sizes.append(path.stat().st_size)
        except OSError:
            sizes.append(None)
    counts = Counter(sizes)
    seen = set()
    for index, (path, size) in enumerate(zip(paths, sizes)):
        if size is None:
            yield index
            continue
        if counts[size] > 1:
            try:
                with path.open("rb") as file:
                    digest = hashlib.file_digest(file, "sha1").digest()
            except OSError:
                continue
            key = size, digest
            if key in seen:
                continue
            seen.add(key)
        yield index
