"""Discovery: home, destinations, packages, policies, and redirects from the original URLs."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from ..extensions import db
from ..models import Destination, Favorite, Package, Review, Stay

bp = Blueprint('main', __name__)


def review_summary(**filters):
    q = db.session.query(func.count(Review.id), func.avg(Review.rating)).filter_by(is_hidden=False, **filters)
    count, avg = q.one()
    return count, (round(avg, 1) if avg else None)


@bp.route('/')
def index():
    featured = Destination.query.order_by(Destination.total_visits.desc(), Destination.name).limit(6).all()
    packages = Package.query.filter_by(status='published').order_by(Package.created_at.desc()).limit(3).all()
    from .. import destination_photo
    photographed = [d for d in Destination.query.order_by(Destination.total_visits.desc()).all()
                    if destination_photo(d)[2] != 'placeholder']
    return render_template('index.html', featured=featured, packages=packages, photographed=photographed,
                           destination_names=[d.name for d in Destination.query.order_by(Destination.name).all()])


@bp.route('/destinations')
def destinations():
    category = request.args.get('category', '').strip()
    sort = request.args.get('sort', 'popular')
    q = Destination.query
    if category:
        q = q.filter_by(category=category)
    order = {'name': Destination.name.asc(), 'popular': Destination.total_visits.desc()}.get(sort, Destination.total_visits.desc())
    places = q.order_by(order, Destination.name).all()
    categories = [c for (c,) in db.session.query(Destination.category).distinct().order_by(Destination.category) if c]
    return render_template('destinations.html', destinations=places, categories=categories, category=category, sort=sort)


@bp.route('/destination/<int:id>', methods=['GET', 'POST'])
def destination_detail(id):
    destination = db.get_or_404(Destination, id)
    if request.method == 'POST':
        # Saving a destination (the original page posted here with action=favorite)
        if not current_user.is_authenticated:
            flash('Sign in to save destinations.', 'info')
            return redirect(url_for('auth.login', next=request.path))
        return toggle_favorite(id)
    if not current_user.is_authenticated or request.headers.get('Purpose') != 'prefetch':
        destination.total_visits = (destination.total_visits or 0) + 1
        db.session.commit()
    is_saved = current_user.is_authenticated and Favorite.query.filter_by(user_id=current_user.id, destination_id=id).first() is not None
    reviews = Review.query.filter_by(destination_id=id, is_hidden=False).order_by(Review.created_at.desc()).limit(20).all()
    count, avg = review_summary(destination_id=id)
    places = destination.places.order_by('name').all()
    stays = Stay.query.filter_by(destination_id=id, is_active=True).limit(3).all()
    packages = Package.query.filter_by(destination_id=id, status='published').limit(3).all()
    from ..services.weather import WeatherUnavailable, fetch_forecast
    try:
        forecast = fetch_forecast(destination.latitude, destination.longitude)
        forecast_error = None
    except WeatherUnavailable as error:
        forecast, forecast_error = None, str(error)
    similar = Destination.query.filter(Destination.id != id, Destination.category == destination.category).limit(3).all()
    return render_template('destination_detail.html', destination=destination, is_saved=is_saved, reviews=reviews,
                           review_count=count, review_avg=avg, places=places, stays=stays, packages=packages,
                           forecast=forecast, forecast_error=forecast_error, similar=similar)


@bp.route('/destination/<int:id>/save', methods=['POST'])
@login_required
def toggle_favorite(id):
    db.get_or_404(Destination, id)
    existing = Favorite.query.filter_by(user_id=current_user.id, destination_id=id).first()
    if existing:
        db.session.delete(existing)
        message = 'Removed from your saved destinations.'
    else:
        db.session.add(Favorite(user_id=current_user.id, destination_id=id))
        message = 'Saved. Find it under Saved in your account menu.'
    db.session.commit()
    flash(message, 'success')
    return redirect(request.form.get('next') or url_for('main.destination_detail', id=id))


@bp.route('/packages')
def packages():
    dest_id = request.args.get('destination', type=int)
    q = Package.query.filter_by(status='published')
    if dest_id:
        q = q.filter_by(destination_id=dest_id)
    return render_template('packages.html', packages=q.order_by(Package.created_at.desc()).all(),
                           destinations=Destination.query.order_by(Destination.name).all(), dest_id=dest_id)


@bp.route('/packages/<int:id>')
def package_detail(id):
    package = db.get_or_404(Package, id)
    preview = current_user.is_authenticated and (current_user.id == package.vendor_id or current_user.is_admin)
    if package.status != 'published' and not preview:
        abort(404)
    reviews = Review.query.filter_by(package_id=id, is_hidden=False).order_by(Review.created_at.desc()).all()
    count, avg = review_summary(package_id=id)
    return render_template('package_detail.html', package=package, preview=preview and package.status != 'published',
                           reviews=reviews, review_count=count, review_avg=avg)


@bp.route('/policies')
def policies():
    return render_template('policies.html')


# ── Original URLs, kept working ──
LEGACY = {
    '/services': 'stays.index', '/hotels': 'stays.index', '/villas': 'stays.index', '/tours': 'main.packages',
    '/itinerary': 'trips.index', '/dashboard': 'trips.index', '/my-bookings': 'bookings.index',
    '/favorites': 'account.saved', '/search': 'places.search', '/blog': 'main.destinations', '/recommend': 'ai.new',
    '/profile': 'account.profile', '/notifications': 'account.notifications', '/admin': 'admin.dashboard',
    '/trains': 'transport.flights', '/buses': 'transport.flights', '/cabs': 'transport.flights',
}


def _legacy_view(target):
    def view(**_):
        args = request.args.to_dict()
        if target == 'stays.index' and request.path == '/villas':
            args['type'] = 'villa'
        if target == 'places.search' and 'q' in args:
            args = {'q': args['q']}
        return redirect(url_for(target, **args), code=301)
    return view


for _path, _target in LEGACY.items():
    bp.add_url_rule(_path, f'legacy_{_path.strip("/").replace("-", "_")}', _legacy_view(_target), methods=['GET', 'POST'])
bp.add_url_rule('/blog/<int:id>', 'legacy_blog_detail', _legacy_view('main.destinations'))
bp.add_url_rule('/payment/<int:booking_id>', 'legacy_payment',
                lambda booking_id: redirect(url_for('bookings.detail', booking_id=booking_id), code=301))
bp.add_url_rule('/booking/<int:booking_id>/invoice', 'legacy_invoice',
                lambda booking_id: redirect(url_for('bookings.invoice', booking_id=booking_id), code=301))
