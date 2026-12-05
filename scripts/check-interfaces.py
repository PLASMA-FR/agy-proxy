"""Check the reviewed sections of Google's public CLI documentation in CI."""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
import json
import sys

SOURCES = {
    "status_line": ("https://antigravity.google/docs/cli/statusline/", "available-json-fields"),
    "cli_commands": ("https://antigravity.google/docs/cli/reference/", "command-line-subcommands"),
}
BASELINE = Path(__file__).resolve().parents[1] / "docs/interfaces.json"


class Section(HTMLParser):
    def __init__(self, anchor):
        super().__init__()
        self.anchor = anchor
        self.level = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            depth = int(tag[1])
            if depth <= self.level:
                self.level = 0
            if dict(attrs).get("id") == self.anchor:
                self.level = depth

    def handle_data(self, text):
        if self.level:
            self.parts.append(text)


def fingerprint(url, anchor):
    req = Request(url, headers={"Accept": "text/html", "Accept-Language": "en"})
    with urlopen(req, timeout=20) as res:
        body = res.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError("document exceeds size limit")
    section = Section(anchor)
    section.feed(body.decode())
    words = " ".join(" ".join(section.parts).split())
    if len(words) < 80:
        raise ValueError(f"reviewed section missing: {anchor}")
    return sha256(words.encode()).hexdigest()


def main():
    actual = {name: fingerprint(*spec) for name, spec in SOURCES.items()}
    if sys.argv[1:] == ["--print"]:
        print(json.dumps(actual, indent=2))
        return 0
    baseline = json.loads(BASELINE.read_text())
    changed = [name for name in actual if baseline.get(name) != actual[name]]
    for name in changed:
        print(f"Review changed Google documentation: {SOURCES[name][0]}#{SOURCES[name][1]}")
    if not changed:
        print("Reviewed public CLI interface sections match.")
    return int(bool(changed))


if __name__ == "__main__":
    sys.exit(main())
