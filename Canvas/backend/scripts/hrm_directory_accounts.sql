-- Read-only export of HRM Microsoft accounts for scripts/import_directory_accounts.py.
-- Run against the HRM database with: psql -At -v tenant=<tenant-id> -f this-file
-- Active means enabled in Entra, not removed, and allowed in by HRM (access_status ACTIVE).
SELECT coalesce(json_agg(json_build_object(
    'object_id', a.object_id,
    'display_name', coalesce(a.display_name, ''),
    'email', coalesce(nullif(a.mail, ''), a.user_principal_name),
    'active', a.account_enabled AND a.removed_at IS NULL AND a.access_status = 'ACTIVE'
) ORDER BY a.object_id), '[]'::json)
FROM iam.account AS a
WHERE a.tenant_id = :'tenant'::uuid;
