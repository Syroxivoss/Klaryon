"""A tutorial that repeats an instruction inside a run of distinct steps keeps every copy."""

import unittest

from klaryon import filter_document

INTRO = ("This tutorial shows how to model a small bracket and round its edges, one command at a time, "
         "so that the finished part can be printed without any further cleanup.")
STEPS = [
    "Select the closed curve at the base of the bracket.",
    "At the edge prompt, click ChainEdges and select the front edge.",
    "Press Enter to close that edge selection.",
    "At the edge prompt, click ChainEdges and select the back edge.",
    "Press Enter to close that edge selection.",
    "Press Enter again to finish the whole command.",
]


class RepeatedStepTest(unittest.TestCase):
    def test_a_repeated_step_inside_a_procedure_is_kept(self):
        page = (f"<html><body><main><h1>Model a bracket</h1><p>{INTRO}</p><h2>Fillet the edges</h2><ol>"
                + "".join(f"<li>{s}</li>" for s in STEPS) + f"</ol><p>{INTRO.replace('This', 'The next')}</p>"
                "</main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertEqual(result.text.count("Press Enter to close that edge selection."), 2)

    def test_a_repeated_short_menu_entry_is_still_removed(self):
        page = (f"<html><body><main><h1>Model a bracket</h1><p>{INTRO}</p><ul><li>Home</li><li>Tools</li>"
                f"<li>Home</li><li>Help</li></ul><p>{INTRO.replace('This', 'The next')}</p></main></body></html>")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertLessEqual(result.text.count("Home"), 1)


if __name__ == "__main__":
    unittest.main()
