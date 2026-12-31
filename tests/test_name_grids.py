"""A grid of linked provider names inside a documentation section neither ends the text nor vanishes."""

import unittest

from klaryon import filter_document

INTRO = ("Acme Auth makes it easy to add sign-in and access control to an application, and it stores "
         "every account in your own database so that you can query users like any other table.")
PROVIDERS = ["Apple", "Bitbucket", "Discord", "Facebook", "GitHub", "GitLab", "Google", "Keycloak",
             "LinkedIn", "Notion", "Slack", "Spotify", "Twitch", "Zoom"]
PRICING = ("Charges apply to monthly active users and to single sign-on users, and the free plan includes "
           "a generous allowance before any of these charges start to apply.")


class NameGridTest(unittest.TestCase):
    def page(self, providers):
        grid = "".join(f'<h3><a href="/guides/{p.lower()}">{p}</a></h3>' for p in providers)
        nav = "".join(f'<li><a href="/docs/p{n}">Guide number {n}</a></li>' for n in range(30))
        return ("<html><body><nav><ul>" + nav + "</ul></nav><main><article><h1>Auth</h1>"
                f"<p>{INTRO}</p><p>{INTRO.replace('Acme Auth', 'It')}</p><h2>Social login</h2>{grid}"
                f"<h2>Pricing</h2><p>{PRICING}</p></article></main></body></html>")

    def test_the_section_after_the_grid_and_the_names_are_kept(self):
        result = filter_document(self.page(PROVIDERS), input_format="html", article_body=True)
        self.assertIn(PRICING, result.text)
        for name in ("Apple", "GitHub", "Zoom"):
            self.assertIn(name, result.text)

    def test_two_linked_names_are_not_a_grid(self):
        result = filter_document(self.page(PROVIDERS[:2]), input_format="html", article_body=True)
        self.assertNotIn("Bitbucket", result.text)


if __name__ == "__main__":
    unittest.main()
