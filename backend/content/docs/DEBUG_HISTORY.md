# Debug History — Content

**Owner app:** content
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-12-09

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-12-09 | AI (Claude Opus 5.5) | First entry: the flaky blog-cover file-name assertion |

## 2026-12-09 — Blog cover test failed 1 run in 16

**Endpoint/module:** `content/tests/test_faq_and_blog.py::BlogAdminTests::test_cover_upload_validate_replace_clear_and_delete` (behind `POST /api/v1/content/admin/blog/`)
**Problem:** The PostgreSQL CI stage failed once with `'c.png' unexpectedly found in 'content/blog/87ca0c138c1e4221b6d67d95e6dbe4cc.png'`.
**Root cause:** The test uploaded a file named `c.png` and asserted that `"c.png"` was not a substring of the stored name, to prove the server renames uploads. The stored name is 32 random hex characters plus `.png`, so whenever the last hex character was `c` the assertion failed. The code was right; the test was wrong.
**Changed files:** `content/tests/test_faq_and_blog.py`
**Fix summary:** The test now matches the whole stored name against `^content/blog/[0-9a-f]{32}\.png$`, which proves the rename without depending on chance.
**Contract impact:** None.
**Tests added/updated:** The one assertion above.
**Notes for future AI:** Never prove "the server renamed it" with a substring check against a short original name; random hex can contain it. Match the generated name's full shape instead.
