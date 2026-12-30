"""Keep cited comparison values and avoid restoring menus or advertising."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


INTRO = (
    "<p>The team returned to the district in early June and compared three different sites with similar conditions.</p>"
    "<p>Each report includes the dimensions of the plot and a brief account of how it was used in the past.</p>"
)
END = (
    "<p>Measurements in the different sections were checked against earlier records in the city archive.</p>"
    "<p>The first group of volunteers will visit the gardens in the spring to prepare a separate report.</p>"
)
NAMES = ("Hawthorn Court", "Willow Square", "Red Oak Terrace")
STORY = (
    "{name} was one of the first sites that the committee visited during its survey of the district. "
    "The garden originally served the people living in several rows of cottages near the railway station. "
    "It now has a small orchard that is open to everyone during the summer."
)


def heading(n, name):
    return f"<h3>{n}. <a href='/site-{n}'>{name}</a></h3>"


def entries(style="direct"):
    result = []
    for n, name in enumerate(NAMES, 1):
        body = STORY.format(name=name) + (" The trees face south.", " A stream runs nearby.",
                                          " The paths are narrow.")[n - 1]
        head = heading(n, name)
        if style == "table":
            head = "<table><tr><td>" + head
            section = f"<p>Shallow soil on the eastern slope</p><p>{body}</p></td></tr></table>"
        elif style == "fields":
            section = (
                f"<ul><li>Width: {n} meters</li><li>Light: Partial shade</li>"
                "<li>Orchard: Yes</li><li>Access: No restrictions</li></ul>"
                f"<p><a href='/plan-{n}'>View the plan</a></p><p>{body}</p>"
            )
        else:
            section = f"<p>{body}</p>"
        tail = (
            f"<p>Observations:</p><ul><li>New trees planted in plot {n}</li><li>Stone pathway</li></ul>"
            if style == "labels" else ""
        )
        result.append(head + section + tail)
    return result


def article(content, tag="article"):
    return f"<{tag}>" + INTRO + content + END + f"</{tag}>"


def read(source, **kw):
    return filter_document(source, input_format="html", article_body=True, **kw)


def added(result, reason="numbered_heading"):
    return [d.block.text for d in result.decisions if d.reasons == (reason,) and d.action == "keep"]


HEADER = (
    "<h2>Plot sizes</h2><table><thead><tr>"
    "<th><p><a href='/index'>District</a></p></th><th>Area</th><th>Location</th></tr></thead>"
)
ROWS = (
    "<tbody><tr><td>South</td><td>22 ha</td><td>On the south side of the river</td></tr>"
    "<tr><td><p><a href='/park'>North Park</a></p></td><td>18 ha</td><td>Next to the oak forest</td></tr>"
    "<tr><td>East</td><td>5 ha</td><td>Adjacent to the public library</td></tr></tbody></table>"
)


class SequenceTests(unittest.TestCase):
    def test_numbered_names_describe_distinct_retained_paragraphs(self):
        for tag in ("article", "main"):
            raw = article("".join(entries()), tag)
            result = read(raw)
            self.assertEqual(added(result), [f"{i}. {name}" for i, name in enumerate(NAMES, 1)])
            self.assertNotIn("1. Hawthorn Court", filter_document(raw, input_format="html").text)
            self.assertEqual(comparison_decisions(raw, "html")[2], result.decisions)
            for d in result.decisions:
                if d.reasons == ("numbered_heading",):
                    self.assertIn("link_heavy", d.evidence)
                    self.assertNotIn("/site-", repr(d.block.article))

    def test_names_in_a_table_series_stay_attached_to_each_description(self):
        raw = article("".join(entries("table")), "body")
        result = read(raw)
        self.assertEqual(len(added(result)), 3)
        self.assertEqual(added(result, "section_value"), ["Shallow soil on the eastern slope"] * 2)
        self.assertEqual(result.text.count("Shallow soil"), 3)
        self.assertFalse(added(read(raw.replace("<table>", "<table role='presentation'>"))))

    def test_isolated_table_needs_two_independent_neighbors(self):
        short = "".join(entries("table"))
        start = "<article><p>Our local survey teams spent two months on site before submitting their report.</p>"
        end = "<p>Details of the plans are available for inspection in the town archives each Tuesday.</p></article>"
        self.assertEqual(len(added(read(start + short + end))), 3)
        self.assertFalse(added(read(start + short + "</article>")))
        self.assertFalse(added(read("<article>" + short + end)))

    def test_broken_numbering_duplicate_targets_and_unsafe_links(self):
        blocks = entries()
        source = "".join(blocks)
        for part in (
            "".join(blocks[:2]), blocks[1] + blocks[0] + blocks[2],
            source.replace("2. ", "1. "), source.replace("2. ", "7. "),
            source.replace("/site-2", "/site-1"), source.replace("/site-2", "#jump"),
            source.replace("href='/site-2'", "href='/other' rel='sponsored'"),
            source.replace("href='/site-2'", "href='/other' rel='ugc'"),
            source.replace("href='/site-2'", "href='/other' download"),
            source.replace("href='/site-2'", "href='/other' role='button'"),
            source.replace("href='/site-2'", "href='/other' onclick='return false'"),
            source.replace("Willow Square", "Hawthorn Court"), source.replace("Willow Square", "Buy now"),
            source.replace("Willow Square", "notes@example.org"),
            source.replace("Willow Square", "<code>Willow Square</code>"),
            source.replace(STORY.format(name=NAMES[1]), "Only a short preview."),
            source.replace(STORY.format(name=NAMES[1]) + " A stream runs nearby.",
                           STORY.format(name=NAMES[2]) + " The paths are narrow."),
            source.replace(" A stream runs nearby.", " The trees face south."),
            blocks[0] + "<h3>More sites</h3>" + blocks[1] + blocks[2],
            blocks[0] + "</article><article>" + blocks[1] + blocks[2],
            "<nav>" + source + "</nav>", "<aside>" + source + "</aside>",
        ):
            with self.subTest(part=part[:540]):
                self.assertFalse(added(read(article(part))))
        self.assertFalse(added(read(article(source, "body"))))
        self.assertFalse(added(read(article("".join(heading(i, n) for i, n in enumerate(NAMES, 1))))))

    def test_comparison_attributes_do_not_lose_a_repeated_negative_value(self):
        source = "".join(entries("fields"))
        for mode in ("english", "combined"):
            result = read(article(source), mode=mode, review_repeats=True)
            self.assertEqual(len(added(result)), 3)
            self.assertEqual(len(added(result, "section_value")), 6)
            self.assertEqual(result.text.count("Access: No restrictions"), 3)
            self.assertNotIn("View the plan", result.text)
        self.assertEqual(len(added(read(article(source.replace("Orchard:", "Orchards:", 1))))), 3)
        for part in (
            source.replace("2 meters", "3 meters"),
            source.replace("Orchard:", "Trees:", 1).replace("Light:", "Exposure:", 1),
            source.replace("Light: Partial shade", "Subscribe now"),
            source.replace("Width:", "Orchard:", 1),
            source.replace("Light:", "<a href='/other'>Light:</a>"),
            source.replace("Access:", "<code>Access:</code>"),
            source.replace("Access:", "tips@example.org"),
        ):
            with self.subTest(part=part[:420]):
                result = read(article(part))
                self.assertFalse(added(result))
                self.assertFalse(added(result, "section_value"))

    def test_repeated_labels_require_changing_lists(self):
        source = "".join(entries("labels"))
        result = read(article(source))
        self.assertEqual(added(result, "section_value"), ["Observations:", "Stone pathway"] * 2)
        for part in (
            source.replace("plot 2", "plot 3"),
            source.replace("Observations:", "One observation:", 1),
            source.replace("Stone pathway", "Follow us on Facebook"),
            source.replace("Stone pathway", "tips@example.org"),
            source.replace("Observations:", "<code>Observations:</code>"),
            source.replace("Stone pathway", "<a href='/more'>See more</a>"),
        ):
            self.assertFalse(added(read(article(part)), "section_value"))


class DataGridTests(unittest.TestCase):
    def test_linked_table_labels_have_data_and_an_editorial_heading(self):
        for tag in ("article", "main"):
            for head in (HEADER, HEADER.replace("<thead>", "").replace("</thead>", ""),
                         HEADER.replace("<th>", "<td>").replace("</th>", "</td>")):
                raw = article(head + ROWS, tag)
                result = read(raw)
                self.assertEqual(added(result, "linked_table_value"), ["District", "North Park"])
                self.assertIn("18 ha", result.text)
                self.assertIn("5 ha", result.text)
                self.assertEqual(result.decisions, comparison_decisions(raw, "html")[2])
                self.assertNotIn("North Park", filter_document(raw, input_format="html").text)

    def test_two_isolated_paragraphs_can_support_a_data_table(self):
        brief = "<article><p>Gardeners assembled the following figures at the end of the season.</p>"
        start = brief.replace("the season.", "the season in each of the three districts.")
        finish = "<p>The city also supplied records for each location during its last inspection.</p></article>"
        table = HEADER + ROWS
        result = read(start + table + finish)
        self.assertEqual(added(result, "linked_table_value"), ["District", "North Park"])
        self.assertFalse(added(read(brief + table + finish), "linked_table_value"))
        self.assertFalse(added(read("<article>" + table + finish), "linked_table_value"))
        self.assertFalse(added(read(start + table + "</article>"), "linked_table_value"))

    def test_ineligible_cells_are_never_restored(self):
        table = HEADER + ROWS
        for changed in (
            table.replace("<h2>Plot sizes</h2>", ""),
            table.replace("<thead>", "").replace("</thead>", "").replace("th>", "td>"),
            table.replace("<table>", "<table role='presentation'>"),
            table.replace("<table>", "<table width='100%'>"),
            table.replace("<table>", "<table><tr><td colspan='3'>More links</td></tr>"),
            table.replace("<td>South</td>", ""), table.replace("</table>", ""),
            table.replace("<td>East", "<td hidden>East"),
            table.replace("<th>", "<th colspan='2'>", 1),
            table.replace("href='/park'", "href='/park' rel='sponsored'"),
            table.replace("href='/park'", "href='/index'"), table.replace("href='/park'", "href='#park'"),
            table.replace("North Park", "Buy now"), table.replace("North Park", "user@example.org"),
            table.replace("District", "<code>District</code>"),
            table.replace("District", "<button>District</button>"),
            table.replace("District", "<table><tr><td>District</td></tr></table>"),
            table.replace("22 ha", "south").replace("18 ha", "north"),
            table.replace("On the south side of the river", "south").replace("Next to the oak forest", "north"),
            table.replace("South", "<a href='/south'>South</a>").replace("East", "<a href='/east'>East</a>")
                 .replace("5 ha", "<a href='/size'>5 ha</a>"),
        ):
            with self.subTest(changed=changed):
                self.assertFalse(added(read(article(changed)), "linked_table_value"))
        self.assertFalse(added(read(article(table, "body")), "linked_table_value"))

    def test_file_replay_and_local_link_ids(self):
        source = article("".join(entries("fields")) + HEADER + ROWS)
        with TemporaryDirectory() as temp:
            path = Path(temp)
            src = path / "article.html"
            src.write_text(source, encoding="utf-8")
            output = path / "result"
            run(src, output, article_body=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            for item in output.iterdir():
                self.assertNotIn(b"/site-2", item.read_bytes())
