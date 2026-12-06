# Contributing

Use Python 3.9 or later. Run `python3 -m unittest discover -s tests -v`, `ruff format --check app packaging tests`, `ruff check app packaging tests` and `bandit -q -ll -r app packaging` before sending a change. Test with synthetic profiles. Keep authentication and model execution inside Google's official software. Scrub account names, tokens, quota reports and local project paths from shared logs.
