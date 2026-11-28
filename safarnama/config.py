"""Configuration read from the environment (.env in development). See .env.example for every variable."""
import os
import secrets


def _bool(name, default=False):
    value = os.getenv(name)
    if value is None or value.strip() == '':
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


class Config:
    ENV_NAME = (os.getenv('APP_ENV') or 'development').lower()
    # Product name shown everywhere (pages, e-mails, invoices, payment window, AI prompt).
    APP_NAME = (os.getenv('APP_NAME') or 'Safarnama').strip()
    # Ending of the name drawn in italic in the wordmark, e.g. APP_NAME=Safarnama + APP_NAME_ACCENT=nama -> Safar*nama*.
    # Empty = a two-word name italicises its last word; a one-word name is drawn plain.
    APP_NAME_ACCENT = os.getenv('APP_NAME_ACCENT') if os.getenv('APP_NAME') else (os.getenv('APP_NAME_ACCENT') or 'nama')
    # Show "Sample data" labels and notices on development sample content. Off = sample data looks like normal data.
    SHOW_SAMPLE_LABELS = _bool('SHOW_SAMPLE_LABELS', True)
    SECRET_KEY = os.getenv('SECRET_KEY') or None
    SQLALCHEMY_DATABASE_URI = (os.getenv('DATABASE_URL') or 'sqlite:///safarnama.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 12 * 1024 * 1024  # largest request body (document uploads)

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = _bool('SESSION_COOKIE_SECURE', ENV_NAME == 'production')
    REMEMBER_COOKIE_DURATION = 60 * 60 * 24 * 14

    # Mail (one-time sign-in codes, trip invitations, booking emails)
    MAIL_SERVER = (os.getenv('MAIL_SERVER') or 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', '587') or 587)
    MAIL_USE_TLS = _bool('MAIL_USE_TLS', True)
    MAIL_USE_SSL = _bool('MAIL_USE_SSL', False)
    MAIL_USERNAME = os.getenv('MAIL_USERNAME')
    MAIL_PASSWORD = (os.getenv('MAIL_PASSWORD') or '').replace(' ', '')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER') or os.getenv('MAIL_USERNAME')

    # Payments (Razorpay)
    RAZORPAY_KEY_ID = os.getenv('RAZORPAY_KEY_ID')
    RAZORPAY_KEY_SECRET = os.getenv('RAZORPAY_KEY_SECRET')
    RAZORPAY_WEBHOOK_SECRET = os.getenv('RAZORPAY_WEBHOOK_SECRET')
    RAZORPAY_ALLOW_LIVE = _bool('RAZORPAY_ALLOW_LIVE', False)

    # Maps: Mapbox raster tiles through Leaflet. No token = list view only.
    MAPBOX_TOKEN = os.getenv('MAPBOX_TOKEN')

    # AI itinerary drafts (Google Gemini API, free tier available). No key = the AI planner shows as unavailable.
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
    AI_MODEL = (os.getenv('AI_MODEL') or 'gemini-flash-latest')
    AI_DAILY_LIMIT = int(os.getenv('AI_DAILY_LIMIT', '20') or 20)

    # Weather (Open-Meteo, no key needed). Set WEATHER_ENABLED=false to switch it off.
    WEATHER_ENABLED = _bool('WEATHER_ENABLED', True)
    WEATHER_CACHE_MINUTES = int(os.getenv('WEATHER_CACHE_MINUTES', '60') or 60)

    # Private document vault and review photos (stored on local disk, outside /static)
    VAULT_DIR = os.getenv('VAULT_DIR')  # default: <instance>/vault
    UPLOAD_DIR = os.getenv('UPLOAD_DIR')  # default: <instance>/uploads

    # Development sample data (stays, places). Never loaded when APP_ENV=production.
    LOAD_SAMPLE_DATA = _bool('LOAD_SAMPLE_DATA', ENV_NAME != 'production')

    # Show one-time codes on screen when e-mail is not configured. Development only.
    SHOW_DEV_OTP = _bool('SHOW_DEV_OTP', ENV_NAME == 'development')

    TESTING = False
    WTF_CSRF_ENABLED = True


def finalise(config):
    """Fills derived values and refuses to start production with unsafe settings."""
    if config['ENV_NAME'] == 'production':
        problems = []
        if not config.get('SECRET_KEY') or len(config['SECRET_KEY']) < 32:
            problems.append('SECRET_KEY must be set to 32+ random characters')
        if config.get('SHOW_DEV_OTP'):
            problems.append('SHOW_DEV_OTP must be false')
        if config.get('LOAD_SAMPLE_DATA'):
            problems.append('LOAD_SAMPLE_DATA must be false')
        if problems:
            raise RuntimeError('Unsafe production configuration: ' + '; '.join(problems))
    if not config.get('SECRET_KEY'):
        # Development only: a random key per process means sessions do not survive a restart, which is fine locally.
        config['SECRET_KEY'] = secrets.token_hex(32)
