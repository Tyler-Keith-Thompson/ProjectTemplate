"""Fails when AGENTS.md outgrows its budget: CLAUDE.md includes it, so every session loads all of it."""

import unittest

# In characters, about twice the template's largest render. The owner's maximum is 150,000.
BUDGET = 80_000
LARGEST_SECTIONS = 5


def section_sizes(text):
    """(heading, characters) for each heading's own text, up to the next heading of any level."""
    sizes = []
    in_code_block = False
    for line in text.splitlines(keepends=True):
        if line.startswith("```"):
            in_code_block = not in_code_block
        if not sizes or (line.startswith("#") and not in_code_block):
            sizes.append((line.strip(), 0))
        heading, size = sizes[-1]
        sizes[-1] = (heading, size + len(line))
    return sizes


class AgentsMdTests(unittest.TestCase):
    def test_agents_md_is_within_its_budget(self):
        with open("AGENTS.md", encoding="utf-8") as file:
            text = file.read()

        largest = sorted(section_sizes(text), key=lambda section: -section[1])[:LARGEST_SECTIONS]

        if len(text) > BUDGET:
            sections = "\n".join(f"  {size:>9,}  {heading}" for heading, size in largest)
            self.fail(f"AGENTS.md has {len(text):,} characters; its budget is {BUDGET:,}. Largest sections:\n"
                      f"{sections}\n"
                      "Every session loads this file. Keep the rules, give a module one line in Layout, and move "
                      "detail to docs/agents/ or the module's DocC catalog.")


if __name__ == "__main__":
    unittest.main()
