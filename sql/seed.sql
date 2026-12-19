INSERT INTO board_theme (name) VALUES ('default'), ('dark')
ON CONFLICT (name) DO NOTHING;

INSERT INTO boards (theme_name, is_hidden, uni_code, name) VALUES
    ('default', FALSE, 'b',    'Random'),
    ('dark',    FALSE, 'tech', 'Technology'),
    ('default', TRUE,  'mod',  'Moderators only (hidden)')
ON CONFLICT (uni_code) DO NOTHING;
