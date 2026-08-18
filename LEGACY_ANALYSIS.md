# Legacy Codebase Analysis — Microworld

**Owner app:** `core` (project-level)
**Version:** 1.0.0
**Status:** Active
**Created:** 2026-08-18

---

## Change History

| Version | Date | Author | Summary |
|---------|------|--------|---------|
| 1.0.0 | 2026-08-18 | AI (Claude Fable 5) | Full review of the pre-remake codebase (git `main` at `ba10af0`), motivating and steering the platform rebuild |

---

Scope: the pre-remake backend — Django 5.0 + DRF 3.14, MySQL, 6 apps, ~3,700 LOC. All file:line
references below are against `main` at `ba10af0` (`git show ba10af0:<path>`); the files no longer
exist on the rebuild branches. Sections: §1 security, §2 correctness, §3 architecture, §4
performance, §5 functional gaps, §6 model inventory worth carrying forward.

## §1. Security findings (drove the immediate remake decision)

1. **Committed live credentials** — AWS access/secret key pair in
   `microcentral/environments/development.py:109-110`, SMTP password for `mail@microworld.com.np`
   in `development.py:121` **and** `production.py:143`, hardcoded `SECRET_KEY` in `development.py:7`.
   These are in GitHub history and **must be rotated** regardless of the rebuild.
2. **No permission layer at all.** Zero `permission_classes`, no `DEFAULT_PERMISSION_CLASSES`, no
   roles on `Users`. Any authenticated caller could create/delete admin users, rewrite products and
   company data. `PATCH /authenticate/users/<pk>/` used `fields='__all__'` — echoing the Argon2
   password hash and accepting writes to any field.
3. **Auth silently degrades to unsigned tokens.** `TokenBackend` read `TOKEN_ALGORITHM` /
   `TOKEN_SIGNING_KEY` from env with no defaults and no fail-fast (`authenticate/backend.py:17-18`);
   unset, PyJWT accepts alg `none`. Also: no token-type claim (access/refresh interchangeable), no
   server-side revocation (logout deleted the cookie only), a `decode(verify=False)` escape hatch,
   and development ran with authentication fully disabled (`development.py:34-36`).
4. **Stored XSS.** Product create sanitized `specifications.template` HTML via bleach, but the
   update path (`SpecificationSerializer`) did not — raw HTML rendered on the public product page.
5. **django-silk profiler mounted unauthenticated** (`SILKY_AUTHENTICATION=False`) — recorded
   request bodies including plaintext passwords, readable by anyone reaching the box. Its import in
   `microcentral/urls.py` also broke the production URLConf (silk absent from prod
   `INSTALLED_APPS`).
6. **Broken lockout.** Successful login never called `user.save()` (and wrote a nonexistent
   `session_at` attr), so `login_attempts` never reset — accounts permanently disabled after 9
   lifetime failures. No throttling anywhere; username enumeration via distinct code paths.
7. Weak Argon2 parameters (1 MiB memory vs OWASP's 19 MiB minimum); image "validation" by file
   extension only; CORS allow-all combined with credentials in development.

## §2. Correctness findings

1. `Product.discount_percent`: a `FloatField` shadowed by a same-named `@property` later in the
   class body (`inventory/models.py:75` vs `:110`) — the column never existed in migrations, and the
   property raised `TypeError` whenever `discount` was NULL. Serialized on the public product page
   and every search row → 500s.
2. Public search predicate OR'd `Q(status=True)` with the match terms (`website/views.py:65-70`) —
   every active product matched every query, and disabled products leaked on name match.
3. `ReplyLike.customer` declared `on_delete=models.ForeignKey` (the class, not a handler) —
   customer deletion raised `TypeError` (`customers/models.py:136`).
4. `if add_attribute_ids is not []` — identity comparison, always true (`inventory/views.py:286,290`).
5. Sanitizer/validation failures returned **HTTP 405** for bad data; several endpoints returned 201
   with an empty body; a disabled product returned an error-shaped body with a **200**.
6. `LoginSerializer.validate_password` *returned* a `ValidationError` instead of raising it.
7. Inverted mandatory-field check and an infinite loop in `microcentral/utility/helpers.py` (both
   in dead code).
8. `requirements.txt` was UTF-16-encoded — `pip install -r` failed on most setups.

## §3. Architecture findings

- Business logic lived in views/serializers (no services/selectors); a 140-line search view mixed
  parsing, filtering, faceting, serialization.
- `customers` and `orders` apps were **100% dead code** — models only, no views/serializers/urls;
  `orders` was also absent from production `INSTALLED_APPS`. Checkout/cart never existed.
- No tests (all six `tests.py` were stubs), no CI, no linting, no pagination on most list
  endpoints, no API versioning, no health checks, no audit trail, no Django admin
  (`django.contrib.admin`/`auth`/`contenttypes` not installed).
- Massive duplication: the same image-validation body appeared 17×; per-view empty-response
  conventions varied endpoint to endpoint.
- Sequential integer PKs exposed for all inventory/order entities. `__str__` on 2 of ~25 models.
- Denormalized counters (`Product.rating`, `views`, `total_sold`, comment like counts) had no
  recompute path anywhere; `in_stock` was a mutable integer nothing decremented.

## §4. Performance findings

- Catalogue-wide per-product query loop chained with `.union()` on every public search
  (`website/views.py:190-198`), on top of the §2.2 bug that made every search catalogue-wide.
- Attribute filtering intersected id sets in Python instead of SQL (`website/views.py:158-165`).
- N+1s on product retrieve (nested specs/variations/related with no `select_related`/
  `prefetch_related`), on `category/all`, and in `get_grouped_attributes`.
- Unbounded endpoints: full shortname dump for autocomplete, unpaginated users/taxonomy lists.

## §5. Functional gaps (input to the rebuild concepts)

No cart/checkout · no customer-facing accounts, wishlists, reviews (modelled, never exposed) · no
order lifecycle enforcement, no order number, no status/transition log · no stock ledger,
reservations, or oversell protection (`threshold`/`notify_onlow` existed but nothing consumed
them) · no SKUs; variants were pairwise-linked full Product rows with no parent/child hierarchy ·
no structured specifications (one HTML blob) · no coupon/campaign pricing, no price history · no
tax modelling (Nepal VAT 13%), no shipping fees/zones · search had no ranking, facet counts, or
typo tolerance · no preference tracking despite stored consent fields · no notifications (SMTP
configured, `send_mail` never called) · no audit/`created_by` anywhere · no soft delete — product
deletion CASCADEd through order history · no slugs/SEO URLs, no sitemap, no OpenAPI.

## §6. Legacy model inventory worth carrying forward (as requirements, not code)

- **Taxonomy:** Base → Type → Category(+Brand) → SubCategory chain; Category was brand-coupled
  (`unique_together (type, brand, name)`) — a modeling error to undo. Attribute/AttributeValue per
  Type with priority ordering — the germ of the typed, filterable attribute system the rebuild
  formalizes.
- **Product:** name/shortname/meta fields, price + discount, thumbnail + 4 showcase images with
  alt-texts, tags JSON, warranty/guarantee flags, threshold/notify_onlow, mark (featured), release
  year — the field vocabulary to re-model properly (SKU-bearing variants, structured specs,
  positioned image gallery, stock ledger).
- **Customers:** OAuth subject (`sub`), OTP fields, gender/dob, shipping/billing addresses,
  newsletter + preferred-communication + marketing opt-in consent fields, wishlist M2M, reviews
  with replies and like/dislike — the storefront feature set to rebuild with real endpoints.
- **Orders:** status vocabulary (Pending/Processing/Shipped/Delivered/Cancelled/Returned),
  payment_status (Unpaid/Advance/Partial/Paid), item price snapshots, PaymentHistory as free-text
  method + transaction id — rebuilt as an enforced state machine with an append-only status log
  and **no gateway integration** (per requirement).
- **Company:** store profile (CEO, PAN, contacts, logos, geo point, traffic/parking notes) and
  BusinessTime (free-text day/open/close — rebuild with real `TimeField`s and a unique day).
