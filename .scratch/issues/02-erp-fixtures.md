# 02 — ERP fixture data and lockfile

**What to build:** Create realistic ERP fixture JSON files and the supply_dependencies.lock that drive all shortage calculations and tests. Include negative-test fixtures for lockfile violation scenarios.

**Blocked by:** None — can start immediately.

**Status:** ✅ done

- [x] `fixtures/erp/inventory.json` — 12 SKUs with varied stock levels
- [x] `fixtures/erp/bom.json` — 3 assemblies sharing common components
- [x] `fixtures/erp/demand.json` — 5 production orders with mixed priorities
- [x] `fixtures/erp/purchase_orders.json` — 4 inbound POs partially covering shortages
- [x] `fixtures/supply_dependencies.lock` — all 12 SKUs with suppliers, revisions, MOQs
- [x] `fixtures/bad_fixtures/wrong_revision_po.json` — revision mismatch test data
- [x] `fixtures/bad_fixtures/unknown_supplier.json` — unauthorized supplier test data
- [x] `fixtures/bad_fixtures/missing_sku_lock.json` — incomplete lockfile test data
- [x] At least 3 CRITICAL and 2 HIGH shortage scenarios created by the data
