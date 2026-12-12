"""The demo content seed: what it writes, that it is idempotent, and that
removal deletes the seeded FAQ items and posts only."""

from __future__ import annotations

from io import StringIO

from authenticate.constants import AuthorityType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from inventory.tests.factories import make_user

from content.models import BlogPost, FaqItem
from content.validators import body_safety_problems


def _seed(*args: str) -> str:
    out = StringIO()
    call_command("seed_demo_content", *args, stdout=out)
    return out.getvalue()


# The test runner forces DEBUG=False; the seed is development-only, so opt in.
@override_settings(DEBUG=True)
class SeedDemoContentTests(TestCase):
    @classmethod
    def setUpTestData(cls) -> None:
        cls.owner = make_user("owner", AuthorityType.SUPERADMIN)
        cls.own_faq = FaqItem.objects.create(question="Hand-written?", answer="Yes.", is_published=True)
        cls.own_post = BlogPost.objects.create(slug="hand-written", title="Mine", body="Mine.")

    def test_seeds_published_and_draft_faq_and_posts(self) -> None:
        self.assertIn("added 13 FAQ item(s) and 4 blog post(s)", _seed())
        seeded_faq = FaqItem.objects.exclude(pk=self.own_faq.pk)
        self.assertEqual(seeded_faq.filter(is_published=True).count(), 12)
        self.assertEqual(seeded_faq.filter(is_published=False).count(), 1)
        self.assertEqual(seeded_faq.exclude(topic="").count(), 13)
        posts = BlogPost.objects.exclude(pk=self.own_post.pk)
        self.assertEqual(posts.filter(is_published=True, published_at__isnull=False).count(), 3)
        draft = posts.get(is_published=False)
        self.assertIsNone(draft.published_at)
        # Backdated, newest first, with a real JPEG cover each.
        dates = list(posts.filter(is_published=True).order_by("-published_at").values_list("published_at", flat=True))
        self.assertGreater((dates[0] - dates[-1]).days, 20)
        for post in posts:
            with post.cover_image.open("rb") as handle:
                self.assertEqual(handle.read(3), b"\xff\xd8\xff")
            self.assertEqual(body_safety_problems(post.body), [])

    def test_return_answer_states_the_return_window(self) -> None:
        _seed()
        answer = FaqItem.objects.get(question="What is your return policy?").answer
        self.assertIn("**3 days**", answer)

    def test_reseeding_is_idempotent(self) -> None:
        _seed()
        counts = (FaqItem.objects.count(), BlogPost.objects.count())
        self.assertIn("added 0 FAQ item(s) and 0 blog post(s)", _seed())
        self.assertEqual((FaqItem.objects.count(), BlogPost.objects.count()), counts)

    def test_remove_deletes_seeded_rows_and_covers_only(self) -> None:
        _seed()
        covers = [post.cover_image for post in BlogPost.objects.exclude(pk=self.own_post.pk)]
        with self.captureOnCommitCallbacks(execute=True):
            self.assertIn("removed 13 FAQ item(s) and 4 blog post(s)", _seed("--remove"))
        self.assertEqual(list(FaqItem.objects.all()), [self.own_faq])
        self.assertEqual(list(BlogPost.objects.all()), [self.own_post])
        self.assertFalse(any(cover.storage.exists(cover.name) for cover in covers))

    @override_settings(DEBUG=False)
    def test_refuses_outside_development(self) -> None:
        with self.assertRaises(CommandError):
            _seed()
