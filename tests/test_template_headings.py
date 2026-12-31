"""Repeated template subheadings that each open different kept text."""

import unittest

from klaryon.quality import Decision, _template_headings
from klaryon.types import Block


def d(text, kind="paragraph", action="keep", reasons=("prose",), link=0.0):
    return Decision(Block(text, kind=kind, region="main", link_ratio=link), action, reasons, ())


def entries(label, bodies, copy_after=True):
    ds = []
    for n, body in enumerate(bodies):
        first = n == 0 or not copy_after
        ds += [d(label, "heading", "keep" if first else "drop", ("structured",) if first else ("block_copy",)), d(body)]
    return ds


BODIES = ("The firm has built mobile apps for banks and shops since 2009.",
          "This studio designs games and learning apps for schools.",
          "A small team that ships web platforms for health care providers.")
BODIES_TR = ("Firma 2009'dan beri bankalar ve mağazalar için mobil uygulama yapıyor.",
             "Bu stüdyo okullar için oyun ve eğitim uygulamaları tasarlıyor.",
             "Sağlık kuruluşları için web platformları geliştiren küçük bir ekip.")


class TemplateHeadingsTest(unittest.TestCase):
    def test_repeated_labels_over_different_entries_are_kept(self):
        for label, bodies in (("Company overview", BODIES), ("Şirket hakkında", BODIES_TR)):
            ds = entries(label, bodies)
            self.assertEqual(_template_headings(ds), [2, 4])

    def test_labels_over_the_same_text_or_dropped_text_stay_out(self):
        same = entries("About", (BODIES[0],) * 3)
        self.assertEqual(_template_headings(same), [])
        gone = entries("About", BODIES)
        gone[3] = d(BODIES[1], action="drop", reasons=("link_collection",))
        self.assertEqual(_template_headings(gone), [])
        self.assertEqual(_template_headings(entries("About", BODIES[:2])), [])
        self.assertEqual(_template_headings(entries("Related posts", BODIES)), [])


if __name__ == "__main__":
    unittest.main()
