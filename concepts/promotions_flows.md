# FLOWS — Promotions

**Owner app:** `promotions`
**Updated:** 2026-12-12
**Purpose:** The user-flow binding layer for the promotions app — connects the product intent in
`concepts/promotions.txt` to the callable endpoints in `backend/promotions/docs/INTEGRATION.md`.
Authored and updated by the backend author in the same commit as any endpoint change (CLAUDE.md §36).

> **Deals and coupons (ROADMAP.md §20 Phases 1–2).** A deal is never fetched from a promotions endpoint
> by the product page or the cart: it rides on the inventory ProductCard / variant and the orders cart
> line as `deal`, so those screens need no extra call. A shopper never calls a promotions endpoint for a
> coupon either: the code is applied through the orders cart (`orders.cart.apply_coupon`), and this app's
> rules decide whether it applies. Staff manage both here.

---

## Flow: Run a weekend sale

- **Actor:** Admin
- **Goal:** Put chosen variants on a deal price for a fixed window that starts and ends on its own.
- **Entry point:** Admin / Campaigns

**Steps:**

1. **Admin / Campaigns** — load the list, filtered by state →
   `GET /api/v1/promotions/admin/campaigns/?state=<draft|scheduled|live|ended>` (`promotions.campaign.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none.
   - *Failure — `VALIDATION_ERROR`:* an unknown `state` — build the tabs from the enum.
2. **Admin / Campaigns (form)** — create the campaign: name, code, headline, description, an optional banner image (send the form as multipart), and the window typed in Nepal time →
   `POST /api/v1/promotions/admin/campaigns/` (`promotions.campaign.create`)
   - **Requires state:** an administrator token.
   - **Side effects:** a draft campaign with no variants; one audit event **(cross-app: audit)**.
   - *Failure — `PROMOTIONS_CAMPAIGN_WINDOW_INVALID`:* the end is not after the start, or the window is over 90 days — inline on the dates.
   - *Failure — `PROMOTIONS_CAMPAIGN_CODE_TAKEN` (409):* inline on the code.
   - *Failure — `VALIDATION_ERROR`:* per-field errors from `error.details` (a code not matching the pattern, a blank name, a description over 2000 characters, an image that is not a JPEG, PNG or WEBP within 5 MB).
   - The form previews the banner through `image_url` with the staff token attached: `GET /api/v1/promotions/campaigns/<id>/image/` (`promotions.storefront.campaign_image`); a draft's image is a 404 without it. Replacing or clearing it (`image: null`) is a `promotions.campaign.update`; the old file is deleted.
3. **Admin / Campaigns (variants tab)** — find a variant with the picker →
   `GET /api/v1/inventory/variants/?q=<term>` (`inventory.variant.list`) **(cross-app: inventory)**
   - **Requires state:** an administrator token.
   - **Side effects:** none — pick the variant `id`; show its regular `price` beside the deal price field. Pick the variant the storefront card shows (the default variant) for the card to carry the deal.
4. **Admin / Campaigns (variants tab)** — add the variant at a deal price, repeat; change or remove one →
   `POST /api/v1/promotions/admin/campaigns/<id>/items/` (`promotions.campaign_item.create`),
   `PATCH /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/` (`promotions.campaign_item.update`),
   `DELETE /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/` (`promotions.campaign_item.delete`);
   the tab lists them with `GET /api/v1/promotions/admin/campaigns/<id>/items/` (`promotions.campaign_item.list`)
   - **Requires state:** the campaign exists; to add, the variant is active and not already in it.
   - **Side effects:** one audit event per write **(cross-app: audit)**. On a live campaign the change is immediate on cards, product pages and carts **(cross-app: inventory, orders)**.
   - *Failure — `PROMOTIONS_ITEM_PRICE_INVALID`:* the deal price is not below the regular price — the message gives the limit.
   - *Failure — `PROMOTIONS_ITEM_DUPLICATE` (409):* already in this campaign — edit its price instead.
   - *Failure — `PROMOTIONS_ITEM_VARIANT_INVALID`:* the variant was withdrawn — pick another.
   - *Failure — `PROMOTIONS_CAMPAIGN_OVERLAP` (409, published campaigns only):* the variant is in another published campaign over overlapping dates — `error.details.overlaps` names it.
5. **Admin / Campaigns (form)** — publish →
   `PATCH /api/v1/promotions/admin/campaigns/<id>/` (`promotions.campaign.update`) with `{ is_published: true }`
   - **Requires state:** the campaign exists.
   - **Side effects:** the state becomes `scheduled`, or `live` if the window has started; from `starts_at` every card, product page and cart line for its variants shows and charges the deal price, with the countdown **(cross-app: inventory, orders)**. The code is frozen from now on. One audit event **(cross-app: audit)**. At `ends_at` it ends on its own — no call needed. Unpublishing returns every variant to its regular price at once.
   - *Failure — `PROMOTIONS_CAMPAIGN_OVERLAP` (409):* a variant is in another published campaign over overlapping dates — remove it or move one window.
   - *Failure — `PROMOTIONS_CAMPAIGN_CODE_LOCKED` (409):* a code change on a campaign that has been published — keep the code.
6. **Admin / Campaigns** — delete a mistake →
   `DELETE /api/v1/promotions/admin/campaigns/<id>/` (`promotions.campaign.delete`)
   - **Requires state:** the campaign was never published.
   - **Side effects:** the campaign and its items are gone; one audit event **(cross-app: audit)**.
   - *Failure — `PROMOTIONS_CAMPAIGN_DELETE_BLOCKED` (409):* it has been published — unpublish it instead.
   - Reading one campaign for the form is `GET /api/v1/promotions/admin/campaigns/<id>/` (`promotions.campaign.read`); `NOT_FOUND` means it was deleted meanwhile.

## Flow: Shop a deal

- **Actor:** Anonymous visitor / Customer
- **Goal:** See what is on deal, how long it lasts, and buy at the deal price.
- **Entry point:** Store / Home deals strip

**Steps:**

1. **Store / Home deals strip** — render one strip per live campaign: headline, description, banner image, end time, countdown →
   `GET /api/v1/promotions/public/campaigns/` (`promotions.storefront.campaigns`)
   - **Requires state:** none (public; a sent token is ignored).
   - **Side effects:** none. `[]` → hide the strip. A non-null `image_url` loads the banner from `GET /api/v1/promotions/campaigns/<id>/image/` (`promotions.storefront.campaign_image`), cacheable for a day; a 404 there → render the strip without it.
   - *Failure — `RATE_LIMIT_EXCEEDED` (429):* hide the strip; retry after `Retry-After`.
2. **Store / Home deals strip** — load a campaign's products →
   `GET /api/v1/promotions/public/campaigns/<code>/products/` (`promotions.storefront.campaign_products`)
   - **Requires state:** the campaign is live.
   - **Side effects:** none. Each entry is an inventory ProductCard with its `deal`: `deal.price` is the price, the card's `price` is struck through, `deal.ends_at` drives the countdown **(cross-app: inventory)**.
   - *Failure — `NOT_FOUND`:* the campaign ended between the two calls — drop that strip.
3. **Store / Product page** — open a card →
   `GET /api/v1/inventory/public/products/<slug>/` (`inventory.storefront.detail`) **(cross-app: inventory)**
   - **Requires state:** the product is on the storefront.
   - **Side effects:** none. Show the selected variant's `deal` ("Deal ends in 2d 4h"); `deal.code` is the offer code in the WhatsApp message.
4. **Store / Cart** — add and check out →
   `POST /api/v1/orders/cart/items/` (`orders.cart_item.create`), `GET /api/v1/orders/cart/` (`orders.cart.read`), `POST /api/v1/orders/checkout/` (`orders.order.checkout`) **(cross-app: orders)**
   - **Requires state:** a signed-in customer — the orders "Build a cart and place the order" flow.
   - **Side effects:** the cart line's `unit_price` is the deal price while it lasts (`regular_price` beside it); the order line keeps the deal price, the regular price and the campaign's name and code.
   - *Failure — `ORDERS_CHECKOUT_PRICE_CHANGED` (409):* the deal ended (or began) after the cart was read — re-read the cart and re-confirm.

## Flow: Run a coupon

- **Actor:** Admin
- **Goal:** Give shoppers a code that takes a percentage or a fixed amount off the items not on a deal, within limits the store sets.
- **Entry point:** Admin / Coupons

**Steps:**

1. **Admin / Coupons** — load the list, filtered by state →
   `GET /api/v1/promotions/admin/coupons/?state=<draft|scheduled|active|ended>` (`promotions.coupon.list`)
   - **Requires state:** an administrator token.
   - **Side effects:** none. Each row carries `net_uses` and `discount_given`.
   - *Failure — `VALIDATION_ERROR`:* an unknown `state` — build the tabs from the enum.
2. **Admin / Coupons (form)** — create: code, percent or fixed, the value, an optional cap (percent only), minimum spend, window in Nepal time, total and per-customer limits →
   `POST /api/v1/promotions/admin/coupons/` (`promotions.coupon.create`)
   - **Requires state:** an administrator token.
   - **Side effects:** the coupon exists; unpublished it is a `draft` no shopper can use. One audit event **(cross-app: audit)**.
   - *Failure — `PROMOTIONS_COUPON_VALUE_INVALID`:* inline on the field `error.details` names (a percentage over 100, a cap on a fixed coupon, a negative minimum spend).
   - *Failure — `PROMOTIONS_COUPON_WINDOW_INVALID`:* the end is not after the start — inline on the dates.
   - *Failure — `PROMOTIONS_COUPON_CODE_TAKEN` (409):* inline on the code.
   - *Failure — `VALIDATION_ERROR`:* per-field errors from `error.details`.
3. **Admin / Coupons (form)** — publish, edit, or stop it →
   `PATCH /api/v1/promotions/admin/coupons/<id>/` (`promotions.coupon.update`); the form reads it with `GET /api/v1/promotions/admin/coupons/<id>/` (`promotions.coupon.read`)
   - **Requires state:** the coupon exists.
   - **Side effects:** published, shoppers can apply it (from `starts_at`, until `ends_at`); the code is frozen from then on. Any change applies to every cart holding the code at its next read; unpublishing makes those carts show it as no longer valid **(cross-app: orders)**. One audit event **(cross-app: audit)**.
   - *Failure — `PROMOTIONS_COUPON_CODE_LOCKED` (409):* a code change after publishing — keep the code.
   - *Failure — `NOT_FOUND`:* deleted meanwhile.
4. **Admin / Coupons** — delete a mistake →
   `DELETE /api/v1/promotions/admin/coupons/<id>/` (`promotions.coupon.delete`)
   - **Requires state:** the coupon was never used.
   - **Side effects:** gone; one audit event **(cross-app: audit)**.
   - *Failure — `PROMOTIONS_COUPON_DELETE_BLOCKED` (409):* it has redemptions — unpublish it instead.

## Flow: Use a coupon at checkout

- **Actor:** Customer
- **Goal:** Type a code, see what it takes off, and pay the reduced total.
- **Entry point:** Store / Cart or Checkout (the code field)

**Steps:**

1. **Store / Cart** — apply the code →
   `POST /api/v1/orders/cart/coupon/` (`orders.cart.apply_coupon`) with `{ code }` **(cross-app: orders)**
   - **Requires state:** a signed-in customer with a non-empty cart; a published coupon that applies to the cart now.
   - **Side effects:** the code is stored on the cart (one per cart). The response is the Cart: show `discount` as its own line and `payable_total` as what the shopper pays. Deal-priced lines get nothing off.
   - *Failure — `PROMOTIONS_COUPON_UNKNOWN` / `_NOT_STARTED` / `_EXPIRED` / `_EXHAUSTED` / `_ALREADY_USED` / `_NOTHING_ELIGIBLE` (400):* show `error.message` under the field.
   - *Failure — `PROMOTIONS_COUPON_MIN_SPEND` (400):* show `error.message`; `error.details.amount_needed` is how much more to add (of items not on a deal).
2. **Store / Cart** — keep shopping; every cart read re-checks the code →
   `GET /api/v1/orders/cart/` (`orders.cart.read`) **(cross-app: orders)**
   - **Requires state:** signed-in customer.
   - **Side effects:** none. `coupon.is_applicable` false (with `reason` and `message`) means it no longer applies — e.g. the cart dropped below the minimum spend; it applies again on its own once the condition holds. Take it off with `DELETE /api/v1/orders/cart/coupon/` (`orders.cart.remove_coupon`).
3. **Store / Checkout** — place the order with the discounted total →
   `POST /api/v1/orders/checkout/` (`orders.order.checkout`) with `expected_total: <payable_total>` **(cross-app: orders)** — the orders "Build a cart and place the order" flow, step 6
   - **Requires state:** as that flow.
   - **Side effects:** the order records `coupon_code`, `discount_amount` and each line's share; one use is written to the coupon's ledger; the code leaves the cart. If the order is later cancelled, the use is given back and the code can be used again; a returned order keeps it.
   - *Failure — `ORDERS_CHECKOUT_PRICE_CHANGED` (409):* the coupon stopped applying (expired, unpublished, or another shopper took its last use) or a price moved — re-read the cart and re-confirm.

## Flow: Watch a coupon's uses

- **Actor:** Admin
- **Goal:** See who used a coupon, on which order, and what it cost the store.
- **Entry point:** Admin / Coupons (redemptions tab)

**Steps:**

1. **Admin / Coupons (redemptions tab)** — the ledger, newest first →
   `GET /api/v1/promotions/admin/coupons/<id>/redemptions/` (`promotions.coupon_redemption.list`)
   - **Requires state:** an administrator token; the coupon exists.
   - **Side effects:** none. A `reversal` row is a cancelled order's use given back.
   - *Failure — `NOT_FOUND`:* the coupon was deleted meanwhile.
2. **Admin / Order detail** — open a row's order →
   `GET /api/v1/orders/admin/<order>/` (`orders.order.read`) **(cross-app: orders)**
   - **Requires state:** an administrator token.
   - **Side effects:** none.

---

## Endpoint coverage

| `permission_key` | `METHOD /path` | Used by flow(s) | Notes |
|------------------|----------------|-----------------|-------|
| `promotions.campaign.list` | `GET /api/v1/promotions/admin/campaigns/` | Run a weekend sale | Staff; `?state=`, `?q=`; paginated |
| `promotions.campaign.create` | `POST /api/v1/promotions/admin/campaigns/` | Run a weekend sale | Window in Nepal time, at most 90 days |
| `promotions.campaign.read` | `GET /api/v1/promotions/admin/campaigns/<id>/` | Run a weekend sale | The edit form |
| `promotions.campaign.update` | `PATCH /api/v1/promotions/admin/campaigns/<id>/` | Run a weekend sale | Publishing changes what shoppers pay; overlap check |
| `promotions.campaign.delete` | `DELETE /api/v1/promotions/admin/campaigns/<id>/` | Run a weekend sale | Never-published only |
| `promotions.campaign_item.list` | `GET /api/v1/promotions/admin/campaigns/<id>/items/` | Run a weekend sale | Regular and deal price side by side |
| `promotions.campaign_item.create` | `POST /api/v1/promotions/admin/campaigns/<id>/items/` | Run a weekend sale | Deal below the regular price |
| `promotions.campaign_item.update` | `PATCH /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/` | Run a weekend sale | |
| `promotions.campaign_item.delete` | `DELETE /api/v1/promotions/admin/campaigns/<id>/items/<item_id>/` | Run a weekend sale | Immediate on a live campaign |
| `promotions.storefront.campaigns` | `GET /api/v1/promotions/public/campaigns/` | Shop a deal | PUBLIC; soonest-ending first |
| `promotions.storefront.campaign_products` | `GET /api/v1/promotions/public/campaigns/<code>/products/` | Shop a deal | PUBLIC; ProductCards with `deal`; 404 unless live |
| `promotions.storefront.campaign_image` | `GET /api/v1/promotions/campaigns/<id>/image/` | Run a weekend sale, Shop a deal | PUBLIC while live; staff token previews any state; load via `image_url` |
| `promotions.coupon.list` | `GET /api/v1/promotions/admin/coupons/` | Run a coupon | Staff; `?state=`, `?q=`; paginated; net uses and discount given |
| `promotions.coupon.create` | `POST /api/v1/promotions/admin/coupons/` | Run a coupon | Percent (optional cap) or fixed; limits; window in Nepal time |
| `promotions.coupon.read` | `GET /api/v1/promotions/admin/coupons/<id>/` | Run a coupon | The edit form |
| `promotions.coupon.update` | `PATCH /api/v1/promotions/admin/coupons/<id>/` | Run a coupon | Publishing lets shoppers use it; code frozen after |
| `promotions.coupon.delete` | `DELETE /api/v1/promotions/admin/coupons/<id>/` | Run a coupon | Never-used only |
| `promotions.coupon_redemption.list` | `GET /api/v1/promotions/admin/coupons/<id>/redemptions/` | Watch a coupon's uses | Uses and reversals; paginated |

## Cross-app dependencies

- **This app references (outbound):** `inventory.variant.list` (the variant picker),
  `inventory.storefront.detail` (the product page), the orders cart, coupon and checkout
  (`orders.cart_item.create`, `orders.cart.read`, `orders.cart.apply_coupon`,
  `orders.cart.remove_coupon`, `orders.order.checkout`) and the staff order detail
  (`orders.order.read`). Every staff write emits a central audit event **(cross-app: audit)**.
- **Referenced by other apps (inbound):** no other flow file calls a promotions endpoint. The orders
  "Build a cart and place the order" flow applies coupons whose rules live here. The `deal`
  this app supplies appears in `concepts/inventory_flows.md` (cards and variants),
  `concepts/orders_flows.md` (cart lines, checkout, staff placement) and
  `concepts/customers_flows.md` (wishlist and recently viewed cards), through inventory's deal
  provider rather than an endpoint.

When an endpoint here is added, changed, or deprecated, grep `concepts/*_flows.md` for its
`permission_key` and update every referencing flow in the same commit (the CLAUDE.md §36 ripple rule) —
not just this file.

## Open questions

- Coupons are online-only and one per cart; no bulk single-use codes, free-shipping coupons, or
  category and brand restrictions (`concepts/promotions.txt`).
- An "on a deal" listing filter is not requested yet (`concepts/promotions.txt` Open questions).
