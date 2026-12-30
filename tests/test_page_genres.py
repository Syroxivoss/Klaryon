"""Forum threads, product pages and documentation: form controls and repeated items."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html

NAV = "<header><nav><a href='/'>Home</a> <a href='/forums'>Forums</a> <a href='/docs'>Docs</a></nav></header>"
FOOT = "<footer><a href='/terms'>Terms</a> <a href='/privacy'>Privacy</a></footer>"
POSTS = [
    "My espresso machine started leaking from the group head after I descaled it last weekend. Has anyone seen this?",
    "That is almost always the group gasket. Descaling softens old rubber, and it stops sealing properly.",
    "Thanks, a new gasket fixed it. It was only a few dollars.",
    "Same here. Also clean the shower screen while you have it apart.",
]
ACTIONS = "<div class='actions'><a href='#'>Reply</a> <a href='#'>Quote</a> <a href='#'>Like</a></div>"


def _thread(posts=POSTS, actions=ACTIONS):
    # Posts in plain divisions: no article markup separates them.
    body = "".join(f"<div class='message'><div class='user'><a href='/u/{n}'>user{n}</a>"
                   f"<span>Joined: Jan 2019</span></div><time>Mar {n + 3}, 2026</time>"
                   f"<div class='bbWrapper'>{p}</div>{actions}</div>"
                   for n, p in enumerate(posts))
    return f"<html><body>{NAV}<main><article><h1>Group head leaking</h1><div class='thread'>{body}</div></article></main>{FOOT}</body></html>"


def _text(page, article_body=True):
    return filter_document(page, input_format="html", article_body=article_body).text


class ForumThreadTest(unittest.TestCase):
    def test_short_replies_after_repeated_controls_are_kept(self):
        for article_body in (False, True):
            text = _text(_thread(), article_body)
            for post in POSTS:
                self.assertIn(post, text, article_body)
            self.assertNotIn("Reply Quote Like", text)

    def test_comments_after_an_article_stay_out(self):
        article = "".join(f"<p>{s}</p>" for s in (
            "The city council approved the new bicycle lanes on Tuesday after a long public debate.",
            "Construction will begin in March and should finish before the end of the summer season.",
            "Officials expect the lanes to reduce traffic injuries on the busiest streets downtown.",
        ))
        comments = "".join(f"<div class='comment'><p>{p}</p>{ACTIONS}</div>" for p in POSTS[2:])
        page = f"<html><body>{NAV}<main><article><h1>Bike lanes</h1>{article}</article><section class='comments'>{comments}</section></main></body></html>"
        text = _text(page)
        self.assertIn("Officials expect", text)
        for post in POSTS[2:]:
            self.assertNotIn(post, text)


class ControlTest(unittest.TestCase):
    def test_adjacent_controls_are_separate_words(self):
        page = "<main><p><button>Yes</button><button>No</button></p><select><option>v2.4</option><option>v2.3</option></select></main>"
        texts = [b.text for b in extract_html(page)]
        self.assertIn("Yes No", texts)
        self.assertIn("v2.4 v2.3", texts)

    def test_letter_spans_still_join(self):
        page = "<article><p><span>F</span><small>or the world to prosper, ships must reach their ports.</small></p></article>"
        self.assertEqual(extract_html(page)[0].text, "For the world to prosper, ships must reach their ports.")

    def test_documentation_buttons_and_feedback_leave_the_text(self):
        page = (f"<html><body>{NAV}<div class='layout'><div class='content'><h1>Retries</h1>"
                "<p>The client retries failed requests automatically using exponential backoff.</p>"
                "<h2>Configuration</h2><p>Set the max_retries option to change how many attempts are made.</p>"
                "<div><button>Copy</button><pre><code>client = Client(max_retries=5)</code></pre></div>"
                "<p>Retries apply only to connection errors and responses with status 429 or 5xx.</p>"
                "<div class='feedback'><p>Was this page helpful?</p><button>Yes</button><button>No</button></div>"
                f"</div></div>{FOOT}</body></html>")
        text = _text(page)
        self.assertIn("client = Client(max_retries=5)", text)
        self.assertIn("status 429 or 5xx.", text)
        # A lone copy button outside article markup keeps needing the existing evidence.
        for noise in ("Was this page helpful?", "Yes No"):
            self.assertNotIn(noise, text)

    def test_buy_box_leaves_and_product_facts_stay(self):
        page = (f"<html><body>{NAV}<main><h1>Trailmate 40 Backpack</h1>"
                "<div class='buy'><span>$129.00</span><span>In stock</span><label>Quantity</label>"
                "<input type='number'><button>Add to cart</button></div>"
                "<p>The Trailmate 40 is a lightweight hiking backpack with a ventilated back panel.</p>"
                "<ul><li>Its main compartment holds 40 liters and fits a hydration bladder.</li>"
                "<li>The hip belt has two zip pockets large enough for a phone.</li></ul>"
                f"</main>{FOOT}</body></html>")
        text = _text(page)
        self.assertNotIn("Add to cart", text)
        self.assertIn("holds 40 liters", text)

    def test_a_question_followed_by_prose_is_not_feedback(self):
        page = ("<article><p>The client retries failed requests automatically using exponential backoff.</p>"
                "<p>Why use backoff?</p><p>It spreads retries over time so a struggling server can recover.</p>"
                "<p>Set the max_retries option to change how many attempts are made before failing.</p></article>")
        self.assertIn("Why use backoff?", _text(page))


class LeakTest(unittest.TestCase):
    _PRODUCT = "".join(f"<p>{s}</p>" for s in (
        "The Trailmate 40 is a lightweight hiking backpack with a ventilated back panel and rain cover.",
        "Its main compartment holds 40 liters, and a separate sleeve fits a three liter bladder.",
        "The hip belt has two zip pockets large enough for a phone or a few snacks on the trail.",
    ))
    _STORY = "".join(f"<p>{s}</p>" for s in (
        "Belediye meclisi yeni bisiklet yollarını salı günü uzun bir tartışmanın ardından onayladı.",
        "İnşaat mart ayında başlayacak ve yaz sezonu sona ermeden önce tamamlanması bekleniyor.",
        "Yetkililer yolların şehir merkezindeki kazaları azaltmasını bekliyor ve sonuçları izleyecek.",
    ))

    def test_user_cards_leave_and_posts_stay(self):
        text = _text(_thread())
        self.assertNotIn("Joined: Jan 2019", text)
        for post in POSTS:
            self.assertIn(post, text)

    def test_listicle_labels_without_author_links_stay(self):
        items = "".join(f"<div><p>Best {k}</p><p>{p}</p><p><a href='#'>See it</a> <a href='#'>Compare</a></p></div>"
                        for k, p in zip(("Overall", "Budget", "Travel", "Value"), POSTS))
        text = _text(f"<main><article><h1>Best machines</h1>{items}</article></main>")
        # The first label precedes the span; the labels between items are the test.
        for k in ("Best Budget", "Best Travel", "Best Value"):
            self.assertIn(k, text)

    def test_product_suggestions_with_prices_go_to_review(self):
        for title in ("Customers also bought", "Benzer ürünler"):
            cards = "".join(f"<li><a href='/p/{n}'>Trail product number {n}</a> $19</li>" for n in range(4))
            page = f"<main><article><h1>Trailmate 40</h1>{self._PRODUCT}<h2>{title}</h2><ul>{cards}</ul></article></main>"
            result = filter_document(page, input_format="html", article_body=True)
            self.assertNotIn(title, result.text)
            self.assertIn("three liter bladder", result.text)

    def test_copy_button_beside_code_leaves_in_any_region(self):
        page = ("<html><body><div class='content'><h1>Install</h1>"
                "<p>Install the client with the package manager before you configure it.</p>"
                "<div><button>Copy</button><pre><code>pip install client</code></pre></div>"
                "<p>The installer adds a command line tool that checks your settings.</p></div></body></html>")
        text = _text(page)
        self.assertIn("pip install client", text)
        self.assertNotIn("Copy", text)

    def test_turkish_read_more_and_button_words_leave(self):
        for label in ("Devamını oku", "DEVAMINI OKU", "<button>Paylaş</button>", "<button>Share</button>"):
            page = f"<main><article><h1>Bisiklet</h1>{self._STORY}</article></main>".replace(
                "</p><p>", f"</p><p>{label}</p><p>", 1)
            text = _text(page)
            self.assertNotIn(label.replace("<button>", "").replace("</button>", ""), text)
            self.assertIn("kazaları azaltmasını", text)

    def test_prose_beginning_with_the_same_words_stays(self):
        page = f"<main><article><h1>Bisiklet</h1>{self._STORY}<p>Devamını okumak isteyenler raporun tamamına ulaşabilir.</p></article></main>"
        self.assertIn("Devamını okumak isteyenler", _text(page))


class MoreGenresTest(unittest.TestCase):
    _INTRO = ("<p>This lentil soup is the one I make every week in winter, because it needs only one pot.</p>"
              "<p>The lemon at the end keeps it bright, so do not skip it even if the soup tastes finished.</p>")
    _STEPS = ("<h3>Ingredients</h3><ul><li>1 cup red lentils</li><li>2 carrots, diced</li><li>1 lemon, juiced</li></ul>"
              "<h3>Instructions</h3><ol><li>Rinse the lentils until the water runs clear.</li>"
              "<li>Add the carrots and four cups of water.</li><li>Simmer everything for 25 minutes.</li></ol>")

    def _recipe(self, meta):
        return f"<main><article><h1>Red Lentil Soup</h1>{self._INTRO}<h2>Red Lentil Soup</h2>{meta}{self._STEPS}</article></main>"

    def test_recipe_steps_survive_a_time_line(self):
        for article_body in (False, True):
            text = _text(self._recipe("<p>Prep 10 mins Cook 25 mins Servings 4</p>"), article_body)
            self.assertIn("1 cup red lentils", text)
            self.assertIn("Simmer everything for 25 minutes.", text)

    def test_linked_or_fragment_lists_do_not_follow_a_label(self):
        linked = self._STEPS.replace("<li>Rinse", "<li><a href='/r'>Rinse").replace("clear.</li>", "clear.</a></li>")
        page = self._recipe("<p>Prep 10 mins Cook 25 mins</p>").replace(self._STEPS, linked.replace(
            "<li>Add the carrots and four cups of water.</li>", "<li><a href='/x'>Carrots</a></li>"))
        self.assertNotIn("Simmer everything", _text(page))
        fragments = self._recipe("<p>Tags</p>").replace(self._STEPS, "<ul><li>Soup</li><li>Winter</li><li>Lentils</li></ul>")
        self.assertNotIn("Winter", _text(fragments))

    def test_wiki_edit_markers_leave_section_titles(self):
        body = "".join(f"<h2>{h}<span>[<a href='?action=edit'>{m}</a>]</span></h2><p>{p}</p>" for h, m, p in (
            ("History", "edit", "The tower was built in 1348 as part of the walls of the Genoese colony."),
            ("Tarihçe", "düzenle", "Kule 1348 yılında Ceneviz kolonisinin surlarının bir parçası olarak inşa edildi."),
            ("Restoration", "edit source", "The tower was restored in 1967, and it now houses a museum and gallery."),
        ))
        text = _text(f"<main><h1>Galata Tower</h1><p>The Galata Tower is a medieval stone tower in Istanbul.</p>{body}</main>")
        for title in ("History", "Tarihçe", "Restoration"):
            self.assertIn(f"\n{title}\n", f"\n{text}\n")
        self.assertNotIn("[", text)
        plain = extract_html("<h2>Notes [edit]</h2>")[0].text
        self.assertEqual(plain, "Notes [edit]")

    def test_answer_signatures_leave_and_answers_stay(self):
        answers = ("Use the csv module and iterate over the reader. It reads one row at a time.",
                   "If you need pandas, pass chunksize to read_csv and process each chunk separately.")
        body = "".join(f"<div><p>{a}</p><p>answered Mar 3, 2026 <a href='/u/1'>dana</a> 1,204</p></div>" for a in answers)
        page = f"<main><h1>Reading a large CSV file</h1><p>How can I read a large CSV file without loading all of it?</p>{body}</main>"
        text = _text(page)
        self.assertNotIn("answered Mar 3", text)
        for a in answers:
            self.assertIn(a, text)
        story = page.replace("answered Mar 3, 2026 <a href='/u/1'>dana</a> 1,204",
                             "Asked March 3 about the delay, <a href='/u/1'>Dana</a> declined to comment.")
        self.assertIn("declined to comment", _text(story))


if __name__ == "__main__":
    unittest.main()
