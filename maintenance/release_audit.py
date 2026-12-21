"""Read-only review of tracked text files. Never print matched values."""
import argparse
import ipaddress
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path


CREDENTIAL = r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9_-]{32,}|(?:AKIA|ASIA)[A-Z0-9]{16}|hf_[A-Za-z0-9]{25,}|npm_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{12,}|AIza[A-Za-z0-9_-]{35})\b|-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----"
PATTERNS = {
    "home-path": re.compile(r"(?i)(?:[a-z]:[\\/]+Users[\\/]+[^\\/\s]+|/(?:home|Users)/[^/\s]+)"),
    "absolute-windows-path": re.compile(r"(?i)\b[a-z]:[\\/]+(?![\\/])[^\s\"'`]+"),
    "email": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "credential": re.compile(CREDENTIAL),
}
IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
TEXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".md", ".yaml", ".yml", ".toml", ".ps1", ".bat", ".sh", ".txt", ".html", ".css", ".env"}


def tracked_files(root):
    return [name for name in subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode("utf-8").split("\0") if name]


def audit(root, terms=(), names=None):
    findings = []
    skipped = 0
    for name in tracked_files(root) if names is None else names:
        path = root / name
        if not path.is_file() or (path.suffix.lower() not in TEXT and not path.name.startswith(".")) or path.stat().st_size > 2_000_000:
            skipped += 1
            continue
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except (UnicodeError, OSError):
            skipped += 1
            continue
        for number, line in enumerate(lines, 1):
            kinds = [kind for kind, pattern in PATTERNS.items() if pattern.search(line)]
            for match in IP.finditer(line):
                try:
                    address = ipaddress.ip_address(match.group())
                except ValueError:
                    continue
                if not address.is_loopback and not address.is_unspecified:
                    kinds.append("ip-address")
                    break
            if any(term.casefold() in line.casefold() for term in terms):
                kinds.append("review-term")
            findings.extend((name, number, kind) for kind in kinds)
    return findings, skipped


def audit_assets(root, names=None):
    findings = []
    skipped = 0
    for name in tracked_files(root) if names is None else names:
        path = root / name
        if not path.is_file() or path.suffix.lower() in TEXT:
            continue
        if path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as archive:
                    for entry in archive.infolist():
                        if entry.is_dir():
                            continue
                        if Path(entry.filename).suffix.lower() in TEXT and entry.file_size <= 2_000_000:
                            content = archive.read(entry).decode("utf-8", errors="replace")
                            for kind, pattern in PATTERNS.items():
                                if pattern.search(content):
                                    findings.append((name, 0, "archive-" + kind))
                        else:
                            skipped += 1
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):
                findings.append((name, 0, "archive-unreadable"))
            continue
        if path.stat().st_size > 64_000_000:
            skipped += 1
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".tiff"}:
            try:
                from PIL import Image
            except ImportError:
                skipped += 1
            else:
                try:
                    with Image.open(path) as image:
                        if image.getexif() or any(key in image.info for key in ("exif", "xmp", "comment")):
                            findings.append((name, 0, "image-metadata"))
                except (OSError, ValueError):
                    findings.append((name, 0, "image-unreadable"))
        try:
            with path.open("rb") as f:
                tail = b""
                while chunk := f.read(1024 * 1024):
                    content = (tail + chunk).decode("latin1")
                    if PATTERNS["credential"].search(content):
                        findings.append((name, 0, "binary-credential"))
                        break
                    tail = chunk[-256:]
        except OSError:
            skipped += 1
    return findings, skipped


def audit_history(root, terms=()):
    patterns = {
        "history-credential": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9_-]{32,}|AKIA[A-Z0-9]{16}",
        "history-home-path": r"[A-Za-z]:[/\\]+Users[/\\]+|/(home|Users)/",
    }
    findings = []
    for kind, pattern in patterns.items():
        commits = subprocess.check_output(["git", "log", "--all", "--format=%H", "-G", pattern, "--"], cwd=root, text=True)
        findings.extend((commit, 0, kind) for commit in commits.splitlines() if commit)
    for term in terms:
        if term:
            commits = subprocess.check_output(["git", "log", "--all", "--format=%H", "-S", term, "--"], cwd=root, text=True)
            findings.extend((commit, 0, "history-review-term") for commit in commits.splitlines() if commit)
    return findings


def audit_staged(root, terms, assets):
    names = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRT", "-z"], cwd=root,
    ).decode("utf-8").split("\0")
    names = [name for name in names if name]
    with tempfile.TemporaryDirectory(prefix="studio-staged-audit-") as folder:
        snapshot = Path(folder)
        for name in names:
            target = snapshot / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as output:
                subprocess.run(["git", "cat-file", "blob", f":{name}"], cwd=root, stdout=output, check=True)
        findings, skipped = audit(snapshot, terms, names)
        if assets:
            asset_findings, asset_skipped = audit_assets(snapshot, names)
            findings.extend(asset_findings)
            skipped += asset_skipped
        return findings, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--term", action="append", default=[], help="Additional private term to review")
    parser.add_argument("--strict", action="store_true", help="Exit with failure when findings exist")
    parser.add_argument("--block-private", action="store_true", help="Fail on credential or personal home path findings")
    parser.add_argument("--staged", action="store_true", help="Review staged changes using Git index contents")
    parser.add_argument("--assets", action="store_true", help="Review tracked asset metadata and bounded binary content")
    parser.add_argument("--history", action="store_true", help="Review local Git history without printing values")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.staged:
        findings, skipped = audit_staged(root, args.term, args.assets)
    else:
        findings, skipped = audit(root, args.term)
        if args.assets:
            asset_findings, asset_skipped = audit_assets(root)
            findings.extend(asset_findings)
            skipped += asset_skipped
    if args.history:
        findings.extend(audit_history(root, args.term))
    for name, line, kind in findings:
        print(f"{name}:{line} {kind}")
    print(f"Findings: {len(findings)}; skipped non-text/large/unreadable files: {skipped}")
    private_findings = any(kind.endswith(("credential", "home-path")) for _, _, kind in findings)
    if (args.strict and findings) or (args.block_private and private_findings):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
