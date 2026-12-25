# Paste all of this into the WSGI configuration file on PythonAnywhere's Web tab,
# replacing everything that is there. Nothing needs editing.
import os
import sys
from pathlib import Path

project = str(Path.home() / "praja-prathinidhi")
if project not in sys.path:
    sys.path.insert(0, project)

os.environ["PRAJA_HTTPS"] = "1"      # sign-in cookies are sent over HTTPS only
os.environ["PRAJA_PROXY"] = "1"      # read the visitor's address from the load balancer
os.environ["PRAJA_NO_SAMPLE"] = "1"  # never fill a new database with invented people

from praja import create_app  # noqa: E402

application = create_app()
