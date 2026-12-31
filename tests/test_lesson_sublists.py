"""Lesson link lists introduced by a sentence or labelled by an image caption."""

import unittest

from klaryon.quality import _lesson_lists, _Observed
from klaryon.types import Block

SENTENCE = "Forecasting models analyze past data to predict future values, and the lessons below cover the main ones."


def heading(text):
    return _Observed(Block(text, kind="heading", region="body"), len(text.split()), ("short",), 0, False)


def prose(text=SENTENCE):
    return _Observed(Block(text, region="body"), len(text.split()), (), 0, True)


def caption(text):
    return _Observed(Block(text, region="body"), len(text.split()), ("short", "no_terminal"), 0, False)


def lesson(text):
    return _Observed(Block(text, kind="list", link_ratio=1.0, region="body"), len(text.split()),
                     ("link_heavy", "short"), 0, False)


def module(n):
    return [heading(f"Module {n}"), prose(), lesson(f"Lesson {n}.1"), lesson(f"Lesson {n}.2")]


class LessonSublistTest(unittest.TestCase):
    def test_a_captioned_list_and_a_sentence_led_list_are_neutral(self):
        rows = module(0) + module(1) + module(2) + module(3)
        rows += [heading("Module 4"), prose(), caption("Semi Supervised Learning"),
                 lesson("Lesson 4.1"), lesson("Lesson 4.2"), prose(), lesson("Lesson 4.3"), lesson("Lesson 4.4"),
                 heading("Module 5")]
        found = _lesson_lists(rows, None)
        captioned = len(module(1)) * 4 + 2
        self.assertIn(captioned, found)
        self.assertTrue({captioned + 1, captioned + 2, captioned + 4, captioned + 5} <= found)

    def test_sentence_led_lists_alone_do_not_make_an_index(self):
        rows = [heading("Downloads")]
        for n in range(5):
            rows += [prose(), lesson(f"file{n}.mp4"), lesson(f"file{n}.webm")]
        rows.append(heading("Credits"))
        self.assertEqual(_lesson_lists(rows, None), set())


if __name__ == "__main__":
    unittest.main()
