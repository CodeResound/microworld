# Session 20261211_2255 — company, content, core, customers, inventory, notifications, orders

Branch: `refactor/optimize_query_paths_20261211_2255`
Scope: performance pass at the owner's request (Batch A of the 2026-12-11 audit). Query shapes only: the storefront listing drops its price aggregate and `DISTINCT`, the category subtree becomes an inline subquery, the email log drops an unused count, announcement chunks are written in bulk, the policy app detail and changelog stop querying per row, order write views use an id-only lookup, reorder is set-based, list rows count their lines with a subquery, the review rating summary is one grouped query, the trading report reuses its series rows, the public profile derives "open now" from the loaded hours, and the product and collection image streams read their visibility gate with the row. No endpoint, request, response, error code, model or enum changed.

## Company


## 1. Module

- Name: Company
- Base path: `/api/v1/company/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Content


## 1. Module

- Name: Content
- Base path: `/api/v1/content/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Core


## 1. Module

- Name: Core
- Base path: `/api/v1/policy/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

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
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Inventory


## 1. Module

- Name: Inventory
- Base path: `/api/v1/inventory/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.

## Notifications


## 1. Module

- Name: Notifications
- Base path: `/api/v1/notifications/`
- Auth: unchanged this session.

## 2. Conventions

- Response: unchanged this session.
- Error: unchanged this session.
- Auth failures: unchanged this session.
- Pagination: unchanged this session.
- IDs: unchanged this session.
- Times: unchanged this session.
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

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
- List/search/filter/order params: unchanged this session.

## 3. Models

No models were created or modified this session.

## 4. Enums

No enums were created or modified this session.

## 5. Dependency order

Unchanged this session.

**Start here:** unchanged.

## 6. Endpoints

No endpoints were created or modified this session; response bodies are unchanged.

## 7. Flows

No flows changed this session.

## 8. Gaps

- None new this session.
