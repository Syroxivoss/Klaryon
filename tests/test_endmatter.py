"""Separate verified end credits without dropping names from actual reporting."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


TEXT = (
    "At the end of the winter the council invited the neighbors to visit the new gardens and inspect the grounds.",
    "Over the summer more than a hundred people brought a variety of flowers and flowering trees to share.",
    "The public opening went ahead as planned, despite the heavy rain in the early hours of the morning.",
    "According to the organizers the garden has already welcomed visitors from every corner of the city.",
)
PERSON = "Jamie Reed"
SECOND = "Ada Bailey"
ROLE = "Contributing Writer"
PROFILE = (
    "Jamie Reed is a writer and photographer whose work on community projects has appeared in city newspapers "
    "and a number of specialist magazines. The original reports and field notes are available in the local archive. "
    "Recent work has focused on small volunteer groups that bring abandoned buildings back into public use. "
    "The community arts project was the subject of an illustrated exhibition in the town hall."
)
CONTACT = (
    'Have a tip? Jamie Reed can be reached at <a href="mailto:news@example.org">news@example.org</a>. '
    'Follow the reporter on <a href="/press">Twitter</a> for further updates.'
)


def paragraphs(*parts):
    return "".join(f"<p>{text}</p>" for text in parts)


def page(tail, *, tag="article", head="", body=TEXT):
    return f"<{tag}><h1>New gardens in the city</h1>{head}{paragraphs(*body)}{tail}</{tag}>"


def read(raw, **kwargs):
    return filter_document(raw, input_format="html", article_body=True, **kwargs)


def bio():
    return paragraphs(f'<a href="/staff">{PERSON}</a>', ROLE, PROFILE)


def reviewed(result):
    return [d for d in result.decisions if d.reasons[0] in {"article_bio", "article_contact"}]


class ClosingProfilesTests(unittest.TestCase):
    def test_credit_names_a_writer_and_the_same_linked_person(self):
        for tag in ("article", "main", "div"):
            html = page(bio(), tag=tag)
            result = read(html)
            self.assertEqual(result.text, "\n\n".join(TEXT))
            self.assertEqual([d.block.text for d in reviewed(result)], [ROLE, PROFILE])
            self.assertTrue(all(d.action == "review" for d in reviewed(result)))
            self.assertIn(PROFILE, filter_document(html, input_format="html").text)
            self.assertEqual(comparison_decisions(html, "html")[2], result.decisions)

    def test_keep_people_without_independent_support(self):
        for html in (
            page(bio().replace(PERSON, "One Person", 1)),
            page(bio().replace(ROLE, "Guest at the ceremony")),
            page(bio().replace("is a writer", "is not a writer")),
            page(bio().replace(f'<a href="/staff">{PERSON}</a>', PERSON)),
            page(bio().replace(PROFILE, TEXT[2])),
            page(bio().replace("writer and photographer", "member of the local council")),
            page(bio().replace("community projects", "<code>site(3)</code>")),
            page(bio() + paragraphs(TEXT[0] + " The total did not change.")),
            page(bio(), body=TEXT[:2]), page(bio(), body=TEXT[:1] * 5),
            page(paragraphs(PROFILE)), page("") + "<article>" + bio() + "</article>",
            page(bio().replace(ROLE, '<button>' + ROLE + '</button>')),
        ):
            with self.subTest(tail=html[-200:]):
                self.assertFalse(reviewed(read(html)))

    def test_match_all_signed_affiliations_in_order(self):
        one = f"{PERSON} is an assistant professor at the central university and a part-time writer."
        two = f"{SECOND} is an associate editor at the regional institute of urban studies."
        signature = f'<p itemprop="author">{PERSON} and {SECOND} | Guest authors</p>'
        html = page(paragraphs(one, two), head=signature)
        self.assertEqual([d.block.text for d in reviewed(read(html))], [one, two])
        for raw in (
            html.replace(signature, ""), html.replace(SECOND, "Tina Coleman", 1),
            page(paragraphs(two, one), head=signature), page(paragraphs(two), head=signature),
            html.replace("associate editor", "active volunteer"),
            html.replace("an associate editor", "not an associate editor"),
            html.replace("an associate editor", "an editor for 12 years"),
        ):
            self.assertFalse(reviewed(read(raw)))
        html = page(paragraphs(f"({one})"), head=paragraphs("By: " + PERSON))
        self.assertEqual([d.block.text for d in reviewed(read(html))], ["(" + one + ")"])

    def test_personal_profile_followed_by_two_social_links(self):
        text = ("Hello and welcome to the garden! I am the editor of this site and have been writing "
                'about <a href="/stories">these stories</a> since my first visit to the park.')
        links = paragraphs('<a href="/a">Instagram</a>', '<a href="/b">LinkedIn</a>')
        raw = page(f"<h2>{PERSON}</h2>" + paragraphs(text) + links)
        self.assertEqual(len(reviewed(read(raw))), 2)
        for link in ("Instagram", "All stories"):
            self.assertFalse(reviewed(read(raw.replace("LinkedIn", link))))

    def test_team_profiles_and_related_contact(self):
        def contributor(name):
            return paragraphs(name, "Staff Writer", '<a href="/account">@author</a>',
                              PROFILE.replace(PERSON, name.split()[0]), f'<a href="/more">More by {name}</a>')
        people = "<h2>Meet our writers</h2>" + contributor(PERSON) + contributor(SECOND)
        contact = ("<h2>Get in touch</h2>" + paragraphs(
            "Our editors would like to hear your questions about the project and any suggestions for future stories.",
            '<a href="/news">Contact the team</a>',
        ))
        html = page(people + contact)
        result = read(html)
        self.assertEqual(result.text, "\n\n".join(TEXT))
        self.assertEqual(sum(d.reasons == ("article_contact",) for d in reviewed(result)), 2)
        self.assertFalse(reviewed(read(html.replace(SECOND, "Another Writer", 1))))
        self.assertFalse(reviewed(read(html.replace("Meet our writers", "Annual meeting"))))

    def test_tip_prompt_requires_a_contact_and_social_evidence(self):
        for enabled in (False, True):
            raw = page(paragraphs(CONTACT))
            result = read(raw, mask_contacts=enabled)
            d, = reviewed(result)
            self.assertEqual((d.action, d.reasons, d.masks), ("review", ("article_contact",), int(enabled)))
            self.assertEqual(result.text, "\n\n".join(TEXT))
            if enabled:
                self.assertNotIn("news@example.org", json.dumps(asdict(result)))
        for text in (
            CONTACT.replace("news@example.org", "[EMAIL]"),
            CONTACT.replace("Have a tip?", "In the latest report,"),
            CONTACT.split(" Follow")[0], CONTACT.replace("reporter", "<code>reporter</code>"),
            "The board asked: " + CONTACT, CONTACT + "</p><p>" + TEXT[0] + " This was widely reported.",
        ):
            self.assertFalse(reviewed(read(page(paragraphs(text)))))

    def test_linked_author_and_short_name_use_a_matching_credit(self):
        head = '<p itemprop="author">By Jamie Reed | Sunday edition</p>'
        intro = '<a href="/bio">Jamie Reed</a>'
        profile = "Jamie is a staff writer covering the city's parks and public spaces for a weekly newspaper."
        html = page(paragraphs(intro, profile), head=head)
        result = read(html)
        self.assertEqual([d.block.text for d in reviewed(result)], [profile])
        self.assertEqual(result.text, "\n\n".join(TEXT))
        self.assertIn(profile, filter_document(html, input_format="html").text)
        self.assertEqual(comparison_decisions(html, "html")[2], result.decisions)
        for variant in (
            html.replace(head, ""), html.replace(head, head.replace(PERSON, SECOND)),
            html.replace(intro, PERSON), html.replace("Jamie is", "Jo is"),
            html.replace("a staff writer", "a regular visitor"),
            html.replace("a staff writer", "not a writer"),
            html.replace("weekly", "12-page"), html.replace("writer", "<code>writer</code>"),
            html.replace("writer", "<button>writer</button>"), html.replace("writer", "<q>writer</q>"),
            html.replace("</article>", paragraphs(TEXT[2] + " A new survey starts tomorrow.") + "</article>"),
            page(paragraphs(intro, profile), head=head, body=TEXT[:2]),
            page(paragraphs(intro, profile), head=head, body=TEXT[:1] * 4),
            page("", head=head) + page(paragraphs(intro, profile)),
        ):
            with self.subTest(raw=variant[-160:]):
                self.assertFalse(reviewed(read(variant)))

    def test_split_name_under_explicit_author_heading(self):
        head = '<p><a href="/staff">Jamie Reed</a></p>'
        tail = "<h2>About the author</h2>" + paragraphs(
            "Jamie", "Reed", "Since joining the team in 2008, Jamie has reported on local government and public works."
        )
        html = page(tail, head=head)
        result = read(html)
        self.assertEqual(result.text, "\n\n".join(TEXT))
        self.assertEqual([d.block.text for d in reviewed(result)][:3], ["About the author", "Jamie", "Reed"])
        self.assertEqual(len(reviewed(result)), 4)
        for raw in (
            html.replace(head, ""), html.replace("About the author", "About the garden"),
            html.replace("Reed</p>", "Tate</p>"), html.replace("reported", "commented"),
            html.replace("Jamie has", "Casey has"), html.replace("2008", "<code>2008</code>"),
        ):
            self.assertFalse(reviewed(read(raw)))

    def test_card_with_articles_by_the_same_person(self):
        head = '<p class="byline">By Jamie Reed</p>'
        links = "".join(f'<li><a href="/story/{n}">Weekend at the {place}</a></li>'
                        for n, place in enumerate(("market", "beach", "farm")))
        tail = ('<h2>Author: <a href="/staff">Jamie Reed</a>, Editor</h2>' +
                paragraphs("A local editor since the opening, Jamie has written many articles on urban planning.",
                           "Jamie also attends an evening class in landscape design at the city college.") +
                f"<h3>Recent stories by Jamie Reed:</h3><ul>{links}</ul>")
        html = page(tail, head=head)
        self.assertEqual(read(html).text, "\n\n".join(TEXT))
        card = reviewed(read(html))
        self.assertEqual(len(card), 4)
        self.assertEqual([card[0].block.text, card[-1].block.text],
                         ["Author: Jamie Reed, Editor", "Recent stories by Jamie Reed:"])
        for raw in (html.replace(head, ""), html.replace("Reed:", "Drew:"),
                    html.replace("Editor", "Student"), html.replace("Jamie also", "The council also"),
                    html.replace("urban", "<q>urban</q>"), html.replace(links, "")):
            self.assertFalse(reviewed(read(raw)))

    def test_social_handle_requires_a_matching_writer(self):
        head = paragraphs('<a href="/staff">Jamie Reed</a>', '<a href="/writers">Science Writer</a>')
        article = "Jamie Reed is a science writer covering stories about open spaces for the local press."
        follow = "Follow Jamie on Mastodon at @jamie."
        for before in (paragraphs(article, follow), paragraphs(article + " " + follow)):
            html = page(before, head=head)
            self.assertEqual(read(html).text, "\n\n".join(TEXT))
            for raw in (html.replace(head, ""), html.replace("Mastodon", "the walk"),
                        html.replace("@jamie", "the library"), html.replace("Follow Jamie", "Follow Taylor"),
                        html.replace("covering", "not covering"), html.replace("open", "16 open"),
                        html.replace("stories", "<code>stories</code>")):
                self.assertFalse(reviewed(read(raw)))

    def test_verified_address_in_a_signed_tip_request(self):
        head = '<p class="byline"><a href="/staff">Jamie Reed</a> City News</p>'
        story = ("Jamie Reed writes about the community for our local paper. "
                 "If you have a story idea, email her at ideas@example.org. Subscribe to our newsletter.")
        html = page(paragraphs(story), head=head)
        for enabled in (False, True):
            result = read(html, mask_contacts=enabled)
            self.assertEqual(result.text, "\n\n".join(TEXT))
            decision, = reviewed(result)
            self.assertEqual((decision.reasons, decision.masks), (("article_contact",), int(enabled)))
            if enabled:
                self.assertNotIn("ideas@example.org", json.dumps(asdict(result)))
            for raw in (
                html.replace(head, ""), html.replace(PERSON, SECOND, 1), html.replace("City News", "& Alex Dean"),
                html.replace("ideas@example.org", "[EMAIL]"), html.replace("email her", "request a copy"),
                html.replace("story idea", "story idea for 2020"), html.replace("writes", "<code>writes</code>"),
                html.replace("local paper", "local paper at desk@example.org"),
                html.replace("newsletter.", "newsletter. The council approved the application."),
            ):
                self.assertFalse(reviewed(read(raw, mask_contacts=enabled)))

    def test_contact_replay_preserves_masks(self):
        with TemporaryDirectory() as work:
            folder = Path(work)
            src = folder / "story.html"
            src.write_text(page(paragraphs(CONTACT)), encoding="utf-8")
            output = folder / "output"
            run(src, output, article_body=True, review_repeats=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            for p in output.iterdir():
                self.assertNotIn(b"news@example.org", p.read_bytes())
