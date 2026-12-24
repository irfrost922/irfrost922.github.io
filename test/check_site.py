"""Validate local HTML links against the published GitHub Pages tree."""

import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.links = set()
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key == "id":
                self.ids.add(value)
            elif key in ("href", "src") and value:
                self.links.add(value)


def check(root):
    pages = {p.relative_to(root).as_posix(): Page(p) for p in root.rglob("*.html")}
    if "index.html" not in pages:
        sys.exit("Missing homepage")
    errors = []
    for name, page in pages.items():
        for link in sorted(page.links):
            url = urlsplit(urljoin("/" + name, link))
            if url.scheme or url.netloc:
                continue
            path = root / unquote(url.path).lstrip("/")
            if path.is_dir():
                path /= "index.html"
            target = pages.get(path.relative_to(root).as_posix())
            if not path.is_file() or (url.fragment and target and unquote(url.fragment) not in target.ids):
                errors.append(f"{name} -> {link}")
    if errors:
        sys.exit("\n".join(errors))
    print(f"Checked internal links and assets on {len(pages)} pages.")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
