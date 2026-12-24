INSERT INTO ehospital.permissions (code, resource, action, description)
VALUES
 ('order:create','order','create','Create lab and radiology orders'),
 ('order:credit_override','order','credit_override','Authorize a payment credit override with reason')
ON CONFLICT (code) DO NOTHING;
