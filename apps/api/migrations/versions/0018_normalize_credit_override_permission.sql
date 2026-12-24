-- Normalize 'order:credit-override' to the Permission value object's
-- lowercase/underscore 'resource:action' format without dropping role grants.
INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
  ('order:credit_override', 'order', 'credit_override',
   'Authorize a payment credit override with reason')
ON CONFLICT (code) DO NOTHING;

INSERT INTO ehospital.role_permissions (role_id, permission_id)
SELECT rp.role_id, new_p.permission_id
FROM ehospital.role_permissions rp
JOIN ehospital.permissions old_p ON old_p.permission_id = rp.permission_id
CROSS JOIN ehospital.permissions new_p
WHERE old_p.code = 'order:credit-override'
  AND new_p.code = 'order:credit_override'
ON CONFLICT DO NOTHING;

DELETE FROM ehospital.role_permissions
WHERE permission_id IN (
    SELECT permission_id FROM ehospital.permissions WHERE code = 'order:credit-override'
);

DELETE FROM ehospital.permissions WHERE code = 'order:credit-override';
