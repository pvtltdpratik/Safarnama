"""Safarnama application factory."""
import os
import secrets
from datetime import date, datetime
from pathlib import Path

import click
from flask import Flask, render_template, request
from flask_login import current_user

from .config import Config, finalise
from .extensions import db, login_manager
from .money import format_inr
from .security import csrf_token, verify_csrf

STATUS_TONE = {
    'Pending': 'neutral', 'Confirmed': 'success', 'Cancelled': 'neutral', 'Payment failed': 'danger',
    'Refund requested': 'warning', 'Refund processing': 'warning', 'Refunded': 'info',
    'draft': 'neutral', 'submitted': 'info', 'published': 'success', 'paused': 'warning', 'rejected': 'danger',
    'pending': 'warning', 'accepted': 'success', 'declined': 'neutral',
}

POLICY_TEXT = {
    'free_48h': 'Free cancellation up to 48 hours before check-in. After that, the first night is charged.',
    'partial': '50% refund if cancelled at least 7 days before the start date. No refund after that.',
    'non_refundable': 'Non-refundable. Cancelling keeps the booking record but no money is returned.',
}
POLICY_SHORT = {'free_48h': 'Free cancellation (48 h)', 'partial': 'Partial refund', 'non_refundable': 'Non-refundable'}

# Representative photographs by destination category, kept in one place. Each is a generic scene, not a named landmark.
# Categories without a suitable generic photo (heritage, religious) get a neutral non-photographic pattern instead,
# so no page ever shows one famous place standing in for another. Admins can set a real photo per destination.
CATEGORY_PHOTOS = {
    'beaches': ('photo-1507525428034-b723cf961d3e', 'Coastline at sunset'),
    'adventure': ('photo-1464822759023-fed622ff2c3b', 'Mountain landscape'),
    'nature': ('photo-1469474968028-56623f02e42e', 'Misty hills'),
}


def destination_photo(destination, width=1200, height=900):
    """(url, alt, kind) where kind is 'own', 'representative' (generic scene, labelled) or 'placeholder' (pattern)."""
    from flask import url_for
    if destination is not None and destination.image_url and destination.image_url.startswith(('https://', '/')):
        return destination.image_url, destination.name, 'own'
    found = CATEGORY_PHOTOS.get(getattr(destination, 'category', None))
    if not found:
        return url_for('static', filename='img/no-photo.svg'), '', 'placeholder'
    photo_id, alt = found
    url = f'https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w={width}&h={height}&q=80'
    return url, f'Representative photo: {alt.lower()}', 'representative'


def _adopt_legacy_database(app):
    """The default database used to be instance/travelsetu.db. If only that file exists, rename it once so its data is kept."""
    if app.config['SQLALCHEMY_DATABASE_URI'] != 'sqlite:///safarnama.db':
        return
    old = Path(app.instance_path) / 'travelsetu.db'
    new = Path(app.instance_path) / 'safarnama.db'
    if old.exists() and not new.exists():
        old.rename(new)


def _secret_key_for_dev(app):
    path = Path(app.instance_path) / '.dev_secret_key'
    if path.exists():
        return path.read_text().strip()
    key = secrets.token_hex(32)
    path.write_text(key)
    return key


def create_app(overrides=None):
    app = Flask(__name__, instance_relative_config=True, template_folder='../templates', static_folder='../static')
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)
    os.makedirs(app.instance_path, exist_ok=True)
    _adopt_legacy_database(app)
    if not app.config.get('SECRET_KEY') and app.config['ENV_NAME'] != 'production':
        app.config['SECRET_KEY'] = _secret_key_for_dev(app)
    finalise(app.config)
    app.config['VAULT_DIR'] = app.config.get('VAULT_DIR') or os.path.join(app.instance_path, 'vault')
    app.config['UPLOAD_DIR'] = app.config.get('UPLOAD_DIR') or os.path.join(app.instance_path, 'uploads')
    os.makedirs(app.config['VAULT_DIR'], exist_ok=True)
    os.makedirs(app.config['UPLOAD_DIR'], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)

    from .models import Notification, User

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    app.before_request(verify_csrf)

    from .views import account, admin, ai, auth, bookings, main, places, reviews, stays, transport, trips, vendor
    for bp in (main.bp, auth.bp, account.bp, trips.bp, places.bp, stays.bp, bookings.bp, ai.bp,
               transport.bp, vendor.bp, admin.bp, reviews.bp):
        app.register_blueprint(bp)

    @app.after_request
    def security_headers(response):
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
        if current_user.is_authenticated and 'Cache-Control' not in response.headers:
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.context_processor
    def inject_globals():
        unread = 0
        if current_user.is_authenticated:
            unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        name = app.config['APP_NAME']
        accent = (app.config.get('APP_NAME_ACCENT') or '').strip()
        if not accent and ' ' in name:
            accent = name.rsplit(' ', 1)[1]
        if not accent or accent == name or not name.endswith(accent):
            accent = ''
        return {
            'app_name': name,
            'app_name_head': name[:len(name) - len(accent)] if accent else name,
            'app_name_accent': accent,
            'show_sample_labels': app.config['SHOW_SAMPLE_LABELS'],
            'csrf_token': csrf_token,
            'current_year': datetime.now().year,
            'unread_notifications': unread,
            'destination_photo': destination_photo,
            'status_tone': lambda s: STATUS_TONE.get(s, 'neutral'),
            'policy_text': POLICY_TEXT,
            'policy_short': POLICY_SHORT,
            'today': date.today(),
            'is_sample_env': app.config['LOAD_SAMPLE_DATA'] and app.config['SHOW_SAMPLE_LABELS'],
        }

    app.jinja_env.filters['inr'] = format_inr
    app.jinja_env.filters['nicedate'] = lambda d: d.strftime('%a %d %b %Y') if d else '—'
    app.jinja_env.filters['shortdate'] = lambda d: d.strftime('%d %b') if d else '—'
    app.jinja_env.filters['filesize'] = lambda n: f'{n / 1024:.0f} KB' if n < 1024 * 1024 else f'{n / 1048576:.1f} MB'

    def error_page(code, title, message):
        def handler(err):
            detail = getattr(err, 'description', None) if code == 400 else None
            if request.accept_mimetypes.best == 'application/json' or request.is_json:
                return {'error': detail or message}, code
            return render_template('error.html', code=code, title=title, message=detail or message), code
        return handler

    app.register_error_handler(400, error_page(400, 'That request could not be processed', 'Please go back and try again.'))
    app.register_error_handler(403, error_page(403, 'You do not have access to this page', 'If you think you should, ask the trip owner or an administrator.'))
    app.register_error_handler(404, error_page(404, 'Page not found', 'The page may have moved, or the link may be out of date.'))
    app.register_error_handler(413, error_page(413, 'That file is too large', 'Files can be up to 10 MB.'))
    app.register_error_handler(500, error_page(500, 'Something went wrong on our side', 'Your last change may not have been saved. Please try again.'))

    from .schema import upgrade
    from .seed import load_sample_data

    @app.cli.command('init-db')
    def init_db():
        """Create tables, apply upgrades and (in development) load sample data."""
        upgrade()
        if app.config['LOAD_SAMPLE_DATA']:
            click.echo(f'Sample destinations added: {load_sample_data()}')
        click.echo('Database ready.')

    @app.cli.command('make-admin')
    @click.argument('email')
    def make_admin(email):
        """Give an existing account the administrator role."""
        user = User.query.filter_by(email=email.strip().lower()).first()
        if not user:
            raise click.ClickException('No account with that e-mail address.')
        user.role = 'admin'
        db.session.commit()
        click.echo(f'{user.username} is now an administrator.')

    if not app.config.get('TESTING'):
        with app.app_context():
            upgrade()
            if app.config['LOAD_SAMPLE_DATA']:
                load_sample_data()

    return app
