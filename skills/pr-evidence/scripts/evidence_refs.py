# /// script
# requires-python = ">=3.11"
# dependencies = ["markdown-it-py"]
# ///
"""Print the local destinations rendered by an evidence comment."""

import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt


class Sources(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        self.paths.extend(value for name, value in attrs if name == "src" and value)
        if tag in ("img", "source"):
            for name, value in attrs:
                if name == "srcset" and value:
                    self.paths.extend(srcset_urls(value))


def srcset_urls(srcset):
    # URLs can have internal commas, including in data URLs. Descriptors end
    # at the next comma, or a comma attached to the URL ends the candidate.
    while srcset := srcset.lstrip(" ,\t\r\n\f"):
        url, *remaining = srcset.split(maxsplit=1)
        yield url.rstrip(",")
        srcset = remaining[0] if remaining else ""
        if not url.endswith(","):
            _, _, srcset = srcset.partition(",")


def destinations(tokens):
    for token in tokens:
        if token.type in ("image", "link_open"):
            yield token.attrGet("src" if token.type == "image" else "href")
        if token.type in ("html_inline", "html_block"):
            html = Sources()
            html.feed(token.content)
            yield from html.paths
        if token.children and token.type != "image":
            yield from destinations(token.children)


def main():
    parser = MarkdownIt("commonmark")
    # The gate reports file: links instead of letting the Markdown parser drop them.
    parser.validateLink = lambda _: True
    for dest in destinations(parser.parse(Path(sys.argv[1]).read_text(encoding="utf-8"))):
        url = urlsplit(dest)
        if url.scheme == "file":
            print("file:")
        elif not url.scheme:
            path = unquote(dest.split("#", 1)[0].split("?", 1)[0])
            if any(char in path for char in "\r\n\0"):
                sys.exit("evidence_refs: invalid control character in local destination")
            if path:
                print(path)


if __name__ == "__main__":
    main()
