"""Reviews with photos. Destination reviews are open to any signed-in traveller; stay and package reviews require
a paid booking and are shown as verified. Photos are stored privately and served through this blueprint."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, request, send_file, url_for
from flask_login import current_user, login_required

from ..extensions import db
from ..models import Booking, Destination, Package, Review, ReviewPhoto, Stay
from ..services.storage import MAX_PHOTO_BYTES, PHOTO_TYPES, UploadError, path_for, save_upload

bp = Blueprint('reviews', __name__, url_prefix='/reviews')
MAX_PHOTOS = 4


@bp.route('/new', methods=['POST'])
@login_required
def create():
    target = request.form.get('target')
    target_id = request.form.get('target_id', type=int) or 0
    rating = request.form.get('rating', type=int)
    comment = request.form.get('comment', '').strip()
    back = request.form.get('next', '')
    back = back if back.startswith('/') and not back.startswith('//') else url_for('main.index')
    review = Review(user_id=current_user.id)
    if target == 'destination':
        db.get_or_404(Destination, target_id)
        review.destination_id = target_id
    elif target in ('stay', 'package'):
        model = Stay if target == 'stay' else Package
        db.get_or_404(model, target_id)
        col = Booking.stay_id if target == 'stay' else Booking.package_id
        booking = (Booking.query.filter(col == target_id, Booking.user_id == current_user.id, Booking.payment_state == 'paid',
                                        Booking.status.in_(['Confirmed', 'Refunded', 'Cancelled', 'Refund requested', 'Refund processing']),
                                        Booking.travel_date <= date.today()).first())
        if not booking:
            flash('You can review this after a paid stay or trip with it.', 'warning')
            return redirect(back)
        if Review.query.filter_by(booking_id=booking.id).first():
            flash('You have already reviewed this booking.', 'info')
            return redirect(back)
        setattr(review, f'{target}_id', target_id)
        review.booking_id = booking.id
    else:
        abort(400)
    if rating not in range(1, 6) or len(comment) < 10:
        flash('Choose a rating and write at least a sentence (10+ characters).', 'danger')
        return redirect(back)
    review.rating, review.comment = rating, comment[:3000]
    files = [f for f in request.files.getlist('photos') if f and f.filename][:MAX_PHOTOS]
    stored = []
    try:
        for f in files:
            name, ctype, _, _ = save_upload(f, 'UPLOAD_DIR', PHOTO_TYPES, MAX_PHOTO_BYTES)
            stored.append(ReviewPhoto(stored_name=name, content_type=ctype))
    except UploadError as error:
        flash(f'Photo not accepted: {error}', 'danger')
        return redirect(back)
    review.photos = stored
    db.session.add(review)
    db.session.commit()
    flash('Thanks, your review is published.', 'success')
    return redirect(back)


@bp.route('/photos/<int:photo_id>')
def photo(photo_id):
    p = db.get_or_404(ReviewPhoto, photo_id)
    if p.review.is_hidden and not (current_user.is_authenticated and current_user.is_admin):
        abort(404)
    resp = send_file(path_for('UPLOAD_DIR', p.stored_name), mimetype=p.content_type, max_age=86400)
    resp.headers['Content-Security-Policy'] = "default-src 'none'"
    return resp


@bp.route('/<int:review_id>/report', methods=['POST'])
@login_required
def report(review_id):
    r = db.get_or_404(Review, review_id)
    r.report_count += 1
    db.session.commit()
    flash('Thanks. An administrator will look at this review.', 'success')
    back = request.form.get('next', '')
    return redirect(back if back.startswith('/') and not back.startswith('//') else url_for('main.index'))


@bp.route('/<int:review_id>/delete', methods=['POST'])
@login_required
def delete(review_id):
    r = Review.query.filter_by(id=review_id, user_id=current_user.id).first_or_404()
    from ..services.storage import delete_file
    for p in r.photos:
        delete_file('UPLOAD_DIR', p.stored_name)
    db.session.delete(r)
    db.session.commit()
    flash('Your review was deleted.', 'success')
    back = request.form.get('next', '')
    return redirect(back if back.startswith('/') and not back.startswith('//') else url_for('main.index'))
