"""A linked step of an instruction list does not end the main span."""

import unittest

from klaryon.quality import _Observed, _main_span
from klaryon.types import Block

PROSE = ("In this guide you build a small application that sends a message from your own computer, "
         "and you learn how each part of the request fits together along the way.")


def row(text, kind="list", link_ratio=0.0, flags=(), dense=False):
    return _Observed(Block(text, kind=kind, link_ratio=link_ratio, region="article"), len(text.split()), flags, 0, dense)


def rows():
    out = [row(PROSE, kind="paragraph", dense=True), row(PROSE + " Again.", kind="paragraph", dense=True)]
    out += [row("Install Python.", link_ratio=0.93, flags=("link_heavy", "short")),
            row("Install the client library with the package manager below.", flags=("no_terminal",)),
            row("pip install client", kind="code", flags=("short", "no_terminal")),
            row("Install and set up the tunnel tool.", link_ratio=0.95, flags=("link_heavy", "short")),
            row("Open the settings page and copy the account key into your file.")]
    out += [row(PROSE + " Then.", kind="paragraph", dense=True)]
    return out


class LinkedStepTest(unittest.TestCase):
    def test_linked_steps_stay_inside_the_span(self):
        self.assertEqual(_main_span(rows()), (0, 7))

    def test_a_linked_list_without_steps_still_ends_it(self):
        links = rows()
        links[3:7] = [row(f"Related guide number {n}", link_ratio=1.0, flags=("link_heavy",)) for n in range(4)]
        self.assertNotEqual(_main_span(links), (0, 7))


    def test_linked_code_names_stay_inside_the_span(self):
        def name(text):
            return row(text, kind="code", link_ratio=1.0, flags=("link_heavy", "short", "no_terminal"))

        page = [row(PROSE, kind="paragraph", dense=True)]
        for entry in ("SecurityMiddleware", "SessionMiddleware", "LocaleMiddleware"):
            page += [name(entry), row(f"Place {entry} near the top of the list so later layers can use it.")]
        self.assertEqual(_main_span(page + [row(PROSE + " Then.", kind="paragraph", dense=True)]), (0, 7))


    def test_step_numbers_and_code_captions_stay_inside_the_span(self):
        def plain(text, kind="paragraph", **kw):
            return _Observed(Block(text, kind=kind, region="body"), len(text.split()), kw.get("flags", ()), 0,
                             kw.get("dense", False))

        page = [plain(PROSE, dense=True)]
        for n in range(1, 6):
            page += [plain(f"0{n}", flags=("short",)), plain(f"Step heading {n}", kind="heading"),
                     plain("Terminal", flags=("short",)), plain(f"npm run step{n}", kind="code")]
        page.append(plain(PROSE + " Then.", dense=True))
        self.assertEqual(_main_span(page), (0, 21))


    def test_a_code_caption_carries_the_span_on_to_the_list_after_it(self):
        page = [row(PROSE, kind="paragraph", dense=True), row(PROSE + " Again.", kind="paragraph", dense=True),
                row("CODE Location as of 2019-04-29 and later", kind="paragraph", flags=("no_terminal",)),
                row('repo_basedir="/var/db/repos"', kind="code", flags=("no_terminal",)),
                row("See also", kind="heading", flags=("short", "no_terminal")),
                row("The primary configuration directory for the package manager.")]
        self.assertEqual(_main_span(page), (0, 5))


    def test_the_span_runs_on_through_a_linked_step_after_the_last_paragraph(self):
        page = [row(PROSE, kind="paragraph", dense=True), row(PROSE + " Again.", kind="paragraph", dense=True),
                row("Set up a webhook that runs when your number receives a message.", flags=("no_terminal",)),
                row("Open the Active Numbers page in the console.", link_ratio=0.81, flags=("link_heavy",)),
                row("In the configuration section, paste the forwarding address."),
                row("Save the configuration and send a test message to your number.")]
        self.assertEqual(_main_span(page), (0, 5))


if __name__ == "__main__":
    unittest.main()
