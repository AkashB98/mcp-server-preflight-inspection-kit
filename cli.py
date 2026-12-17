#!/usr/bin/env python3
"""Root CLI wrapper: python3 cli.py inspect|check <descriptor.json>"""
from preflight.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
