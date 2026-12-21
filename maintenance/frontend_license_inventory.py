"""Summarize license declarations in the checked-in npm lockfile."""
import argparse
import json
from collections import Counter
from pathlib import Path


def write_notices(lock, packages):
    sections = []
    for path, package in packages.items():
        if not path or package.get("dev") or package.get("link"):
            continue
        directory = lock.parent / path
        metadata = json.loads((directory / "package.json").read_text(encoding="utf-8"))
        if metadata["version"] != package["version"]:
            raise ValueError(f"Installed version differs from lockfile: {path}")
        files = sorted(file for file in directory.iterdir() if file.is_file() and
                       file.name.lower().startswith(("license", "licence", "copying", "notice")))
        if not any(file.name.lower().startswith(("license", "licence", "copying")) for file in files):
            raise ValueError(f"License file missing: {path}")
        sections.append(f"{metadata['name']} {metadata['version']} ({package.get('license', 'unknown')})\n" +
                        "\n".join(f"--- {file.name} ---\n{file.read_text(encoding='utf-8-sig')}" for file in files))
    target = lock.parent.parent / "docs" / "guides" / "frontend-third-party-notices.txt"
    target.write_text("\n\n".join(sections), encoding="utf-8")
    print(f"Wrote {len(sections)} package notices to {target.name}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-notices", action="store_true")
    args = parser.parse_args()
    lock = Path(__file__).resolve().parents[1] / "frontend" / "package-lock.json"
    packages = json.loads(lock.read_text(encoding="utf-8"))["packages"]
    if args.write_notices:
        write_notices(lock, packages)
        return
    licenses = Counter()
    missing = []
    installed = 0
    notices = 0
    without_license_file = []
    for path, package in packages.items():
        if not path or package.get("link"):
            continue
        license_name = package.get("license")
        if isinstance(license_name, str) and license_name:
            licenses[license_name] += 1
        else:
            missing.append(path)
        directory = lock.parent / path
        if directory.is_dir():
            installed += 1
            files = [file.name.lower() for file in directory.iterdir() if file.is_file()]
            notices += any(name.startswith("notice") for name in files)
            if not any(name.startswith(("license", "licence", "copying")) for name in files):
                without_license_file.append(path)
    for license_name, count in licenses.most_common():
        print(f"{count:4} {license_name}")
    for path in missing:
        print(f"   ? {path}")
    print(f"Total: {sum(licenses.values()) + len(missing)}; missing: {len(missing)}")
    print(f"Installed: {installed}; with NOTICE: {notices}")
    for path in without_license_file:
        print(f"   No top-level license file: {path}")


if __name__ == "__main__":
    main()
