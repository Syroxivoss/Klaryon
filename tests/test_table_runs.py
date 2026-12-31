"""Data tables whose linked rows continue the kept text of a page."""

import unittest

from klaryon import filter_document
from klaryon.quality import Decision, _table_runs
from klaryon.types import Block

TEAMS = ["Los Angeles Lakers", "San Antonio Spurs", "Golden State Warriors", "Seattle Supersonics", "Utah Jazz",
         "Los Angeles Clippers", "Phoenix Suns", "New York Knicks", "Houston Rockets", "Atlanta Hawks"]
INTRO = [
    "The Denver Nuggets of the National Basketball Association ended the season with a record of 35 wins and 47 losses.",
    "The team scored 8,013 points and yielded 8,235, and Dale Ellis led the scoring with more than 1,200 points.",
    "On the defensive side of the ball, Bryant Stith added 114 steals and Dikembe Mutombo blocked 332 shots.",
]


def row(i, team):
    return (f"<tr><td>November {i + 3}, 1995</td><td>Denver Nuggets {90 + i}</td>"
            f"<td>at <a href='/team/{i}'>{team}</a> {95 + i}</td>"
            f"<td>{'W' if i % 2 else 'L'}</td><td>{i}-{i + 1}</td></tr>")


def page(rows, before="", region="div"):
    intro = "".join(f"<p>{s}</p>" for s in INTRO)
    return ("<html><body><nav><a href='/'>Home</a> <a href='/teams'>Teams</a></nav>"
            f"<{region} class='content'><h1>1995-96 Denver Nuggets Game-by-Game Results</h1>{intro}{before}"
            "<p>Click on column headings to sort.</p>"
            f"</{region}><div class='results'><div class='scroll'>"
            f"<table><tr><th>Date</th><th>Game</th><th>Road</th><th>Res</th><th>Record</th></tr>{rows}</table>"
            "</div></div><footer>© 2025 Stats</footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


def decision(text, action, reasons, kind="table", region="body", link=0.0):
    return Decision(Block(text, kind=kind, region=region, link_ratio=link), action, reasons, ())


def results(region="body", reasons=("detached_from_body",), link=0.45, rows=10, lead="keep"):
    ds = [decision("1995-96 Denver Nuggets Game-by-Game Results", "review", ("article_title",), kind="heading"),
          decision(INTRO[0], lead, ("prose",) if lead == "keep" else ("detached_from_body",), kind="paragraph"),
          decision("Click on column headings to sort.", lead, ("context",) if lead == "keep" else ("detached_from_body",),
                   kind="paragraph"),
          decision("Regular Season Points For: 8013 Points Against: 8235", "review", ("detached_from_body",),
                   kind="paragraph"),
          decision("Date Game Res Home Road Record", "drop" if reasons == ("link_collection",) else "review", reasons,
                   region=region, link=link)]
    action = "drop" if reasons == ("link_collection",) else "review"
    ds += [decision(f"November {i + 3}, 1995 Denver Nuggets {90 + i} at {TEAMS[i % 10]} {95 + i} L", action,
                    reasons, region=region, link=link) for i in range(rows)]
    return ds


class TableRunTest(unittest.TestCase):
    def test_reviewed_rows_after_kept_text_are_kept(self):
        for reasons in (("detached_from_body",), ("web_ui",), ("linked_structure",)):
            ds = results(reasons=reasons)
            self.assertEqual(_table_runs(ds), list(range(4, 15)))

    def test_rows_without_kept_text_nearby_or_removed_rows_stay_out(self):
        self.assertEqual(_table_runs(results(lead="review")), [])
        self.assertEqual(_table_runs(results(reasons=("link_collection",))), [])
        self.assertEqual(_table_runs(results(link=0.95)), [])
        self.assertEqual(_table_runs(results(region="nav")), [])
        self.assertEqual(_table_runs(results(rows=3)), [])

    def test_linked_rows_of_a_results_table_are_kept(self):
        text = read(page("".join(row(i, t) for i, t in enumerate(TEAMS))))
        for sentence in INTRO:
            self.assertIn(sentence, text)
        self.assertIn("at Golden State Warriors 97", text)
        self.assertIn("at Atlanta Hawks 104", text)

    def test_rows_of_links_only_stay_out(self):
        links = "".join(f"<tr><td><a href='/s/{i}'>{t} season</a></td><td><a href='/r/{i}'>{t} roster</a></td></tr>"
                        for i, t in enumerate(TEAMS))
        text = read(page(links))
        self.assertIn(INTRO[0], text)
        self.assertNotIn("Utah Jazz roster", text)

    def test_a_short_table_is_left_to_the_other_rules(self):
        source = page("".join(row(i, t) for i, t in enumerate(TEAMS[:3])))
        before = read(source)
        self.assertIn(INTRO[0], before)
        self.assertNotIn("at Utah Jazz", before)


if __name__ == "__main__":
    unittest.main()
