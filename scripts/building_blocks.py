#!/usr/bin/env python3
"""The owner's libraries, found on GitHub rather than listed by hand.

A library is a repository of OWNER, not a fork and not archived, that the project template made as a
library: its `.template.json` says `"type": "library"`. INCLUDED adds libraries made before the
template stamped projects, and EXCLUDED drops stamped repositories that aren't for reuse. So a library
bootstrapped from the template shows up here the moment its repository exists, with nothing to add.

    just building-blocks            print the table
    just building-blocks --write    rewrite the snapshot in docs/agents/building-blocks.md

Each row gives the library's link, the opening of its README (its GitHub description when the README
has none), its SwiftPM products as `"<identity>/<Product>"`, and its status: the latest release's
major version (0.x may break its API in a minor release), private, and work in progress when the
README opens with a warning. Needs gh, signed in (`gh auth login`); a private repository appears only
to an account that can read it.
"""
import json
import pathlib
import re
import shutil
import subprocess
import sys

OWNER = "Tyler-Keith-Thompson"
# Libraries the template didn't make (no stamp), by repository name. Delete a name once its
# repository has a stamp (`./template.py stamp`), which makes the entry redundant.
INCLUDED = {"DependencyInjection"}
# Stamped as libraries but not for other projects to depend on, by repository name.
EXCLUDED = {"GuardiansCrusade"}
# Products a row names before it says how many more there are.
SHOWN_PRODUCTS = 5

SNAPSHOT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "agents" / "building-blocks.md"
# The snapshot is the document's last section: everything after this heading is the table.
HEADING = "## The libraries\n"

QUERY = """
query($owner: String!, $after: String) {
  repositoryOwner(login: $owner) {
    repositories(first: 100, after: $after, isFork: false, ownerAffiliations: OWNER) {
      pageInfo { hasNextPage endCursor }
      nodes {
        name url description visibility isArchived
        stamp: object(expression: "HEAD:.template.json") { ... on Blob { text } }
        readme: object(expression: "HEAD:README.md") { ... on Blob { text } }
        manifest: object(expression: "HEAD:Package.swift") { ... on Blob { text } }
        refs(refPrefix: "refs/tags/", first: 1, orderBy: {field: TAG_COMMIT_DATE, direction: DESC}) { nodes { name } }
      }
    }
  }
}
"""


class DiscoveryError(Exception):
    """Why the repositories couldn't be listed, for the person running the script."""


def repositories():
    """Every repository node of OWNER that the query returns, across pages."""
    if shutil.which("gh") is None:
        raise DiscoveryError("needs gh (https://cli.github.com), signed in with `gh auth login`")
    nodes, after = [], None
    while True:
        arguments = ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"owner={OWNER}"]
        if after:
            arguments += ["-f", f"after={after}"]
        result = subprocess.run(arguments, capture_output=True, text=True)
        if result.returncode != 0:
            raise DiscoveryError(f"gh api graphql failed: {result.stderr.strip() or 'no message'}")
        page = json.loads(result.stdout)["data"]["repositoryOwner"]["repositories"]
        nodes += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        after = page["pageInfo"]["endCursor"]


def text(node, field):
    return (node.get(field) or {}).get("text") or ""


def is_library(node):
    if node["isArchived"] or node["name"] in EXCLUDED:
        return False
    if node["name"] in INCLUDED:
        return True
    try:
        return json.loads(text(node, "stamp") or "{}").get("type") == "library"
    except json.JSONDecodeError:
        return False


def plain(markdown):
    """`markdown` as one line of prose: links and images reduced to their text, emphasis and
    whitespace collapsed, and table pipes escaped."""
    markdown = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    markdown = re.sub(r"\*\*|__", "", markdown)
    return re.sub(r"\s+", " ", markdown).strip().replace("|", "\\|")


# The longest summary that takes a second sentence; past it, a row keeps the first alone.
SUMMARY_LIMIT = 300


def summary(readme):
    """The README's first paragraph of prose, cut to its first sentence, or its first two when they
    fit in SUMMARY_LIMIT. Headings, quotes, badges, HTML, tables, code, lists, a line of links and a
    paragraph introducing what follows (ending in a colon) are passed over."""
    for paragraph in re.split(r"\n\s*\n", readme):
        stripped = paragraph.strip()
        lines = stripped.splitlines()
        if (not stripped or stripped[0] in "#>!<|" or stripped.startswith("```") or stripped.endswith(":")
                or any(re.match(r"\s*([-*+]|\d+\.)\s", line) for line in lines)):
            continue
        prose = plain(stripped)
        if len(re.sub(r"!?\[[^\]]*\]\([^)]*\)", "", stripped).strip(" ,·|")) < 40:
            continue
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z`])", prose)
        both = " ".join(sentences[:2])
        return both if len(both) <= SUMMARY_LIMIT else sentences[0]
    return ""


def products(node):
    """The repository's SwiftPM library products as `"<identity>/<Product>"`, the umbrella (named
    after the repository) first, then the next few and how many more there are."""
    names = re.findall(r'\.library\(\s*name:\s*"([^"]+)"', text(node, "manifest"))
    if not names:
        return "none"
    identity = node["name"].lower()
    names = sorted(names, key=lambda name: (name != node["name"], names.index(name)))
    shown = ", ".join(f"`{identity}/{name}`" for name in names[:SHOWN_PRODUCTS])
    more = len(names) - SHOWN_PRODUCTS
    return shown + (f" and {more} more" if more > 0 else "")


def status(node):
    tags = node["refs"]["nodes"]
    major = re.match(r"v?(\d+)\.", tags[0]["name"]) if tags else None
    parts = [f"{major.group(1)}.x" if major else "no release yet"]
    if node["visibility"] != "PUBLIC":
        parts.append("private")
    if re.search(r"\[!warning\][^\n]*\n>[^\n]*work in progress", text(node, "readme")[:1000], re.I):
        parts.append("work in progress")
    return ", ".join(parts)


def table(nodes):
    rows = ["| Library | What it is | Products | Status |", "|---|---|---|---|"]
    for node in sorted(filter(is_library, nodes), key=lambda node: node["name"].lower()):
        what = summary(text(node, "readme")) or plain(node.get("description") or "") or "No README yet."
        rows.append(f'| [{node["name"]}]({node["url"]}) | {what} | {products(node)} | {status(node)} |')
    return "\n".join(rows) + "\n"


def write(rows):
    document = SNAPSHOT.read_text()
    start = document.find(HEADING)
    if start < 0:
        raise DiscoveryError(f"{SNAPSHOT} lacks the snapshot's heading ({HEADING.strip()})")
    SNAPSHOT.write_text(document[:start + len(HEADING)] + "\n" + rows)


def main(arguments):
    if arguments not in ([], ["--write"]):
        print("usage: building_blocks.py [--write]", file=sys.stderr)
        return 2
    try:
        rows = table(repositories())
        if arguments:
            write(rows)
        else:
            sys.stdout.write(rows)
    except DiscoveryError as error:
        print(f"building_blocks.py {error}; {SNAPSHOT.relative_to(SNAPSHOT.parents[2])} has the last snapshot.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
