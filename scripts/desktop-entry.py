"""Encode a single absolute executable for the freedesktop Exec key."""
from pathlib import Path
import sys

template, executable = sys.argv[1:]
escaped = "".join(
    "\\" + char if char in '\\"$`' else "%%" if char == "%" else char
    for char in executable
)
arg = '"' + escaped.replace("\\", "\\\\") + '"'
print(Path(template).read_text().replace("Exec=agy-proxy-dashboard", "Exec=" + arg), end="")
