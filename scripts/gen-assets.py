#!/usr/bin/env python3
"""Embed the web UI, skill definitions and CA bundle into a C source file."""
import argparse
import mimetypes
from pathlib import Path

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".png": "image/png", ".md": "text/markdown; charset=utf-8"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("entries", nargs="+", help="NAME=FILE; names starting with / are served over HTTP")
    args = parser.parse_args()

    lines = ['#include "agent.h"', ""]
    table = []
    for n, entry in enumerate(args.entries):
        name, path = entry.split("=", 1)
        data = Path(path).read_bytes() + b"\0"
        mime = TYPES.get(Path(path).suffix) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        body = ",".join(str(b) for b in data)
        lines.append(f"static const unsigned char a{n}[] = {{{body}}};")
        table.append(f'  {{"{name}", "{mime}", a{n}, {len(data) - 1}}},')
    lines += ["", "const asset_t assets[] = {", *table, "  {0, 0, 0, 0},", "};", ""]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines))


if __name__ == "__main__":
    main()
