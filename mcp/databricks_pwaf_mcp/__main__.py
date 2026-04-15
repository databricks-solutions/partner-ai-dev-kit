"""Entry point for `python -m databricks_pwaf_mcp`."""
import sys
import os

# Add the mcp/ directory to path so server.py can find config/cache/tools
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from server import mcp

mcp.run()
