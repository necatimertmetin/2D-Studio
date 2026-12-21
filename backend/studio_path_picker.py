"""Open a desktop chooser in its own Python process."""
import json
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog


def pick_path(kind, initial):
    options = {}
    if initial:
        path = Path(initial).expanduser()
        directory = path if path.is_dir() else path.parent
        if directory.is_dir():
            options["initialdir"] = str(directory)
        if kind == "file" and path.is_file():
            options["initialfile"] = path.name

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        if kind == "directory":
            return filedialog.askdirectory(parent=root, title="Klasör seç", mustexist=True, **options)
        return filedialog.askopenfilename(parent=root, title="Dosya seç", **options)
    finally:
        root.destroy()


if __name__ == "__main__":
    print(json.dumps(pick_path(*sys.argv[1:])))
