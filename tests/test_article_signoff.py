"""Review sign-off material only when the document itself corroborates its role."""

import unittest

from klaryon import filter_document


BODY = (
    "<p>Every spring a team from the local museum visits the hills and measures the depth of the pools beside the trail.</p>"
    "<p>Several ponds kept enough water for the smaller plants to flower until the end of the hottest month of the year.</p>"
    "<p>At the northern site they found a thin layer of grey clay beneath the fallen leaves and the old branches.</p>"
    "<p>The team will compare its measurements with the observations made before the new woodland path opened.</p>"
)
CARD = (
    "<p><strong>Deniz Kaya, Founder of Nature Notes</strong></p>"
    '<p>Deniz Kaya is a writer and photographer who spent many years studying how plants survive on dry hills. '
    'She also works with <a href="/clubs">local nature clubs</a> to bring their collections to schools.</p>'
)
COMMENTS = "<h3>18 comments on the survey</h3><nav><h4>Older comments</h4></nav>"
MAIL = (
    '<p>You can email Deniz Kaya at <a href="/desk">desk@example.org</a> or send a letter to our editorial office. '
    'You can also follow her on the museum website.</p>'
)
CREDIT = "<p>©2024 Deniz Kaya. Distributed by the local press association.</p>"


def read(tail, body=BODY, **options):
    return filter_document(f"<article>{body}{tail}</article>", input_format="html", article_body=True, **options)


class SignoffTests(unittest.TestCase):
    def test_comments_need_paging_and_a_matching_biography(self):
        for comments in (COMMENTS, "<h3>18 yorum</h3><nav><h4>Sonraki yorumlar</h4></nav>"):
            parsed = read(CARD + comments)
            self.assertEqual(parsed.text, read("").text)
            self.assertEqual([d.reasons[0] for d in parsed.decisions if d.action == "review"],
                             ["article_bio", "article_bio", "article_comments"])
        self.assertIn("is a writer", read(CARD.replace("Deniz Kaya is", "Meriç Gül is") + COMMENTS).text)
        self.assertIn("is a writer", read(CARD + COMMENTS.replace("Older comments", "Next page")).text)
        self.assertIn("is a writer", read(CARD + COMMENTS + "<p>A new sample arrived from the research team in June.</p>").text)

    def test_name_and_credit_agree_without_unmasking_contact(self):
        result = read(MAIL + CREDIT)
        contact, = [d for d in result.decisions if d.reasons == ("article_contact",)]
        self.assertEqual(contact.action, "review")
        self.assertIn("[EMAIL]", contact.block.text)
        self.assertNotIn("desk@example", repr(result))
        for credit in (CREDIT.replace("Deniz Kaya", "Another Writer"), ""):
            self.assertIn("You can email", read(MAIL + credit).text)
        self.assertNotIn("You can email", read(MAIL + CREDIT, mask_contacts=False).text)

    def test_editorial_mailbox_requires_roles_and_an_explicit_invitation(self):
        letters = (
            'Our editorial board includes the city editor, a science writer and the magazine editor. '
            'To contact us, email at <a href="/desk">news@example.org</a>.',
            'Yayın kurulu üyeleri arasında bir editör, bir yazar ve bir muhabir yer alıyor. '
            'İletişim için <a href="/desk">news@example.org</a>.',
        )
        for text in letters:
            parsed = read(f"<p>{text}</p>")
            self.assertEqual(parsed.decisions[-1].reasons, ("article_contact",))
            self.assertNotIn("news@example", repr(parsed))
            self.assertNotIn(("article_contact",), [d.reasons for d in read(f"<p>{text}</p>", body="").decisions])
        example = letters[0].replace("To contact us", "The message said to contact us").replace("editorial board", "team")
        self.assertIn("Our team", read(f"<p>{example}</p>").text)
