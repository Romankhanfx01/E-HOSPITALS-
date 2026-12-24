# Order Composer module

Owns OPD diagnostic order intent and order persistence. Tables: `orders`; service lines are snapshots resolved through the Organization public catalogue contract. Publishes audited order creation/credit-override events and consumes Patient, Reception encounter, Organization catalogue/pricing, and Identity contracts. Payment is a no-side-effect boundary. Permissions include `order:create` and the distinct credit-override permission. Requirements: Phase 2.6.
