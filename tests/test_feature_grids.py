"""A landing page grid of named features is read across the signup buttons between its sections."""

import unittest

from klaryon import filter_document

FEATURES = [("Task List", "Stay on top of your task lists and see what is happening in every project"),
            ("Kanban board", "The modern way to manage tasks by dragging them into completion columns"),
            ("Subtasks", "Split larger tasks into smaller steps that each member can finish alone"),
            ("Gantt Chart", "A bird's eye view of your tasks that lets you adjust plans quickly"),
            ("Private tasks", "Keep personal tasks private while the rest of the team works in the open"),
            ("Calendar", "See every due item in one place and plan the week ahead with your team"),
            ("Discussions", "Talk ideas through with your team in one place instead of long email threads"),
            ("Milestones", "Group lists of tasks and set a goal by a certain date for the whole team"),
            ("Time tracking", "Track your workday or bill clients from the hours logged on each task"),
            ("File storage", "Store and organize all project files next to the tasks that need them")]
PITCH = ("<h2>Plan, discuss and succeed</h2><p>Projects are not just about tasks, and every team needs "
         "different tools. This planner offers everything a team needs to collaborate, from the first idea "
         "to the final delivery, in one shared workspace.</p><p>Very often we manage our tasks while we are "
         "away from the office, so the planner runs on phones, tablets and desktops and keeps every change "
         "in sync for the whole team.</p>")


def grid(features, heading=lambda t: t):
    return "".join(f"<h3>{heading(t)}</h3><ul><li>{d}</li></ul>" for t, d in features)


def page(before):
    buttons = '<p><a href="/ios">App Store</a></p><p><a href="/android">Google Play</a></p>'
    return f"<html><body><div>{PITCH}{buttons}{before}</div></body></html>"


class FeatureGridTest(unittest.TestCase):
    def extract(self, html):
        return filter_document(html, input_format="html", article_body=True).text

    def test_named_feature_grid_after_buttons_is_kept(self):
        text = self.extract(page(grid(FEATURES)))
        self.assertIn("dragging them into completion columns", text)
        self.assertIn("This planner offers everything", text)

    def test_sentence_headings_are_not_features(self):
        text = self.extract(page(grid(FEATURES, lambda t: f"Try the new {t.lower()} today.")))
        self.assertNotIn("dragging them into completion columns", text)

    def test_templated_offers_are_not_features(self):
        offers = [(t, "3 free months of " + d) for t, d in FEATURES]
        self.assertNotIn("dragging them into completion columns", self.extract(page(grid(offers))))
