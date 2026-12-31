"""Event listings whose cards print a partly linked subtitle under each linked title."""

import unittest

from klaryon import filter_document

EVENTS = [
    ("Data Saturday Chicago", "Chicago", "Illinois"), ("River City Code Camp", "Eau Claire", "Wisconsin"),
    ("Cloud Builders Summit", "Atlanta", "Georgia"), ("Visual Tools Live", "Las Vegas", "Nevada"),
    ("Open Hardware Forum", "San Jose", "California"), ("Agents in Practice", "Redwood City", "California"),
    ("Gulf Coast Dev Days", "New Orleans", "Louisiana"),
]
EVENTS_TR = [
    ("Ankara Veri Günü", "Ankara", "Çankaya"), ("Ege Kod Kampı", "İzmir", "Bornova"),
    ("Bulut Zirvesi", "İstanbul", "Kadıköy"), ("Açık Donanım Forumu", "Bursa", "Nilüfer"),
    ("Yapay Zekâ Pratikte", "Antalya", "Muratpaşa"), ("Karadeniz Geliştirici Günleri", "Trabzon", "Ortahisar"),
]


def page(events, kind="Tech conference in", tail="United States"):
    cards = "".join(
        f"<div class='card'><p><a href='/e/{i}/date'>Mar {10 + i} 26</a></p>"
        f"<h2><a href='/e/{i}'>{name}</a></h2>"
        f"<h3>{kind} <a href='/c/{city}'>{city}</a>, <a href='/s/{state}'>{state}</a>, "
        f"<a href='/n'>{tail}</a></h3></div>"
        for i, (name, city, state) in enumerate(events))
    return ("<html><body><nav><a href='/'>Home</a> <a href='/topics'>Topics</a></nav>"
            f"<main><h1>Tech conferences in 2026</h1>{cards}</main>"
            "<footer><a href='/about'>About</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class CardSubtitleTest(unittest.TestCase):
    def test_titles_and_place_lines_are_kept(self):
        for events, kind, tail in ((EVENTS, "Tech conference in", "United States"),
                                   (EVENTS_TR, "Teknoloji konferansı:", "Türkiye Cumhuriyeti")):
            text = read(page(events, kind, tail))
            for name, city, state in events:
                self.assertIn(name, text)
                self.assertIn(f"{kind} {city}, {state}, {tail}", text)

    def test_differently_worded_lines_are_not_a_series(self):
        words = ["Meetup near", "Workshop at", "Summit in", "Talk from", "Panel at", "Fair in", "Hackathon at"]
        cards = "".join(
            f"<h2><a href='/e/{i}'>{name}</a></h2><h3>{words[i]} <a href='/c'>{city}</a>, <a href='/s'>{state}</a></h3>"
            for i, (name, city, state) in enumerate(EVENTS))
        source = f"<html><body><main><h1>Events</h1>{cards}</main></body></html>"
        self.assertNotIn("Hackathon at", read(source))
