"""Standalone controls and near-misses in article text."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


OPENING = "City staff counted visitors in the public gardens over the course of the summer."
ENDING = "Twice as many people used the southern entrance near the newly restored bridge."
NOTICE = '<p class="gallery-noscript">This gallery requires JavaScript.</p>'
BUTTON = '[button color="red" href="https://example.org/file"]Request a copy[/button]'
DEAL = 'Get our print edition. 12 issues for £9.95. <a href="form">Click here for details.</a>'
SHARE = "Enjoyed this article? Share it with friends!"


def document(middle):
    return f"<article><p>{OPENING}</p>{middle}<p>{ENDING}</p></article>"


def result(source):
    return filter_document(source, input_format="html", article_body=True)


def marked(source):
    return [d.reasons[0] for d in result(source).decisions
            if d.action == "review" and d.reasons[0].startswith("article_")]


class WidgetTests(unittest.TestCase):
    def test_ad_labels_need_repetition_and_distinct_support(self):
        for label in ("Advertisement", "ANZEIGE", "Reklam", "Publicité", "Publicidad"):
            tag = f"<p>— {label} —</p>"
            self.assertEqual(marked(document(tag)), [])
            source = document(tag * 2)
            self.assertEqual(marked(source), ["article_widget"] * 2)
            self.assertEqual(result(source).text, OPENING + "\n\n" + ENDING)
            self.assertIn(label, filter_document(source, input_format="html").text)
            for changed in (source.replace(ENDING, OPENING), source.replace("article", "main"),
                            source.replace(label, label + " 12"),
                            source.replace(tag, tag + "</article><article>", 1)):
                self.assertEqual(marked(changed), [])

    def test_standalone_controls_stay_available_for_review(self):
        controls = [
            (NOTICE, "article_widget"), (f"<p>{BUTTON}</p>", "article_widget"),
            (f"<p>{DEAL}</p>", "article_promotion"), (f"<p>{SHARE}</p>", "article_share"),
            ('<p>Please subscribe to our <a href="news">newsletter</a>.</p>', "article_promotion"),
            ('<p>Bültenimize <a href="news">abone</a> olun.</p>', "article_promotion"),
            ('<div class="article__share"><span>Social channels</span></div>', "article_share"),
            ('<div class="media__footer">Southern entrance © Garden Society</div>', "article_caption"),
        ]
        for control, reason in controls:
            with self.subTest(control=control):
                doc = document(control)
                self.assertEqual(marked(doc), [reason])
                self.assertEqual(result(doc).text, OPENING + "\n\n" + ENDING)
                plain = extract_html(doc)
                tagged = extract_html(doc, article_body=True)
                self.assertEqual(plain, [replace(b, article=None) for b in tagged])
                self.assertEqual(result(doc).decisions[1].block.text, plain[1].text)
                self.assertEqual(marked(doc.replace(ENDING, "Short note.")), [])
                self.assertEqual(marked(doc.replace(ENDING, OPENING)), [])

    def test_existing_interface_decisions_still_take_priority(self):
        for control in ('<p>Subscribe to our <a href="news">newsletter</a>.</p>',
                        '<div class="article__share"><span>Share this story</span></div>'):
            source = document(control)
            for policy in (True, False):
                d = filter_document(source, input_format="html", article_body=policy).decisions[1]
                self.assertEqual((d.action, d.reasons), ("drop", ("ui_text",)))

    def test_messages_need_their_own_markup_and_context(self):
        for item in (
            NOTICE.replace("gallery-noscript", "gallery"), NOTICE.replace("JavaScript.", "JavaScript 6."),
            NOTICE.replace("This gallery", "The application"),
            NOTICE.replace("requires", "does not require"), NOTICE.replace("JavaScript.", "JavaScript. More."),
            NOTICE.replace("JavaScript", "<code>JavaScript</code>"),
            '<div class="no-js"><p>This gallery requires JavaScript.</p><p>Instructions.</p></div>',
            '<div class="photo-footer">A description of the entrance during repairs.</div>',
            '<div class="photo-footer">Image © office@example.org</div>',
            '<div class="share-bar">Production rose by 17 percent</div>',
            '<div class="article-share">The members of each department share these savings.</div>',
            '<p>The definition of an advertisement has changed over the past five years.</p>',
        ):
            with self.subTest(item=item):
                self.assertEqual(marked(document(item)), [])

    def test_prose_and_literals_that_mention_controls(self):
        for text in (
            f"Example {BUTTON}", f"{BUTTON} applies to the source listing.", f"<code>{BUTTON}</code>",
            BUTTON.replace("button]", "btn]"), BUTTON.replace("https://", ""), f"<q>{SHARE}</q>",
            SHARE + " What is the main idea?", "Like this story? Share it with 14 classes.",
            "Enjoyed this article? Share with the class what caught your attention.",
            "The survey compared 12 issues for £9.95. <a href='s'>Click here for details.</a>",
            DEAL.replace("Get", "Do not get"), DEAL.replace("Click here", "Read the text"),
            DEAL.replace("Get", "Get no more than"), DEAL + " The next issue costs £2.50.",
            'Students can sign up for our <a href="news">newsletter</a> in the afternoon.',
            'Subscribe to our newsletter.', 'Subscribe to our <a href="n">newsletter</a>. Save your work.',
        ):
            with self.subTest(text=text):
                self.assertEqual(marked(document(f"<p>{text}</p>")), [])

    def test_long_or_structured_groups_are_not_weak_headers(self):
        header = '<section class="single-header"><p>City desk</p><p>Morning edition</p></section>'
        self.assertEqual(marked(document(header)), ["article_header"] * 2)
        self.assertEqual(marked(document(header.replace("City desk", "<q>City desk</q>"))), [])
        expanded = header.replace("City desk", OPENING).replace("Morning edition", ENDING)
        self.assertEqual(marked(document(expanded)), [])
        self.assertEqual(marked(document('<div class="article__date">Last Wednesday</div>')),
                         ["article_metadata"])
