-- SQL single-line comment
/* SQL block
   comment */
SELECT
    id,
    '-- not a comment' AS tag,
    'it''s /* also not a comment */' AS note,
    CASE WHEN active = 1 THEN 'yes' ELSE 'no' END AS status
FROM users
WHERE active = 1 AND deleted_at IS NULL;
