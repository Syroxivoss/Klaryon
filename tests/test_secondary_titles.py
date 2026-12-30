"""Move only verified alternate headlines to review and retain their Markdown level."""
from html import escape
import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "Students open a reading room at the station",
    "The station library opened on Saturday after volunteers collected more than a thousand donated books.",
    "Travelers can borrow books while waiting for the evening train and return them on their next trip.",
)
TR = (
    "Öğrenciler istasyonda bir okuma salonu açtı",
    "Gönüllüler binin üzerinde kitap topladıktan sonra istasyonun okuma salonu cumartesi günü kapılarını açtı.",
    "Akşam trenini bekleyen yolcular kitap ödünç alabilecek ve bir sonraki yolculukta kitapları geri getirebilecek.",
)


def article(parts=EN, level=2, prefix="", between="", suffix="", desc=None):
    name, a, b = parts
    description = a if desc is None else desc
    return (f'<head><meta property="og:title" content="{escape(name + suffix)}">'
            f'<meta property="og:description" content="{escape(description)}"></head>'
            f'<main>{prefix}<h{level}>{name}</h{level}>{between}<p>{a}</p><p>{b}</p></main>')


def credit(tr=False):
    title, a, b = TR if tr else EN
    name, location = (("Yazan Deniz Akın", "İZMİR, 4 Mart 2025 (XYZ) – ") if tr else
                      ("By Robin West", "NORTH BAY, Mar 4, 2025 (XYZ) - "))
    photo = '<div class="image-caption">Station library</div>'
    source = article((title, location + a, b), 4, between=photo + f"<p>{name}</p>",
                     suffix=" | Culture", desc=name + " " + location + a[:90])
    return source, name, location


def reviewed(source):
    result = filter_document(source, input_format="html", article_body=True)
    return [d for d in result.decisions if "headline_and_lead" in d.evidence]


class HeadlineTests(unittest.TestCase):
    def test_alternate_levels_are_preserved_in_markdown_only(self):
        for parts in (TR, EN):
            name, a, b = parts
            for level in (2, 3, 4):
                with self.subTest(name=name, level=level):
                    src = article(parts, level)
                    out = filter_markdown(src)
                    self.assertEqual(out.body.text, a + "\n\n" + b)
                    self.assertEqual(out.markdown, "#" * level + " " + name + "\n\n" + out.body.text)
                    self.assertEqual(filter_markdown(src, include_title=False).markdown, out.body.text)
                    self.assertIn(name, filter_document(src, input_format="html").text)
                    self.assertEqual([d.reasons for d in reviewed(src)], [("article_title",)])

    def test_separate_writers_leave_news_datelines_intact(self):
        for tr in (False, True):
            src, name, location = credit(tr)
            with self.subTest(tr=tr):
                out = filter_markdown(src)
                self.assertTrue(out.body.text.startswith(location))
                self.assertNotIn(name, out.markdown)
                self.assertTrue(out.markdown.startswith("#### "))
                self.assertEqual([d.reasons for d in reviewed(src)], [("article_title",), ("article_metadata",)])
                self.assertFalse(reviewed(src.replace(name, "Join Us Today")))
                self.assertFalse(reviewed(src.replace("2025", "yesterday")))
                self.assertFalse(reviewed(src.replace("XYZ", "xyz")))
                self.assertFalse(reviewed(src.replace("2025", "2025 results")))

    def test_short_or_long_caption_with_the_same_story(self):
        s, writer, lead = credit()
        long = "Visitors at the original entrance of the station library during the opening ceremony on Saturday morning"
        for src in (s, s.replace("Station library", long)):
            with self.subTest(length=len(src)):
                m = filter_markdown(src)
                self.assertTrue(m.markdown.startswith("#### " + EN[0] + "\n\n" + lead))
                self.assertNotIn(writer, m.markdown)
                self.assertNotIn(EN[0], filter_markdown(src, include_title=False).markdown)
                self.assertFalse(reviewed(src.replace("Mar 4", "Feb 31")))
                self.assertFalse(reviewed(src.replace("Mar 4", "bad date")))
                self.assertFalse(reviewed(src.replace("By Robin West", "By a Visitor")))
                self.assertFalse(reviewed(src.replace("<main>", '<main class="ad">')))

    def test_a_clock_needs_a_linked_date_in_a_metadata_row(self):
        for parts, day, hour in ((EN, "4 March 2025", "4:15 pm"), (TR, "4 Mart 2025", "16:15")):
            prefix = (f'<ul><li class="article-meta"><a href="/calendar">{day}</a></li>'
                      f'<li>{hour}</li></ul>')
            source = article(parts, prefix=prefix, suffix=" | News")
            self.assertEqual([d.block.text for d in reviewed(source)], [hour, parts[0]])
            self.assertNotIn(hour, filter_markdown(source).markdown)
            for before, after in (
                ("article-meta", "other"), (day, "30 February 2025"), (hour, "28:00"),
                (hour, "16:15 results"), (hour, "<code>16:15</code>"),
                ("</ul>", "</ul></main><main>"),
            ):
                with self.subTest(replacement=after):
                    self.assertFalse(reviewed(source.replace(before, after)))

    def test_section_headings_inside_other_structures_are_untouched(self):
        for tag in ("blockquote", "aside", "figure", "li", "form", "nav", "table"):
            s = article().replace("<h2>", f"<{tag}><h2>").replace("</h2>", f"</h2></{tag}>")
            with self.subTest(tag=tag):
                self.assertFalse(reviewed(s))

    def test_unrelated_headings_and_missing_or_disagreeing_fields(self):
        name, a, b = EN
        for src in (
            article(EN, 5), article(EN, prefix=f"<p>{b}</p>"), article(desc=b), article(desc=""),
            article(desc=a[:50]), article(desc=a[:75] + " text"), article((name, a, a)),
            article(EN, prefix="<h1>The station library project</h1>"),
            article().replace("</head>", '<meta property="og:title" content="Another story"></head>'),
            article().replace("</head>", '<meta property="og:description" content="Different lead"></head>'),
            article().replace("og:title", "random"), article().replace("<h2>", "<h2 hidden>"),
            article().replace("</main>", f"<h3>{name}</h3></main>"),
            article().replace("<h2>", '<h2><a href="/start">').replace("</h2>", "</a></h2>"),
            article().replace("<h2>", "<h2><code>").replace("</h2>", "</code></h2>"),
            article().replace("<h2>", "<blockquote><h2>").replace("</h2>", "</h2></blockquote>"),
            article().replace("</h2>", "</h2></main><main>"), article().replace("open a", "open a new", 1),
        ):
            with self.subTest(html=src):
                self.assertFalse(reviewed(src))
