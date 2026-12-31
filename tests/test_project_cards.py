"""Card headings taken for a link collection over their kept descriptions."""

import unittest

from klaryon import filter_document

PROJECTS = [
    ("Understanding How Electronic Pacemakers Work",
     "Get introduced to the field of biomedical engineering by learning how a pacemaker keeps a steady heart rhythm."),
    ("Build a Simple Simon Game Using a Small Board",
     "Using a small board running a simple language, it is possible to build the memory game in an afternoon."),
    ("The Big Bang Z-Pinch Machine",
     "Do you like doing science experiments? This one squeezes a metal can with a pulse of current in a flash."),
    ("Build a Three-Phase Compass Motor",
     "This working three-phase motor can be created on a breadboard with a few parts and a compass needle."),
]


def page():
    menu = "".join(f"<li><a href='/c/{n}'>Topic {n}</a></li>" for n in range(10))
    cards = "".join(f"<h3><a href='/p/{n}'>{title}</a></h3><p>{text}</p>" for n, (title, text) in enumerate(PROJECTS))
    return (f"<html><body><ul>{menu}</ul>{cards}"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


class ProjectCardTest(unittest.TestCase):
    def test_headings_over_kept_descriptions_are_kept(self):
        text = filter_document(page(), input_format="html", article_body=True).text
        for title, description in PROJECTS:
            self.assertIn(title, text)
            self.assertIn(description, text)


if __name__ == "__main__":
    unittest.main()
