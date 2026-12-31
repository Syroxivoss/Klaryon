"""Recover explanatory lists and review reaction controls without using their numbers as data."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


OPEN = (
    "<p>Our group returned to the lake at the beginning of spring to observe the nests along the shore.</p>"
    "<p>Most of the birds had already moved to the upper marsh when the lake began to rise in April.</p>"
)
LEAD = "<p>Here are the main observations from the final survey:</p>"
ITEMS = (
    "<ul><li>Several pairs were resting in a patch of tall reeds beside the river.</li>"
    "<li>The team found no eggs in the <code>west</code> section of the marsh.</li>"
    "<li>One of the nests contained 4 eggs.</li></ul>"
)
LIKE = '<button aria-label="Like"><div>36</div></button>'
REPLIES = '<button class="comment-button"><div>13</div></button>'
SHARE = '<button><div>Share</div></button>'


def inspect(tail, tag="article", **options):
    return filter_document(f"<{tag}>{OPEN}{tail}</{tag}>", input_format="html", article_body=True, **options)


def restored(result):
    return [d for d in result.decisions if "closing_list" in d.evidence]


def reactions(result):
    return [d.block.text for d in result.decisions if d.reasons == ("article_share",)]


class ClosingListTests(unittest.TestCase):
    def test_intro_and_ending_survive_together(self):
        for tag in ("div", "article", "main"):
            result = inspect("<h2>Results</h2>" + LEAD + ITEMS, tag)
            # The main span or the closing list rule may keep them; the result is the same.
            ending = [d for d in result.decisions if d.action == "keep"][-4:]
            self.assertEqual([d.block.kind for d in ending], ["paragraph", "list", "list", "list"])
            self.assertIn("main observations from the final survey:", result.text)
            self.assertIn("no eggs in the west", result.text)
            self.assertTrue(result.text.endswith("4 eggs."))
            self.assertTrue(ending[2].block.literal_spans)

    def test_multiple_heads_and_separate_lists(self):
        groups = "".join(
            f"<h3>Field station {j}</h3><ul><li>There were {j} different birds.</li>"
            f"<li>The reading was taken at {j} in the morning.</li></ul>"
            for j in (7, 8, 9)
        )
        result = inspect(LEAD + groups, review_repeats=True, preserve_math=True)
        self.assertEqual(len(restored(result)), 10)
        self.assertIn("Field station 9", result.text)
        self.assertFalse(restored(inspect(LEAD + groups.replace("Field station 9", "Field station 8"))))

    def test_links_controls_and_contacts_do_not_extend_the_span(self):
        for change in ["<a href='/read'>Several pairs were resting in this patch of tall reeds</a>",
                       "Field survey contact team@example.org", "<button>Several</button>",
                       "Subscribe to our newsletter. Several"]:
            for mask in (False, True):
                self.assertEqual(restored(inspect(LEAD + ITEMS.replace("Several", change), mask_contacts=mask)), [])

    def test_a_list_requires_adjacent_prose_in_the_same_scope(self):
        for tail in [LEAD + f"<aside>{ITEMS}</aside>", LEAD + f"<article>{ITEMS}</article>",
                     "<p>Links:</p>" + ITEMS, LEAD + "<ul><li>A single item.</li></ul>",
                     LEAD.replace(":", "") + ITEMS]:
            self.assertFalse(restored(inspect(tail)))


class ReactionTests(unittest.TestCase):
    def test_button_contents_and_all_numbers_go_to_review(self):
        source = f"<article>{OPEN}{LIKE}{REPLIES}{SHARE}</article>"
        result = filter_document(source, input_format="html", article_body=True)
        self.assertEqual(reactions(result), ["36", "13", "Share"])
        self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
        self.assertEqual(result.text, inspect("").text)
        self.assertTrue(all(d.block.article.interactive for d in result.decisions[-3:]))
        self.assertNotIn("comment-button", repr(result))
        self.assertNotIn("Like", repr(result))
        self.assertFalse(reactions(filter_document(source, input_format="html")))

    def test_turkish_and_other_button_labels(self):
        for label, share in [("Beğen", "Paylaş"), ("Comments", "Share"), ("Comentarios", "Compartir")]:
            a = LIKE.replace("Like", label)
            b = '<button><div>14</div></button>'
            self.assertEqual(reactions(inspect(a + b + SHARE.replace("Share", share))), ["36", "14", share])

    def test_plain_numbers_and_other_controls_keep_their_meaning(self):
        merged = '<button aria-label="Like"><div>36</div><div>13</div><div>Share</div></button>'
        for tail in [merged, LIKE + SHARE, LIKE + REPLIES, LIKE + REPLIES + SHARE + OPEN,
                     LIKE + REPLIES + "<p>Share</p>", LIKE + REPLIES.replace("13", "13 kg") + SHARE,
                     LIKE.replace("Like", "Choice") + REPLIES.replace("comment-button", "choice") + SHARE,
                     "<p>36</p><p>13</p><p>Share</p>", LIKE + "<p>13</p>" + SHARE]:
            self.assertFalse(reactions(inspect(tail)))
