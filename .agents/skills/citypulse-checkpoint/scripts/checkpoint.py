"""Read-only local Git guards for the CityPulse feature branch."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]
BRANCH = "feature/data-pipeline-v2"
ORIGIN = "https://github.com/monkeycruch/CityPulseAI-CityTech-.git"
DIFF = ("--no-ext-diff", "--no-textconv", "--binary")
PRIVATE = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    r"\b(?:github_pat_|gh[pousr]_|sk-(?:proj-)?|sb_secret_|xox[baprs]-)[A-Za-z0-9_-]{16,}|"
    r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+|"
    r"(?i:https?://[^/\s<>:@]+:[^/\s<>]+@)|"
    r"""\b(?i:(?:api[_-]?key|access[_-]?token|password|secret[_-]?key)\s*[:=]\s*['"][^'"\s]{8,}['"])"""
)
MACHINE = re.compile(r"(?i)\b[a-z]:[\\/]|/(?:Users|home)/[^ /]+")
EXCLUDED = {".venv", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache", "output"}


def git(*args):
    result = subprocess.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True)
    if result.returncode:
        # Git diagnostics can contain a remote URL or source text.
        raise ValueError(f"Local git {args[0]} check failed (exit {result.returncode})")
    return result.stdout


def revision(name):
    return git("rev-parse", name).decode("ascii").strip()


def patch_id(*refs):
    patch = git("diff", *DIFF, *refs)
    if not patch:
        raise ValueError("Empty checkpoint patch")
    return hashlib.sha256(patch).hexdigest()


def inspect_blob(path, data):
    parts = PurePosixPath(path.lower()).parts
    if (EXCLUDED.intersection(parts) or parts[-1].endswith((".log", ".pyc")) or
            (parts[-1].startswith(".env") and parts[-1] != ".env.example")):
        raise ValueError(f"Generated or sensitive path: {path}")
    if b"\0" in data:
        raise ValueError(f"Binary content: {path}")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"Non-UTF-8 staged blob: {path}") from None
    if PRIVATE.search(text) or MACHINE.search(text):
        raise ValueError(f"Review a credential or local path pattern in {path}; matched value withheld")


def verify(args):
    if git("branch", "--show-current").decode().strip() != BRANCH:
        raise ValueError("Unexpected branch or detached HEAD")
    if not re.fullmatch("[0-9a-f]{40}", args.parent):
        raise ValueError("Use the full approved parent SHA")
    head = revision("HEAD")
    if args.mode == "committed":
        if head != args.commit or git("rev-list", "--parents", "-1", "HEAD").decode().split() != [head, args.parent]:
            raise ValueError("Unexpected checkpoint SHA or parents")
        if git("status", "--porcelain=v1", "--untracked-files=all"):
            raise ValueError("Working tree or index is not clean")
        if git("remote", "get-url", "--push", "--all", "origin").decode().splitlines() != [ORIGIN]:
            raise ValueError("Unexpected origin push destination")
        digest = patch_id(args.parent, head)
    else:
        if head != args.parent:
            raise ValueError("HEAD differs from the approved parent")
        if args.mode == "head":
            print(f"{BRANCH} at approved parent {head}")
            return
        names = git("diff", "--cached", "--no-renames", "--name-only", "-z", head).decode().split("\0")[:-1]
        expected = [p.replace("\\", "/") for p in args.files]
        if not names or sorted(names) != sorted(expected):
            raise ValueError("Staged paths differ from the explicit checkpoint list")
        if git("diff", "--name-only") or git("ls-files", "--others", "--exclude-standard"):
            raise ValueError("Additional working-tree changes require review")
        git("diff", "--cached", "--check", head)
        for name in names:
            entry = git("ls-files", "--stage", "-z", "--", name)
            if entry:  # A reviewed deletion has no resulting blob.
                if not entry.startswith((b"100644 ", b"100755 ")):
                    raise ValueError(f"Unexpected index file mode: {name}")
                inspect_blob(name, git("show", ":" + name))
        digest = patch_id("--cached", head)
    if args.fingerprint is not None and digest != args.fingerprint:
        raise ValueError("Patch fingerprint differs from the reviewed SHA-256")
    print(f"{args.mode} SHA-256 {digest}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for mode in ("head", "staged", "committed"):
        cmd = modes.add_parser(mode)
        cmd.add_argument("--parent", required=True)
        if mode == "staged":
            cmd.add_argument("--files", nargs="+", required=True)
        if mode == "committed":
            cmd.add_argument("--commit", required=True)
        if mode != "head":
            cmd.add_argument("--fingerprint", required=mode == "committed")
    try:
        verify(parser.parse_args())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Checkpoint check failed: {exc}\n")


if __name__ == "__main__":
    main()
