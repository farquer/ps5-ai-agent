"""Offline checks for the repository's guides, links and embedded images."""
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
GUIDES = {
    ROOT / "README.md": "README.zh-CN.md",
    ROOT / "README.zh-CN.md": "README.md",
}
LINK = re.compile(r'\]\(([^)]+)\)|<img\s+[^>]*src="([^"]+)"')


def check_link(doc, url):
    link = urlsplit(url)
    if link.scheme or link.netloc:
        return 0
    path = (doc.parent / unquote(link.path)).resolve() if link.path else doc
    if ROOT not in path.parents or not path.exists():
        raise ValueError(f"{doc.name} has a missing local target {url}")
    if link.fragment and path.suffix == ".md":
        headings = re.findall(r"^#{1,6} (.+)$", path.read_text(encoding="utf-8"), re.M)
        anchors = {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for title in headings}
        if unquote(link.fragment) not in anchors:
            raise ValueError(f"{doc.name} links to a missing heading {url}")
    return 1


def main():
    count = 0
    version = (ROOT / "VERSION").read_text().strip()
    download = None
    for doc in [*GUIDES, *sorted((ROOT / "docs").rglob("*.md"))]:
        text = doc.read_text(encoding="utf-8")
        if doc in GUIDES:
            icon = re.search(r'<img\s+[^>]*src="([^"]+)"', text)
            if not icon or icon[1] != "launcher/icon0.png":
                raise ValueError(f"{doc.name} must use the installed Media shortcut icon")
            other = GUIDES[doc]
            # Development snapshots still link to the latest published stable ELF.
            tag = re.search(r"https://github.com/farquer/ps5-ai-agent/releases/tag/(v[^)]+)\)", text)
            if not tag or (download and download != tag[1]):
                raise ValueError(f"Check stable release links in {doc.name}")
            download = tag[1]
            dev = re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+-dev[.][0-9]+", version)
            valid = (version in text and re.fullmatch(r"v[0-9]+[.][0-9]+[.][0-9]+", download)
                     if dev else download == version)
            if f"]({other})" not in text or not valid:
                raise ValueError(f"Check language and release links in {doc.name}")
        for match in LINK.finditer(text):
            count += check_link(doc, match[1] or match[2])
    print(f"PASS both guides link to each other and {download} (build {version}), {count} local documentation links checked")


if __name__ == "__main__":
    main()
