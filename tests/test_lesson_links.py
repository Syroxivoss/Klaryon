"""Lesson links listed under the kept topic headings of a tutorial index."""

import unittest

from klaryon import filter_document

INTRO = ("Machine learning is a branch of computer science that lets programs learn patterns from data "
         "instead of following fixed rules written by hand, and this tutorial walks through each topic in order.")
TOPICS = {
    "1. Data Preprocessing": ["Data Cleaning", "Feature Scaling", "Feature Selection"],
    "2. Exploratory Data Analysis": ["Exploratory Analysis in Python", "Time Series Plots"],
    "3. Model Evaluation": ["Cross Validation", "Confusion Matrix", "Regularization"],
    "4. Supervised Learning": ["Linear Regression", "Decision Trees", "Support Vector Machines"],
    "5. Unsupervised Learning": ["K-Means Clustering", "Principal Component Analysis"],
}


def page():
    body = f"<main><article><h1>Machine Learning Tutorial</h1><p>{INTRO}</p>"
    for n, (topic, lessons) in enumerate(TOPICS.items()):
        body += f"<h2>{topic}</h2><ul>" + "".join(f"<li><a href='/l/{n}/{k}'>{x}</a></li>"
                                                for k, x in enumerate(lessons)) + "</ul>"
    body += f"<h2>Next steps</h2><p>{INTRO.replace('this tutorial', 'the next tutorial')}</p></article></main>"
    return "<html><body>" + body + "</body></html>"


class LessonLinkTest(unittest.TestCase):
    def test_the_lessons_under_each_topic_are_kept(self):
        text = filter_document(page(), input_format="html", article_body=True).text
        for lessons in TOPICS.values():
            for lesson in lessons:
                self.assertIn(lesson, text)

    def test_one_lesson_title_that_reads_like_a_control_stays_in_its_list(self):
        # Two links in one item, joined by plain text, read like a pair of controls.
        mixed = page().replace("<a href='/l/2/1'>Confusion Matrix</a>",
                               "<a href='/l/2/1'>Precision, Recall</a> and <a href='/l/2/9'>F1-Score</a>")
        text = filter_document(mixed, input_format="html", article_body=True).text
        for lesson in ("Cross Validation", "Precision, Recall and F1-Score", "Regularization"):
            self.assertIn(lesson, text)

    def test_a_sentence_led_run_of_lessons_joins_the_index(self):
        lead = ("<p>Deployed models are often served behind an interface that other programs can call, "
                "so that the predictions reach the people and systems that need them.</p><ul>"
                "<li><a href='/l/x/1'>Serving Models with Flask</a></li>"
                "<li><a href='/l/x/2'>Serving Models with FastAPI</a></li></ul>")
        led = page().replace("<h2>Next steps</h2>", lead + "<h2>Next steps</h2>")
        text = filter_document(led, input_format="html", article_body=True).text
        self.assertIn("Serving Models with FastAPI", text)

    def test_three_topics_are_not_enough(self):
        few = page()
        for topic in ("1. Data Preprocessing", "2. Exploratory Data Analysis"):
            few = few.replace(f"<h2>{topic}</h2>", "")
        text = filter_document(few, input_format="html", article_body=True).text
        self.assertNotIn("Decision Trees", text)


if __name__ == "__main__":
    unittest.main()
