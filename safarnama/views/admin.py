"""Administration: analytics from real data, users and operators, package review, bookings and refunds,
destinations, and review moderation. Every route requires the admin role (checked on the server)."""
from datetime import date, datetime, timedelta

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func

from ..extensions import db
from ..models import Booking, Destination, Package, Review, Stay, Trip, User
from ..security import admin_required
from ..services import payments as pay
from ..services.notify import notify

bp = Blueprint('admin', __name__, url_prefix='/admin')


def _range():
    preset = request.args.get('range', '30')
    today = date.today()
    try:
        start = date.fromisoformat(request.args['from']) if request.args.get('from') else None
        end = date.fromisoformat(request.args['to']) if request.args.get('to') else None
    except ValueError:
        start = end = None
    if not (start and end and start <= end):
        days = {'7': 7, '30': 30, '90': 90, '365': 365}.get(preset, 30)
        end, start = today, today - timedelta(days=days - 1)
        preset = str(days)
    else:
        preset = 'custom'
    return start, end, preset


@bp.route('/')
@admin_required
def dashboard():
    start, end, preset = _range()
    lo, hi = datetime.combine(start, datetime.min.time()), datetime.combine(end + timedelta(days=1), datetime.min.time())
    in_range = lambda col: (col >= lo) & (col < hi)
    paid = Booking.query.filter(Booking.paid_at.isnot(None), in_range(Booking.paid_at))
    metrics = {
        'new_users': User.query.filter(in_range(User.created_at)).count(),
        'total_users': User.query.count(),
        'trips_created': Trip.query.filter(in_range(Trip.created_at)).count(),
        'bookings_created': Booking.query.filter(in_range(Booking.created_at)).count(),
        'paid_bookings': paid.count(),
        'revenue': db.session.query(func.coalesce(func.sum(Booking.total_paise), 0)).filter(Booking.paid_at.isnot(None), in_range(Booking.paid_at)).scalar(),
        'cancelled': Booking.query.filter(Booking.cancelled_at.isnot(None), in_range(Booking.cancelled_at)).count(),
        'refund_queue': Booking.query.filter_by(status='Refund requested').count(),
        'refunded_value': db.session.query(func.coalesce(func.sum(Booking.refund_paise), 0)).filter(Booking.status == 'Refunded', in_range(Booking.cancelled_at)).scalar(),
        'reviews': Review.query.filter(in_range(Review.created_at)).count(),
        'published_packages': Package.query.filter_by(status='published').count(),
        'awaiting_review': Package.query.filter_by(status='submitted').count(),
        'sample_paid': paid.filter(Booking.is_sample.is_(True)).count(),
    }
    # Bookings created per day (or per week for long ranges)
    span = (end - start).days + 1
    bucket = 7 if span > 62 else 1
    created = [b.created_at.date() for b in Booking.query.filter(in_range(Booking.created_at)).with_entities(Booking.created_at)]
    series = []
    d = start
    while d <= end:
        e = min(d + timedelta(days=bucket - 1), end)
        series.append({'label': d.strftime('%d %b'), 'value': sum(1 for c in created if d <= c <= e)})
        d = e + timedelta(days=1)
    peak = max([s['value'] for s in series] or [0])
    top_dest = (db.session.query(Trip.destination_name, func.count(Trip.id)).filter(in_range(Trip.created_at))
                .group_by(Trip.destination_name).order_by(func.count(Trip.id).desc()).limit(5).all())
    return render_template('admin/dashboard.html', m=metrics, series=series, peak=peak, bucket=bucket, start=start, end=end,
                           preset=preset, top_dest=top_dest)


@bp.route('/users', methods=['GET', 'POST'])
@admin_required
def users():
    if request.method == 'POST':
        user = db.get_or_404(User, request.form.get('user_id', type=int))
        action = request.form.get('action')
        if user.id == current_user.id and action in ('suspend', 'demote'):
            flash('You cannot change your own account here.', 'warning')
        elif action == 'approve_vendor' and user.vendor_status == 'pending':
            user.role, user.vendor_status = 'vendor', 'approved'
            notify(user.id, 'Your operator account is approved. You can now create packages.', url_for('vendor.dashboard'))
            flash(f'{user.username} can now list packages.', 'success')
        elif action == 'reject_vendor' and user.vendor_status == 'pending':
            user.vendor_status = 'rejected'
            notify(user.id, 'Your operator application was not approved.')
            flash('Application rejected.', 'info')
        elif action == 'suspend':
            user.is_active_account = False
            flash(f'{user.username} is suspended.', 'success')
        elif action == 'reactivate':
            user.is_active_account = True
            flash(f'{user.username} is active again.', 'success')
        db.session.commit()
        return redirect(url_for('admin.users', q=request.args.get('q', '')))
    term = request.args.get('q', '').strip()
    q = User.query
    if term:
        q = q.filter(User.username.ilike(f'%{term}%') | User.email.ilike(f'%{term}%') | User.full_name.ilike(f'%{term}%'))
    applicants = User.query.filter_by(vendor_status='pending').all()
    return render_template('admin/users.html', users=q.order_by(User.created_at.desc()).limit(200).all(), term=term, applicants=applicants)


@bp.route('/packages', methods=['GET', 'POST'])
@admin_required
def packages():
    if request.method == 'POST':
        package = db.get_or_404(Package, request.form.get('package_id', type=int))
        action = request.form.get('action')
        if package.status == 'submitted' and action in ('publish', 'reject'):
            package.status = 'published' if action == 'publish' else 'rejected'
            package.review_note = request.form.get('note', '').strip()[:300] or None
            notify(package.vendor_id, f'“{package.title}” was {"published" if action == "publish" else "not approved"}.'
                   + (f' Note: {package.review_note}' if package.review_note else ''), url_for('vendor.dashboard'))
            db.session.commit()
            flash('Package published.' if action == 'publish' else 'Package rejected and the operator was told why.', 'success')
        elif package.status == 'published' and action == 'unpublish':
            package.status = 'paused'
            db.session.commit()
            flash('Package hidden from travellers.', 'success')
        return redirect(url_for('admin.packages'))
    status = request.args.get('status', 'submitted')
    q = Package.query
    if status != 'all':
        q = q.filter_by(status=status)
    return render_template('admin/packages.html', packages=q.order_by(Package.updated_at.desc()).all(), status=status)


@bp.route('/bookings', methods=['GET', 'POST'])
@admin_required
def bookings():
    if request.method == 'POST':
        booking = db.get_or_404(Booking, request.form.get('booking_id', type=int))
        action = request.form.get('action')
        try:
            if action == 'refund':
                pay.start_refund(booking)
                pay.record_event(booking, 'refund.requested_by_admin', booking.refund_id)
                notify(booking.user_id, f'Your refund for booking #{booking.id} is being processed.', url_for('bookings.detail', booking_id=booking.id))
                flash('Refund sent to the payment provider.', 'success')
            elif action == 'sync':
                status = pay.sync_refund(booking)
                flash(f'Status from the payment provider: {status}.', 'info')
            elif action == 'decline_refund':
                pay.set_status(booking, pay.CONFIRMED)
                booking.refund_paise = 0
                booking.cancelled_at = None
                notify(booking.user_id, f'Your cancellation request for booking #{booking.id} was declined; the booking stays confirmed.',
                       url_for('bookings.detail', booking_id=booking.id))
                flash('Refund request declined. The booking stays confirmed.', 'info')
            db.session.commit()
        except pay.PaymentError as error:
            db.session.rollback()
            flash(str(error), 'danger')
        return redirect(url_for('admin.bookings', status=request.args.get('status', '')))
    status = request.args.get('status', '')
    q = Booking.query
    if status:
        q = q.filter_by(status=status)
    return render_template('admin/bookings.html', bookings=q.order_by(Booking.created_at.desc()).limit(300).all(), status=status,
                           statuses=['Pending', 'Confirmed', 'Refund requested', 'Refund processing', 'Refunded', 'Cancelled'],
                           gateway=pay.gateway_mode())


@bp.route('/destinations', methods=['GET', 'POST'])
@admin_required
def destinations():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'delete':
            d = db.get_or_404(Destination, request.form.get('id', type=int))
            if Trip.query.filter_by(destination_id=d.id).first() or Stay.query.filter_by(destination_id=d.id).first():
                flash('This destination has trips or stays linked to it and cannot be deleted.', 'warning')
            else:
                db.session.delete(d)
                db.session.commit()
                flash('Destination deleted.', 'success')
        else:
            d = db.session.get(Destination, request.form.get('id', type=int) or 0) if action == 'update' else Destination()
            name = request.form.get('name', '').strip()[:150]
            image = request.form.get('image_url', '').strip()[:300]
            lat, lng = request.form.get('latitude', type=float), request.form.get('longitude', type=float)
            if not d or not name:
                flash('Enter a name.', 'danger')
            elif image and not image.startswith('https://'):
                flash('Image links must start with https://.', 'danger')
            elif (lat is not None and not -90 <= lat <= 90) or (lng is not None and not -180 <= lng <= 180):
                flash('Latitude must be −90 to 90 and longitude −180 to 180.', 'danger')
            else:
                d.name = name
                for f, n in (('location', 150), ('category', 50), ('description', 3000), ('best_season', 50), ('best_time_note', 300), ('image_credit', 150)):
                    setattr(d, f, request.form.get(f, '').strip()[:n] or None)
                d.image_url = image or None
                d.latitude, d.longitude = lat, lng
                iata = request.form.get('airport_iata', '').strip().upper()
                d.airport_iata = iata if len(iata) == 3 and iata.isalpha() else None
                db.session.add(d)
                db.session.commit()
                flash('Destination saved.', 'success')
        return redirect(url_for('admin.destinations'))
    edit = db.session.get(Destination, request.args.get('edit', type=int) or 0)
    return render_template('admin/destinations.html', destinations=Destination.query.order_by(Destination.name).all(), edit=edit)


@bp.route('/reviews', methods=['GET', 'POST'])
@admin_required
def reviews():
    if request.method == 'POST':
        r = db.get_or_404(Review, request.form.get('review_id', type=int))
        r.is_hidden = request.form.get('action') == 'hide'
        if not r.is_hidden:
            r.report_count = 0
        db.session.commit()
        flash('Review hidden.' if r.is_hidden else 'Review restored.', 'success')
        return redirect(url_for('admin.reviews'))
    rows = Review.query.order_by(Review.report_count.desc(), Review.created_at.desc()).limit(200).all()
    return render_template('admin/reviews.html', reviews=rows)
