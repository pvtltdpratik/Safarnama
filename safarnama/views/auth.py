"""Sign-up, e-mail verification, sign-in with a one-time code, sign-out.

The original two-step flow is kept (password, then a 6-digit code sent by e-mail), and hardened:
codes expire after 10 minutes, five wrong attempts void a code, and codes are only shown on screen in development.
"""
import re
import secrets
from datetime import datetime, timedelta
from urllib.parse import urlparse

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from ..extensions import db
from ..models import User
from ..services.mailer import mail_configured, send_mail

bp = Blueprint('auth', __name__)
OTP_TTL = timedelta(minutes=10)
MAX_OTP_ATTEMPTS = 5
USERNAME_RE = re.compile(r'^[A-Za-z0-9_.-]{3,40}$')
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def safe_next(target):
    if not target:
        return None
    parts = urlparse(target)
    return target if not parts.scheme and not parts.netloc and target.startswith('/') else None


def issue_code(user, purpose):
    user.otp = f'{secrets.randbelow(900000) + 100000:06d}'
    user.otp_expires_at = datetime.utcnow() + OTP_TTL
    user.otp_attempts = 0
    db.session.commit()
    sent = send_mail(user.email, f"Your {current_app.config['APP_NAME']} code",
                     f"Your {current_app.config['APP_NAME']} {purpose} code is {user.otp}.\n\nIt expires in 10 minutes. "
                     'If you did not ask for it, you can ignore this e-mail.')
    if not sent and current_app.config.get('SHOW_DEV_OTP'):
        session['dev_otp'] = user.otp  # development only: shown on the code page
    return sent


@bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('trips.index'))
    errors, form = {}, request.form
    if request.method == 'POST':
        username = form.get('username', '').strip()
        email = form.get('email', '').strip().lower()
        password = form.get('password', '')
        full_name = form.get('full_name', '').strip()
        account_type = form.get('account_type', 'traveller')
        if not USERNAME_RE.match(username):
            errors['username'] = 'Use 3–40 letters, numbers, dots, dashes or underscores.'
        if not EMAIL_RE.match(email):
            errors['email'] = 'Enter a valid e-mail address.'
        if len(password) < 8:
            errors['password'] = 'Use at least 8 characters.'
        if not errors and User.query.filter_by(username=username).first():
            errors['username'] = 'That username is taken.'
        if not errors and User.query.filter_by(email=email).first():
            errors['email'] = 'An account with this e-mail already exists. Sign in instead.'
        if not errors:
            user = User(username=username, email=email, full_name=full_name or username, role='traveller', is_verified=False)
            if account_type == 'operator':
                user.vendor_status = 'pending'
                user.business_name = form.get('business_name', '').strip()[:150] or None
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            sent = issue_code(user, 'verification')
            flash(f'We sent a code to {email}.' if sent else 'Your account is created. E-mail is not configured, so the code is shown on the next screen (development only).',
                  'success' if sent else 'warning')
            return redirect(url_for('auth.verify', email=email))
    return render_template('auth/register.html', errors=errors, form=form)


@bp.route('/verify/<email>', methods=['GET', 'POST'])
def verify(email):
    email = email.strip().lower()
    user = User.query.filter_by(email=email).first()
    error = None
    if request.method == 'POST':
        code = request.form.get('otp', '').strip()
        if not user or not user.otp or not user.otp_expires_at or user.otp_expires_at < datetime.utcnow():
            error = 'This code has expired. Request a new one.'
        elif user.otp_attempts >= MAX_OTP_ATTEMPTS:
            error = 'Too many attempts. Request a new code.'
        elif not secrets.compare_digest(code, user.otp):
            user.otp_attempts += 1
            db.session.commit()
            error = 'That code is not right. Check the e-mail and try again.'
        else:
            user.is_verified = True
            user.otp = None
            user.otp_expires_at = None
            db.session.commit()
            session.pop('dev_otp', None)
            login_user(user, remember=bool(session.pop('remember', False)))
            flash(f'Welcome, {user.display_name}.', 'success')
            return redirect(safe_next(session.pop('next', None)) or url_for('trips.index'))
    dev_code = session.get('dev_otp') if current_app.config.get('SHOW_DEV_OTP') and not mail_configured() else None
    return render_template('auth/verify.html', email=email, error=error, dev_code=dev_code)


@bp.route('/verify/<email>/resend', methods=['POST'])
def resend(email):
    user = User.query.filter_by(email=email.strip().lower()).first()
    if user:
        sent = issue_code(user, 'sign-in')
        flash('A new code is on its way.' if sent else 'E-mail is not configured. The new code is shown below (development only).',
              'success' if sent else 'warning')
    else:
        flash('A new code is on its way.', 'success')  # same answer either way, so addresses cannot be probed
    return redirect(url_for('auth.verify', email=email))


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('trips.index'))
    error = None
    if request.method == 'POST':
        identifier = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = User.query.filter((User.username == identifier) | (User.email == identifier.lower())).first()
        if user and user.check_password(password):
            if not user.is_active_account:
                error = 'This account has been suspended. Contact support.'
            else:
                session['next'] = safe_next(request.args.get('next') or request.form.get('next'))
                session['remember'] = bool(request.form.get('remember'))
                issue_code(user, 'sign-in')
                return redirect(url_for('auth.verify', email=user.email))
        else:
            error = 'That username or password is not right.'
    return render_template('auth/login.html', error=error, next=request.args.get('next', ''))


@bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    session.clear()
    flash('You are signed out.', 'info')
    return redirect(url_for('main.index'))


# Original URLs
bp.add_url_rule('/verify-otp/<email>', 'legacy_verify', lambda email: redirect(url_for('auth.verify', email=email)))
