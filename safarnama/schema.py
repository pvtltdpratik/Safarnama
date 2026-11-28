"""Schema management, continuing the project's original approach (create_all + additive column upgrades).

`flask --app app init-db` (and app start-up) runs `upgrade()`:
  1. create any missing tables;
  2. add any model column missing from an existing table (additive only, never drops data);
  3. run each numbered data migration once, recorded in the `schema_migrations` table.
"""
from sqlalchemy import inspect, text

from .extensions import db


def _column_ddl(column, dialect):
    ddl = f'{column.name} {column.type.compile(dialect=dialect)}'
    default = column.default.arg if column.default is not None and not callable(column.default.arg) else None
    if default is not None:
        if isinstance(default, bool):
            default = 1 if default else 0
        ddl += f" DEFAULT {default!r}" if isinstance(default, str) else f' DEFAULT {default}'
        if not column.nullable:
            ddl += ' NOT NULL'
    return ddl


def _add_missing_columns():
    inspector = inspect(db.engine)
    dialect = db.engine.dialect
    for table in db.metadata.sorted_tables:
        existing = {c['name'] for c in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing:
                db.session.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {_column_ddl(column, dialect)}'))
    db.session.commit()


def _m001_roles():
    db.session.execute(text("UPDATE users SET role = 'traveller' WHERE role IS NULL OR role = 'user'"))


def _m002_booking_status():
    db.session.execute(text("UPDATE bookings SET status = 'Pending' WHERE status IS NULL OR status = 'Requested'"))
    db.session.execute(text("UPDATE bookings SET payment_state = 'paid' WHERE paid_at IS NOT NULL AND (payment_state IS NULL OR payment_state = 'unpaid')"))
    db.session.execute(text("UPDATE bookings SET payment_state = 'unpaid' WHERE payment_state IS NULL"))


def _m003_bookings_service_nullable():
    """The original bookings.service_id was NOT NULL; stay and package bookings have no legacy service row."""
    if db.engine.dialect.name != 'sqlite':
        return
    columns = db.session.execute(text('PRAGMA table_info(bookings)')).fetchall()
    service = next((c for c in columns if c[1] == 'service_id'), None)
    if not service or service[3] == 0:  # column 3 = notnull flag
        return
    db.session.execute(text('ALTER TABLE bookings RENAME TO bookings_old'))
    # SQLite keeps index names on a renamed table; drop them so the new table can create its own.
    for idx in db.session.execute(text("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='bookings_old' AND sql IS NOT NULL")).fetchall():
        db.session.execute(text(f'DROP INDEX IF EXISTS "{idx[0]}"'))
    # Create on the session's own connection, in the same transaction as the rename.
    db.metadata.tables['bookings'].create(bind=db.session.connection())
    _copy_old_bookings()


def _copy_old_bookings():
    """Moves rows from bookings_old (left by the table rebuild) into bookings, then drops it."""
    exists = db.session.execute(text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bookings_old'")).first()
    if not exists:
        return
    old = {r[1] for r in db.session.execute(text('PRAGMA table_info(bookings_old)'))}
    new = {r[1] for r in db.session.execute(text('PRAGMA table_info(bookings)'))}
    names = ', '.join(sorted(old & new))
    db.session.execute(text(f'INSERT OR IGNORE INTO bookings ({names}) SELECT {names} FROM bookings_old'))
    db.session.execute(text('DROP TABLE bookings_old'))


def _m005_finish_bookings_rebuild():
    if db.engine.dialect.name == 'sqlite':
        _copy_old_bookings()


def _m004_unrated_destinations():
    """Ratings were hard-coded to 4.0 when a destination was added. Only real reviews count now."""
    db.session.execute(text('UPDATE destinations SET rating = NULL'))


def _m006_sample_names():
    """Sample stays had '(sample)' in their names; the label is now shown (or not) by SHOW_SAMPLE_LABELS."""
    db.session.execute(text("UPDATE stays SET name = REPLACE(name, ' (sample)', '') WHERE is_sample = 1"))
    db.session.execute(text("UPDATE stays SET description = 'A ' || property_type || ' in ' || COALESCE(area, '') "
                            "WHERE is_sample = 1 AND description LIKE 'Development sample listing%'"))


MIGRATIONS = [
    ('001_roles', _m001_roles),
    ('002_booking_status', _m002_booking_status),
    ('003_bookings_service_nullable', _m003_bookings_service_nullable),
    ('004_unrated_destinations', _m004_unrated_destinations),
    ('005_finish_bookings_rebuild', _m005_finish_bookings_rebuild),
    ('006_sample_names', _m006_sample_names),
]


def upgrade():
    db.create_all()
    _add_missing_columns()
    db.session.execute(text('CREATE TABLE IF NOT EXISTS schema_migrations (name VARCHAR(80) PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)'))
    done = {row[0] for row in db.session.execute(text('SELECT name FROM schema_migrations'))}
    for name, fn in MIGRATIONS:
        if name in done:
            continue
        fn()
        db.session.execute(text('INSERT INTO schema_migrations (name) VALUES (:n)'), {'n': name})
        db.session.commit()
