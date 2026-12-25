-- Phase 4 pharmacy fine-grained permissions and demo admin role grant.
-- Existing codes pharmacy:dispense and pharmacy:stock from 0003 are retained.

INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('pharmacy:stock_read', 'pharmacy_stock', 'read', 'View medicine batches, stock and ledger transactions'),
  ('pharmacy:stock_manage', 'pharmacy_stock', 'manage', 'Receive, quarantine and record reasoned stock corrections'),
  ('pharmacy:stock_approve', 'pharmacy_stock', 'approve', 'Approve stock ledger corrections by a second user'),
  ('pharmacy:purchase_read', 'pharmacy_purchase', 'read', 'View pharmacy purchases and GRN headers'),
  ('pharmacy:purchase_manage', 'pharmacy_purchase', 'manage', 'Receive pharmacy purchases into batches'),
  ('pharmacy:dispense_read', 'pharmacy_dispensing', 'read', 'View dispensing queue and dispensing records'),
  ('pharmacy:dispense_manage', 'pharmacy_dispensing', 'manage', 'Verify prescriptions and dispense authorized quantities'),
  ('pharmacy:dispense_verify', 'pharmacy_dispensing', 'verify', 'Verify allergy and safety checks at dispensing'),
  ('pharmacy:sale_read', 'pharmacy_sale', 'read', 'View pharmacy POS sales, receipts and labels'),
  ('pharmacy:sale_manage', 'pharmacy_sale', 'manage', 'Create tagged interim POS sales'),
  ('pharmacy:return_read', 'pharmacy_return', 'read', 'View sales returns and quarantine decisions'),
  ('pharmacy:return_manage', 'pharmacy_return', 'manage', 'Record returns to quarantine and resolve them'),
  ('pharmacy:controlled_read', 'pharmacy_controlled', 'read', 'View controlled-drug register'),
  ('pharmacy:controlled_manage', 'pharmacy_controlled', 'manage', 'Record controlled-drug movements with dual sign-off'),
  ('pharmacy:controlled_approve', 'pharmacy_controlled', 'approve', 'Act as second named signer on controlled-drug movements'),
  ('pharmacy:alert_read', 'pharmacy_alert', 'read', 'View low-stock, near-expiry and discrepancy alerts')
ON CONFLICT (code) DO NOTHING;

INSERT INTO ehospital.role_permissions (role_id, permission_id)
SELECT r.role_id, p.permission_id
FROM ehospital.roles r
CROSS JOIN ehospital.permissions p
WHERE r.code = 'demo_admin'
  AND p.code IN (
    'pharmacy:stock_read', 'pharmacy:stock_manage', 'pharmacy:stock_approve',
    'pharmacy:purchase_read', 'pharmacy:purchase_manage',
    'pharmacy:dispense_read', 'pharmacy:dispense_manage', 'pharmacy:dispense_verify',
    'pharmacy:sale_read', 'pharmacy:sale_manage',
    'pharmacy:return_read', 'pharmacy:return_manage',
    'pharmacy:controlled_read', 'pharmacy:controlled_manage', 'pharmacy:controlled_approve',
    'pharmacy:alert_read'
  )
ON CONFLICT DO NOTHING;
