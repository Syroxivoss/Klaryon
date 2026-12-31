"""Linked tab labels above code panels do not cut a guide's introduction off its body."""

import unittest

from klaryon import filter_document

INTRO = ("Acme is a framework for building small, fast desktop programs from any web front end. "
         "It keeps the interface in a web view and the logic in a compiled core, so programs stay light.")
TABS = ["Bash", "PowerShell", "npm", "Yarn", "pnpm", "deno", "bun", "Cargo"]
BODY = [
    "After you create your first program, read about the project layout to understand what each generated file does.",
    "Acme has three advantages for developers: a secure base, a small bundle and freedom to pick any front end.",
    "Because the core is compiled ahead of time, the memory and thread safety checks happen before a program ships.",
    "Programs use the web view that each system already provides, so a minimal program can be smaller than one megabyte.",
    "Any front end framework works with Acme, and bindings between the web side and the core are generated for you.",
]


class CodeTabTest(unittest.TestCase):
    def test_the_introduction_above_tabbed_commands_is_kept(self):
        tabs = "".join(f'<li><a href="#t{n}">{t}</a></li>' for n, t in enumerate(TABS))
        panels = "".join(f"<pre><code>{t.lower()} create acme-app</code></pre>" for t in TABS)
        nav = "".join(f'<li><a href="/docs/p{n}">Page number {n}</a></li>' for n in range(30))
        page = ("<html><body><nav><ul>" + nav + "</ul></nav><main><h1>What is Acme?</h1>"
                f"<p>{INTRO}</p><p>Get started with one of the commands below.</p><ul>{tabs}</ul>{panels}"
                + "".join(f"<p>{p}</p>" for p in BODY) + "</main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertIn(INTRO, result.text)
        self.assertIn(BODY[-1], result.text)


if __name__ == "__main__":
    unittest.main()
