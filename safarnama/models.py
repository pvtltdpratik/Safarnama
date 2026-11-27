"""Database models. Money added by this redesign is stored as integer paise (₹1 = 100 paise); never floats."""
from datetime import date, datetime, timedelta

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utcnow():
    return datetime.utcnow()


# ─────────────────────────── People ───────────────────────────

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(100))
    # traveller | vendor | admin   (legacy rows used 'user', upgraded to 'traveller' by schema.py)
    role = db.Column(db.String(20), default='traveller', nullable=False)
    is_verified = db.Column(db.Boolean, default=False, nullable=False)
    otp = db.Column(db.String(6), nullable=True)
    otp_expires_at = db.Column(db.DateTime, nullable=True)
    otp_attempts = db.Column(db.Integer, default=0, nullable=False)
    phone = db.Column(db.String(20))
    home_city = db.Column(db.String(100))
    travel_style = db.Column(db.String(30))  # relaxed | balanced | packed
    interests = db.Column(db.String(200))  # comma separated
    business_name = db.Column(db.String(150))
    vendor_status = db.Column(db.String(20))  # None | pending | approved | rejected
    is_active_account = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):  # Flask-Login refuses suspended accounts
        return bool(self.is_active_account)

    @property
    def display_name(self):
        return self.full_name or self.username

    @property
    def initials(self):
        parts = [p for p in (self.display_name or '?').split() if p]
        return ''.join(p[0] for p in parts[:2]).upper() or '?'

    @property
    def is_admin(self):
        return self.role == 'admin'

    @property
    def is_vendor(self):
        return self.role == 'vendor'


class Notification(db.Model):
    __tablename__ = 'notifications'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    message = db.Column(db.String(300), nullable=False)
    link = db.Column(db.String(300))
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)


# ─────────────────────────── Discovery ───────────────────────────

class Destination(db.Model):
    __tablename__ = 'destinations'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50))
    location = db.Column(db.String(150))
    price_per_day = db.Column(db.Float, default=0)  # legacy indicative daily cost in rupees
    best_season = db.Column(db.String(50))
    best_time_note = db.Column(db.String(300))
    image_url = db.Column(db.String(300))
    image_credit = db.Column(db.String(150))
    rating = db.Column(db.Float, default=None)  # legacy column; the UI shows real review averages only
    total_visits = db.Column(db.Integer, default=0)
    airport_iata = db.Column(db.String(3), nullable=True)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    is_sample = db.Column(db.Boolean, default=False, nullable=False)

    places = db.relationship('Place', backref='destination', lazy='dynamic', cascade='all, delete-orphan')


class Place(db.Model):
    __tablename__ = 'places'
    id = db.Column(db.Integer, primary_key=True)
    destination_id = db.Column(db.Integer, db.ForeignKey('destinations.id'), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(40), nullable=False)  # heritage | nature | beach | food | market | museum | spiritual | activity
    description = db.Column(db.Text)
    area = db.Column(db.String(150))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    image_url = db.Column(db.String(300))
    is_sample = db.Column(db.Boolean, default=False, nullable=False)


class Favorite(db.Model):
    """A saved destination."""
    __tablename__ = 'favorites'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    destination_id = db.Column(db.Integer, db.ForeignKey('destinations.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    __table_args__ = (db.UniqueConstraint('user_id', 'destination_id', name='uq_user_destination'),)


class SavedPlace(db.Model):
    __tablename__ = 'saved_places'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    place_id = db.Column(db.Integer, db.ForeignKey('places.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)
    place = db.relationship('Place')
    __table_args__ = (db.UniqueConstraint('user_id', 'place_id', name='uq_user_place'),)


# ─────────────────────────── Trips ───────────────────────────

class Trip(db.Model):
    __tablename__ = 'trips'
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    destination_id = db.Column(db.Integer, db.ForeignKey('destinations.id'))
    destination_name = db.Column(db.String(150), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    travellers = db.Column(db.Integer, default=1, nullable=False)
    traveller_type = db.Column(db.String(20))  # solo | couple | family | friends
    budget_paise = db.Column(db.Integer, default=0, nullable=False)
    notes = db.Column(db.Text)
    source = db.Column(db.String(20), default='manual', nullable=False)  # manual | ai
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    owner = db.relationship('User')
    destination = db.relationship('Destination')
    items = db.relationship('ItineraryItem', backref='trip', lazy='dynamic', cascade='all, delete-orphan')
    members = db.relationship('TripMember', backref='trip', lazy='dynamic', cascade='all, delete-orphan')

    @property
    def day_count(self):
        return (self.end_date - self.start_date).days + 1

    def day_date(self, index):
        return self.start_date + timedelta(days=index)

    @property
    def status_label(self):
        today = date.today()
        if self.end_date < today:
            return 'Completed'
        if self.start_date <= today:
            return 'Under way'
        return 'Upcoming'


class TripMember(db.Model):
    """Everyone with access to a trip, including the owner (role='owner')."""
    __tablename__ = 'trip_members'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    email = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(10), nullable=False, default='viewer')  # owner | editor | viewer
    status = db.Column(db.String(10), nullable=False, default='pending')  # pending | accepted | declined
    invite_token = db.Column(db.String(64), unique=True)
    invited_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=utcnow)
    responded_at = db.Column(db.DateTime)

    user = db.relationship('User', foreign_keys=[user_id])
    __table_args__ = (db.UniqueConstraint('trip_id', 'email', name='uq_trip_member_email'),)


class ItineraryItem(db.Model):
    __tablename__ = 'itinerary_items'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    day_index = db.Column(db.Integer, nullable=False)  # 0 = first day of the trip
    position = db.Column(db.Integer, nullable=False, default=0)
    title = db.Column(db.String(150), nullable=False)
    place_id = db.Column(db.Integer, db.ForeignKey('places.id'))
    start_time = db.Column(db.String(5))  # HH:MM, optional
    notes = db.Column(db.Text)
    est_cost_paise = db.Column(db.Integer, default=0, nullable=False)
    cost_status = db.Column(db.String(10), default='estimate', nullable=False)  # estimate | confirmed
    is_ai_suggestion = db.Column(db.Boolean, default=False, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    created_at = db.Column(db.DateTime, default=utcnow)

    place = db.relationship('Place')


class Proposal(db.Model):
    """A place or activity a member suggests for the group to vote on."""
    __tablename__ = 'proposals'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.String(500))
    place_id = db.Column(db.Integer, db.ForeignKey('places.id'))
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(10), default='open', nullable=False)  # open | added | dismissed
    created_at = db.Column(db.DateTime, default=utcnow)

    author = db.relationship('User')
    votes = db.relationship('Vote', backref='proposal', lazy='dynamic', cascade='all, delete-orphan')


class Vote(db.Model):
    __tablename__ = 'votes'
    id = db.Column(db.Integer, primary_key=True)
    proposal_id = db.Column(db.Integer, db.ForeignKey('proposals.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    value = db.Column(db.Integer, nullable=False)  # +1 or -1
    __table_args__ = (db.UniqueConstraint('proposal_id', 'user_id', name='uq_vote_once'),)


class Expense(db.Model):
    __tablename__ = 'expenses'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    description = db.Column(db.String(150), nullable=False)
    amount_paise = db.Column(db.Integer, nullable=False)
    currency = db.Column(db.String(3), default='INR', nullable=False)
    paid_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    spent_on = db.Column(db.Date, nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    payer = db.relationship('User', foreign_keys=[paid_by])
    shares = db.relationship('ExpenseShare', backref='expense', cascade='all, delete-orphan')


class ExpenseShare(db.Model):
    __tablename__ = 'expense_shares'
    id = db.Column(db.Integer, primary_key=True)
    expense_id = db.Column(db.Integer, db.ForeignKey('expenses.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    share_paise = db.Column(db.Integer, nullable=False)
    user = db.relationship('User')


class Settlement(db.Model):
    """A record that one member says they paid another back. It is not a money transfer."""
    __tablename__ = 'settlements'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    from_user = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    to_user = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    amount_paise = db.Column(db.Integer, nullable=False)
    note = db.Column(db.String(150))
    recorded_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)


class PackingItem(db.Model):
    __tablename__ = 'packing_items'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    category = db.Column(db.String(40), nullable=False, default='Essentials')
    label = db.Column(db.String(120), nullable=False)
    is_packed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)


class TripDocument(db.Model):
    """A private file. Only the person who uploaded it can list, open or delete it."""
    __tablename__ = 'trip_documents'
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    label = db.Column(db.String(120), nullable=False)
    kind = db.Column(db.String(20), nullable=False, default='other')  # ticket | id | booking | insurance | other
    original_name = db.Column(db.String(200), nullable=False)
    stored_name = db.Column(db.String(80), nullable=False, unique=True)
    content_type = db.Column(db.String(60), nullable=False)
    size_bytes = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)


class ItineraryDraft(db.Model):
    """An AI-generated itinerary waiting for the traveller to review, edit and accept."""
    __tablename__ = 'itinerary_drafts'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    request_json = db.Column(db.Text, nullable=False)
    result_json = db.Column(db.Text)
    status = db.Column(db.String(12), default='draft', nullable=False)  # draft | accepted | failed
    error = db.Column(db.String(300))
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'))
    model = db.Column(db.String(60))
    created_at = db.Column(db.DateTime, default=utcnow)


# ─────────────────────────── Stays, packages, bookings ───────────────────────────

class Stay(db.Model):
    __tablename__ = 'stays'
    id = db.Column(db.Integer, primary_key=True)
    vendor_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    destination_id = db.Column(db.Integer, db.ForeignKey('destinations.id'), index=True)
    name = db.Column(db.String(150), nullable=False)
    property_type = db.Column(db.String(20), nullable=False)  # hotel | villa | homestay | resort
    area = db.Column(db.String(150))
    description = db.Column(db.Text)
    facilities = db.Column(db.String(300))  # comma separated
    cancellation_policy = db.Column(db.String(20), nullable=False, default='free_48h')
    image_url = db.Column(db.String(300))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    is_sample = db.Column(db.Boolean, default=False, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    destination = db.relationship('Destination')
    rooms = db.relationship('RoomOption', backref='stay', cascade='all, delete-orphan', order_by='RoomOption.price_paise')

    @property
    def facility_list(self):
        return [f.strip() for f in (self.facilities or '').split(',') if f.strip()]


class RoomOption(db.Model):
    __tablename__ = 'room_options'
    id = db.Column(db.Integer, primary_key=True)
    stay_id = db.Column(db.Integer, db.ForeignKey('stays.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=2)
    price_paise = db.Column(db.Integer, nullable=False)  # per night, before tax
    tax_rate_bp = db.Column(db.Integer, nullable=False, default=1200)  # basis points: 1200 = 12 %


class Package(db.Model):
    __tablename__ = 'packages'
    id = db.Column(db.Integer, primary_key=True)
    vendor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    destination_id = db.Column(db.Integer, db.ForeignKey('destinations.id'))
    title = db.Column(db.String(150), nullable=False)
    summary = db.Column(db.String(300))
    description = db.Column(db.Text)
    itinerary_text = db.Column(db.Text)
    inclusions = db.Column(db.Text)
    exclusions = db.Column(db.Text)
    duration_days = db.Column(db.Integer, nullable=False, default=1)
    price_paise = db.Column(db.Integer, nullable=False, default=0)  # per person, before tax
    tax_rate_bp = db.Column(db.Integer, nullable=False, default=500)
    capacity = db.Column(db.Integer)  # seats per departure, optional
    cancellation_policy = db.Column(db.String(20), nullable=False, default='partial')
    image_url = db.Column(db.String(300))
    status = db.Column(db.String(12), nullable=False, default='draft')  # draft | submitted | published | paused | rejected
    review_note = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)

    vendor = db.relationship('User')
    destination = db.relationship('Destination')


class Service(db.Model):
    """Legacy catalogue row (hotel / transport / flight). Kept so existing bookings still resolve."""
    __tablename__ = 'services'
    id = db.Column(db.Integer, primary_key=True)
    service_type = db.Column(db.String(30), nullable=False)
    name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(150))
    details = db.Column(db.String(250))
    price = db.Column(db.Float, default=0)


class Booking(db.Model):
    __tablename__ = 'bookings'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=True)
    service_name = db.Column(db.String(150), nullable=False)
    service_type = db.Column(db.String(30), nullable=False)  # stay | package | flight | legacy kinds
    travel_date = db.Column(db.Date, nullable=False)
    guests = db.Column(db.Integer, default=1)
    # Pending | Confirmed | Cancelled | Refund requested | Refund processing | Refunded | Payment failed
    status = db.Column(db.String(30), default='Pending')
    payment_order_id = db.Column(db.String(100), nullable=True)
    payment_id = db.Column(db.String(100), nullable=True)
    payment_signature = db.Column(db.String(200), nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)
    outbound_flight = db.Column(db.String(200), nullable=True)
    return_flight = db.Column(db.String(200), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)

    stay_id = db.Column(db.Integer, db.ForeignKey('stays.id'))
    room_id = db.Column(db.Integer, db.ForeignKey('room_options.id'))
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'))
    trip_id = db.Column(db.Integer, db.ForeignKey('trips.id'))
    check_out = db.Column(db.Date)
    units = db.Column(db.Integer, default=1)  # nights for stays, people for packages
    base_paise = db.Column(db.Integer, default=0)
    tax_paise = db.Column(db.Integer, default=0)
    discount_paise = db.Column(db.Integer, default=0)
    total_paise = db.Column(db.Integer, default=0)
    cancellation_policy = db.Column(db.String(20))
    payment_state = db.Column(db.String(20), default='unpaid')  # unpaid | order_created | paid | failed
    refund_id = db.Column(db.String(100))
    refund_paise = db.Column(db.Integer, default=0)
    cancelled_at = db.Column(db.DateTime)
    is_sample = db.Column(db.Boolean, default=False, nullable=False)

    user = db.relationship('User')
    stay = db.relationship('Stay')
    room = db.relationship('RoomOption')
    package = db.relationship('Package')

    @property
    def kind_is_stay(self):
        return self.service_type == 'stay'

    @property
    def is_payable(self):
        return self.status == 'Pending' and (self.total_paise or 0) >= 100


class PaymentEvent(db.Model):
    """Audit trail of what the payment provider told us. Holds references only, never card data."""
    __tablename__ = 'payment_events'
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'), index=True)
    provider_event_id = db.Column(db.String(100), unique=True)
    event_type = db.Column(db.String(60), nullable=False)
    detail = db.Column(db.String(300))
    created_at = db.Column(db.DateTime, default=utcnow)


class FlightInventory(db.Model):
    __tablename__ = 'flight_inventory'
    id = db.Column(db.Integer, primary_key=True)
    flight_number = db.Column(db.String(30), nullable=False)
    date = db.Column(db.Date, nullable=False)
    price = db.Column(db.Float, nullable=False, default=0)
    total_seats = db.Column(db.Integer, nullable=False, default=60)
    seats_booked = db.Column(db.Integer, nullable=False, default=0)
    __table_args__ = (db.UniqueConstraint('flight_number', 'date', name='uq_flight_inventory_number_date'),)


# ─────────────────────────── Reviews ───────────────────────────

class Review(db.Model):
    __tablename__ = 'reviews'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    destination_id = db.Column(db.Integer, db.ForeignKey('destinations.id'), nullable=True)
    stay_id = db.Column(db.Integer, db.ForeignKey('stays.id'))
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'))
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'))  # set = verified stay/package review
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False)
    is_hidden = db.Column(db.Boolean, default=False, nullable=False)
    report_count = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    author = db.relationship('User')
    photos = db.relationship('ReviewPhoto', backref='review', cascade='all, delete-orphan')


class ReviewPhoto(db.Model):
    __tablename__ = 'review_photos'
    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey('reviews.id'), nullable=False)
    stored_name = db.Column(db.String(80), nullable=False, unique=True)
    content_type = db.Column(db.String(40), nullable=False)
