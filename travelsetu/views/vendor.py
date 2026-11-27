"""Tour operator dashboard: apply, manage packages (draft → submitted → published / rejected, paused), see bookings.

Operators only ever see their own packages and the bookings made on them.
"""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..models import Booking, Destination, Package, User
from ..money import to_paise
from ..security import vendor_required
from ..services.notify import notify

bp = Blueprint('vendor', __name__, url_prefix='/operator')
POLICIES = ('free_48h', 'partial', 'non_refundable')
# What the operator may do from each status. Publishing itself is an admin decision.
ACTIONS = {
    'draft': {'submit'}, 'rejected': {'submit'}, 'submitted': {'withdraw'},
    'published': {'pause'}, 'paused': {'resume'},
}


@bp.route('/apply', methods=['GET', 'POST'])
def apply():
    if not current_user.is_authenticated:
        if request.method == 'POST':
            return redirect(url_for('auth.login', next=request.path))
        return render_template('vendor/apply.html')
    if current_user.is_vendor:
        return redirect(url_for('vendor.dashboard'))
    if request.method == 'POST':
        name = request.form.get('business_name', '').strip()[:150]
        if not name:
            flash('Enter your business name.', 'danger')
        else:
            current_user.business_name = name
            current_user.vendor_status = 'pending'
            for admin in User.query.filter_by(role='admin'):
                notify(admin.id, f'{name} applied to list packages.', url_for('admin.users'))
            db.session.commit()
            flash('Application sent. An administrator will review it.', 'success')
        return redirect(url_for('vendor.apply'))
    return render_template('vendor/apply.html')


def own_package(package_id):
    package = Package.query.filter_by(id=package_id, vendor_id=current_user.id).first()
    if not package:
        abort(404)
    return package


@bp.route('/')
@vendor_required
def dashboard():
    packages = Package.query.filter_by(vendor_id=current_user.id).order_by(Package.updated_at.desc()).all()
    ids = [p.id for p in packages] or [0]
    paid = db.session.query(func.count(Booking.id), func.coalesce(func.sum(Booking.total_paise), 0)) \
        .filter(Booking.package_id.in_(ids), Booking.payment_state == 'paid', Booking.status.in_(['Confirmed'])).one()
    pending = Booking.query.filter(Booking.package_id.in_(ids), Booking.status == 'Pending').count()
    by_status = {}
    for p in packages:
        by_status[p.status] = by_status.get(p.status, 0) + 1
    return render_template('vendor/dashboard.html', packages=packages, confirmed_count=paid[0], confirmed_total=paid[1],
                           pending=pending, by_status=by_status, actions=ACTIONS)


def _parse(form):
    errors, v = {}, {}
    v['title'] = form.get('title', '').strip()[:150]
    if len(v['title']) < 5:
        errors['title'] = 'Give the package a descriptive title (5+ characters).'
    dest = db.session.get(Destination, form.get('destination_id', type=int) or 0)
    v['destination_id'] = dest.id if dest else None
    for f, n in (('summary', 300), ('description', 5000), ('itinerary_text', 8000), ('inclusions', 2000), ('exclusions', 2000)):
        v[f] = form.get(f, '').strip()[:n] or None
    if not v['summary']:
        errors['summary'] = 'Add a one-line summary.'
    days = form.get('duration_days', type=int)
    if not days or not 1 <= days <= 30:
        errors['duration_days'] = 'Duration must be 1–30 days.'
    v['duration_days'] = days or 1
    price = to_paise(form.get('price', ''))
    if not price or price < 100:
        errors['price'] = 'Enter the price per person in rupees.'
    v['price_paise'] = price or 0
    cap = form.get('capacity', type=int)
    if form.get('capacity') and (not cap or not 1 <= cap <= 500):
        errors['capacity'] = 'Capacity must be between 1 and 500.'
    v['capacity'] = cap or None
    v['cancellation_policy'] = form.get('cancellation_policy') if form.get('cancellation_policy') in POLICIES else 'partial'
    image = form.get('image_url', '').strip()[:300]
    if image and not image.startswith('https://'):
        errors['image_url'] = 'Use an https:// image link.'
    v['image_url'] = image or None
    return v, errors


@bp.route('/packages/new', methods=['GET', 'POST'])
@vendor_required
def package_new():
    return _package_form(None)


@bp.route('/packages/<int:package_id>/edit', methods=['GET', 'POST'])
@vendor_required
def package_edit(package_id):
    return _package_form(own_package(package_id))


def _package_form(package):
    errors, form = {}, request.form
    if request.method == 'POST':
        values, errors = _parse(form)
        if not errors:
            if package is None:
                package = Package(vendor_id=current_user.id, status='draft')
                db.session.add(package)
            for k, v in values.items():
                setattr(package, k, v)
            if package.status == 'published':
                package.status = 'submitted'  # edits to a live package go back through review
                flash('Changes saved. The package goes back to review before it is shown again.', 'info')
            else:
                flash('Package saved as a draft.' if package.status == 'draft' else 'Package saved.', 'success')
            db.session.commit()
            return redirect(url_for('vendor.dashboard'))
    elif package:
        form = {c: getattr(package, c) or '' for c in ('title', 'summary', 'description', 'itinerary_text', 'inclusions',
                                                       'exclusions', 'duration_days', 'capacity', 'cancellation_policy', 'image_url')}
        form['destination_id'] = package.destination_id or ''
        form['price'] = f'{package.price_paise / 100:.0f}'
    return render_template('vendor/package_form.html', package=package, errors=errors, form=form,
                           destinations=Destination.query.order_by(Destination.name).all())


@bp.route('/packages/<int:package_id>/status', methods=['POST'])
@vendor_required
def package_status(package_id):
    package = own_package(package_id)
    action = request.form.get('action')
    if action not in ACTIONS.get(package.status, set()):
        flash('That change is not possible for this package right now.', 'warning')
        return redirect(url_for('vendor.dashboard'))
    package.status = {'submit': 'submitted', 'withdraw': 'draft', 'pause': 'paused', 'resume': 'submitted'}[action]
    if action in ('submit', 'resume'):
        for admin in User.query.filter_by(role='admin'):
            notify(admin.id, f'“{package.title}” is waiting for review.', url_for('admin.packages'))
    db.session.commit()
    flash({'submit': 'Sent for review.', 'withdraw': 'Moved back to draft.', 'pause': 'Paused: it is hidden from travellers.',
           'resume': 'Sent for review before it goes live again.'}[action], 'success')
    return redirect(url_for('vendor.dashboard'))


@bp.route('/bookings')
@vendor_required
def bookings():
    rows = (Booking.query.join(Package, Package.id == Booking.package_id).filter(Package.vendor_id == current_user.id)
            .order_by(Booking.travel_date).all())
    return render_template('vendor/bookings.html', bookings=rows)
