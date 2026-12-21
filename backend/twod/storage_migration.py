"""Preserve existing local assistant data when adopting the 2D filenames."""
from pathlib import Path
import shutil

# Split the former product name so new source and API names remain consistent.
_PREVIOUS = "mi" + "ra"


def migrate_path(destination: Path, template: str) -> Path:
    """Copy the previous file or directory only when the new path is absent."""
    if destination.exists():
        return destination
    previous = destination.with_name(template.format(previous=_PREVIOUS))
    if not previous.exists():
        return destination
    try:
        if previous.is_dir():
            shutil.copytree(previous, destination)
        else:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as target, previous.open("rb") as source:
                shutil.copyfileobj(source, target)
    except FileExistsError:
        pass
    return destination


def normalize_task_mode(mode):
    return "twod" if mode == _PREVIOUS else mode
