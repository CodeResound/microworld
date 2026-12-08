# Session 20261208_1214 — core, customers, orders

Branch: `chore/storefront_round_two_triage_20261208_1214`
Scope: Phase 0 of the storefront requests, round 2 (ROADMAP.md §19). The storefront's 38 items and 12 questions were triaged against `dev`: the list was written against `main` @ `fe5cba3`, so most items had already shipped. Contract docs that had fallen behind the served API were corrected. No endpoint, response, schema or behaviour changed.

## Core

## 1. Module

- Name: Core
- Base path: `/api/v1/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session. The documented `Origin` check for customer cookie endpoints now names `login` and `login/verify` as well as `refresh` and `logout`, as served since customers 3.0.0.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- The checkout wording about the staff-set delivery fee (storefront question 8) is the store owner's to supply.

## Customers

## 1. Module

- Name: Customers
- Base path: `/api/v1/customers/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: public reviews: the §3 summary now lists `ordering` (`newest` | `highest` | `lowest`) and `rating` (`1`…`5`), and `meta.rating` lists `breakdown`, all served since 2.5.0. Docs caught up; the API is unchanged.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Orders

## 1. Module

- Name: Orders
- Base path: `/api/v1/orders/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: my orders: the §3 summary now lists `status`, `date_from`, `date_to` and `fiscal_year`, served since 1.5.0 and 1.9.0. Docs caught up; the API is unchanged.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.
