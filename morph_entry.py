"""Top-level PyInstaller entry point for morph.

Running `morph/cli.py` directly breaks relative imports when frozen;
importing `morph.cli:app` from here keeps package context intact.
"""

from morph.cli import app, entry  # noqa: F401

if __name__ == "__main__":
    entry()
