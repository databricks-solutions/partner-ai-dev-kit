"""
tools/examples.py — MCP tool for working examples.

Tools exposed:
  get_example(connector)         → file listing + key file contents
  get_example_file(connector, filename) → single file content
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from cache import read_file, list_files
from config import CONNECTOR_NAMES, EXAMPLE_PATHS

# Files to include in get_example() summary (in order)
_KEY_FILES = [
    "main.py", "main.go", "Main.java", "main.js",         # entry points
    ".env.template",
    "run_tests.sh",
    "requirements.txt", "go.mod", "pom.xml", "package.json",
    "build_report.md",
]


def get_example(connector: str) -> dict:
    """
    Return a summary of the working example for a connector.

    Includes:
    - File listing
    - Contents of key files (entry point, .env.template, run_tests.sh)

    Args:
        connector: Connector short-name (e.g. "python-sdk").

    Returns:
        Dict with keys: connector, files (list), contents (dict filename→content)
    """
    if connector not in EXAMPLE_PATHS:
        available = ", ".join(CONNECTOR_NAMES)
        return {"error": f"Unknown connector '{connector}'. Available: {available}"}

    base = EXAMPLE_PATHS[connector]
    file_list = list_files(base)

    contents = {}
    for repo_path in file_list:
        fname = repo_path.split("/")[-1]
        if fname in _KEY_FILES:
            try:
                contents[fname] = read_file(repo_path)
            except Exception as e:
                contents[fname] = f"ERROR reading {repo_path}: {e}"

    return {
        "connector": connector,
        "path": base,
        "files": [p.split("/")[-1] for p in file_list],
        "contents": contents,
    }


def get_example_file(connector: str, filename: str) -> str:
    """
    Return the content of a single file from a connector example.

    Args:
        connector: Connector short-name.
        filename:  File name within the example directory (e.g. "main.py").

    Returns:
        File content as a string.
    """
    if connector not in EXAMPLE_PATHS:
        available = ", ".join(CONNECTOR_NAMES)
        return f"ERROR: unknown connector '{connector}'. Available: {available}"

    repo_path = f"{EXAMPLE_PATHS[connector]}/{filename}"
    try:
        return read_file(repo_path)
    except FileNotFoundError as e:
        return f"ERROR: {e}"
