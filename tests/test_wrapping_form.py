"""Pages that a server framework wraps in one form element."""

import unittest

from klaryon import filter_document
from klaryon.disclosure import unwrap_page_form

SENTENCES_EN = [
    "The service returns a list of every pet in the store, sorted by the date it was added.",
    "Each operation accepts a JSON body and answers with a status code and a short message.",
    "Authentication uses an API key that the client sends in a header with every request.",
    "Errors return a code and a description, so a client can show the reason to the user.",
]
SENTENCES_TR = [
    "Servis, mağazadaki her evcil hayvanın listesini eklenme tarihine göre sıralı olarak döndürür.",
    "Her işlem bir JSON gövdesi kabul eder ve bir durum kodu ile kısa bir mesajla yanıt verir.",
    "Kimlik doğrulama, istemcinin her istekte bir başlıkta gönderdiği bir API anahtarıyla yapılır.",
    "Hatalar bir kod ve açıklama döndürür, böylece istemci nedeni kullanıcıya gösterebilir.",
]


def page(sentences, before="", after="", extra=""):
    paragraphs = "".join(f"<p>{s}</p>" for s in sentences)
    return (f"<html><body>{before}<form method='post' action='./index.aspx' id='form1'>"
            "<div class='aspNetHidden'><input type='hidden' name='__VIEWSTATE' value='x'></div>"
            "<div class='header'><a href='/'>Home</a> <a href='/docs'>Docs</a></div>"
            f"<h1>Pet store API</h1>{paragraphs}{extra}<div class='footer'>© 2025 Pet store</div>"
            f"</form>{after}<script>var x = 1;</script></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class WrappingFormTest(unittest.TestCase):
    def test_documentation_inside_a_page_form_is_kept(self):
        for sentences in (SENTENCES_EN, SENTENCES_TR):
            text = read(page(sentences))
            for sentence in sentences:
                self.assertIn(sentence, text)

    def test_only_the_wrapping_form_becomes_a_container(self):
        source = page(SENTENCES_EN)
        unwrapped = unwrap_page_form(source)
        self.assertNotIn("<form", unwrapped)
        self.assertIn("<div method='post' action='./index.aspx' id='form1'>", unwrapped)
        self.assertEqual(unwrapped.count("<div"), source.count("<div") + 1)

    def test_a_sort_list_does_not_block_the_container(self):
        sort = "<select name='sort' aria-label='Sort by'><option>Price: low to high</option><option>Newest first</option></select>"
        text = read(page(SENTENCES_EN, extra=sort))
        for sentence in SENTENCES_EN:
            self.assertIn(sentence, text)
        self.assertNotIn("Price: low to high", text)

    def test_a_closed_dialog_before_the_form_does_not_block_it(self):
        dialog = ("<div class='overlay' style=\"display:none\"><div id='sponsor'>If you find this site useful, "
                  "please consider becoming a sponsor.<button>Open sponsor page</button></div></div>")
        source = page(SENTENCES_EN, before=dialog, after=dialog.replace("sponsor", "survey"))
        self.assertNotIn("<form", unwrap_page_form(source))
        text = read(source)
        for sentence in SENTENCES_EN:
            self.assertIn(sentence, text)
        self.assertNotIn("becoming a sponsor", text)
        shown = page(SENTENCES_EN, before=dialog.replace("display:none", "display:block"))
        self.assertEqual(unwrap_page_form(shown), shown)

    def test_typed_fields_and_forms_beside_text_are_unchanged(self):
        for field in ("<input type='password' name='pw'>", "<textarea>Private draft.</textarea>",
                      "<p contenteditable>Editable</p>",
                      "<span role='textbox'>Type here</span>"):
            source = page(SENTENCES_EN, extra=field)
            self.assertEqual(unwrap_page_form(source), source)
            self.assertNotIn("Private draft.", read(source))
        before = page(SENTENCES_EN, before="<p>A visible notice before the form.</p>")
        self.assertEqual(unwrap_page_form(before), before)
        after = page(SENTENCES_EN, after="<p>A visible notice after the form.</p>")
        self.assertEqual(unwrap_page_form(after), after)
        short = page(SENTENCES_EN[:2])
        self.assertEqual(unwrap_page_form(short), short)


if __name__ == "__main__":
    unittest.main()


class OneLineBoxTest(unittest.TestCase):
    """A site search or a newsletter box inside the page form does not stop it from being read."""

    def test_search_and_newsletter_boxes_are_allowed(self):
        search = "<fieldset id='headersearch'><input type='text' name='q'><input type='submit' value='Go'></fieldset>"
        signup = "<fieldset id='newsletter'><input type='email' name='mail'></fieldset>"
        text = read(page(SENTENCES_EN, extra=search + signup))
        self.assertIn(SENTENCES_EN[0], text)

    def test_multiline_and_password_groups_still_block(self):
        for group in ("<fieldset><textarea name='message'></textarea></fieldset>",
                      "<fieldset><input type='password' name='pw'></fieldset>",
                      "<fieldset><select name='topic'><option>A</option></select></fieldset>"):
            source = page(SENTENCES_EN, extra=group)
            self.assertEqual(unwrap_page_form(source), source)
