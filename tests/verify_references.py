"""Check cited GitHub source excerpts online, independent of the offline test run."""
import concurrent.futures
import hashlib
import pathlib
import re
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOCK = ROOT / "tests" / "reference-lines.sha256"
LINK = re.compile(r"https://github.com/([\w.-]+/[\w.-]+)/blob/([0-9a-f]{40})/((?:[\w./-]|%20)+)#L(\d+)(?:-L(\d+))?")


def references(text):
    sources = {}
    for link in set(re.findall(r"\]\((https://github\.com/[^)]+)\)", text)):
        match = LINK.fullmatch(link)
        if not match:
            raise ValueError(f"Use a commit and line range for {link}")
        repo, revision, path, first, last = match.groups()
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/{path}"
        sources.setdefault(url, []).append((link, int(first), int(last or first)))
    if not sources:
        raise ValueError("No GitHub source citations found")
    return sources


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return response.read().decode("utf-8").split("\n")
        except OSError:
            if attempt == 2:
                raise
            time.sleep(attempt + 1)


def digest(lines, first, last):
    if not 1 <= first <= last <= len(lines):
        raise ValueError(f"range {first}-{last} outside {len(lines)} lines")
    section = "\n".join(lines[first - 1:last])
    if not section.strip():
        raise ValueError(f"empty lines {first}-{last}")
    return hashlib.sha256(section.encode()).hexdigest()


def main():
    sources = references((ROOT / "docs/PS5-REFERENCES.md").read_text(encoding="utf-8"))
    expected = {link: sha for sha, link in (row.split() for row in LOCK.read_text().splitlines())}
    links = {link for group in sources.values() for link, _, _ in group}
    if links != expected.keys():
        raise ValueError(f"Unreviewed or removed citations: {links ^ expected.keys()}")
    errors = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(fetch, url): url for url in sources}
        for job in concurrent.futures.as_completed(jobs):
            url = jobs[job]
            try:
                lines = job.result()
                for link, start, end in sources[url]:
                    if digest(lines, start, end) != expected[link]:
                        errors.append(f"Changed excerpt: {link}")
            except (OSError, ValueError) as exc:
                errors.append(f"{url}: {exc}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS {len(links)} pinned GitHub excerpts in {len(sources)} files match reviewed text")


if __name__ == "__main__":
    main()
