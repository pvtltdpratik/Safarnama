"""Daily forecasts from Open-Meteo (https://open-meteo.com, free, no key). Cached in memory; failures are reported, not hidden."""
import logging
import time
from datetime import date

import requests
from flask import current_app

log = logging.getLogger(__name__)
_cache = {}
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
FORECAST_DAYS = 16

# WMO weather interpretation codes -> (label, icon name in our sprite, is_wet)
WMO = {
    0: ('Clear', 'sun', False), 1: ('Mainly clear', 'sun', False), 2: ('Partly cloudy', 'cloud-sun', False),
    3: ('Overcast', 'cloud', False), 45: ('Fog', 'cloud-fog', False), 48: ('Rime fog', 'cloud-fog', False),
    51: ('Light drizzle', 'cloud-drizzle', True), 53: ('Drizzle', 'cloud-drizzle', True), 55: ('Heavy drizzle', 'cloud-drizzle', True),
    56: ('Freezing drizzle', 'cloud-drizzle', True), 57: ('Freezing drizzle', 'cloud-drizzle', True),
    61: ('Light rain', 'cloud-rain', True), 63: ('Rain', 'cloud-rain', True), 65: ('Heavy rain', 'cloud-rain', True),
    66: ('Freezing rain', 'cloud-rain', True), 67: ('Freezing rain', 'cloud-rain', True),
    71: ('Light snow', 'cloud-snow', True), 73: ('Snow', 'cloud-snow', True), 75: ('Heavy snow', 'cloud-snow', True), 77: ('Snow grains', 'cloud-snow', True),
    80: ('Rain showers', 'cloud-rain', True), 81: ('Rain showers', 'cloud-rain', True), 82: ('Violent showers', 'cloud-rain', True),
    85: ('Snow showers', 'cloud-snow', True), 86: ('Snow showers', 'cloud-snow', True),
    95: ('Thunderstorm', 'cloud-lightning', True), 96: ('Thunderstorm, hail', 'cloud-lightning', True), 99: ('Thunderstorm, hail', 'cloud-lightning', True),
}


class WeatherUnavailable(Exception):
    pass


def fetch_forecast(lat, lng):
    """Returns {'days': [...], 'fetched_at': epoch, 'source': 'Open-Meteo', 'stale': bool}."""
    if not current_app.config.get('WEATHER_ENABLED'):
        raise WeatherUnavailable('Weather is switched off on this server.')
    if lat is None or lng is None:
        raise WeatherUnavailable('This destination has no map location yet, so no forecast can be shown.')
    key = (round(lat, 2), round(lng, 2))
    ttl = current_app.config.get('WEATHER_CACHE_MINUTES', 60) * 60
    cached = _cache.get(key)
    if cached and time.time() - cached['fetched_at'] < ttl:
        return {**cached, 'stale': False}
    try:
        resp = requests.get(FORECAST_URL, timeout=8, params={
            'latitude': lat, 'longitude': lng, 'timezone': 'auto', 'forecast_days': FORECAST_DAYS,
            'daily': 'weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max',
        })
        resp.raise_for_status()
        daily = resp.json()['daily']
        days = []
        for i, day in enumerate(daily['time']):
            code = daily['weather_code'][i]
            label, icon, wet = WMO.get(code, ('Unknown', 'cloud', False))
            days.append({
                'date': date.fromisoformat(day), 'label': label, 'icon': icon, 'wet': wet,
                'max': daily['temperature_2m_max'][i], 'min': daily['temperature_2m_min'][i],
                'rain_chance': (daily.get('precipitation_probability_max') or [None] * len(daily['time']))[i],
            })
        result = {'days': days, 'fetched_at': time.time(), 'source': 'Open-Meteo'}
        _cache[key] = result
        return {**result, 'stale': False}
    except (requests.RequestException, KeyError, ValueError, TypeError) as error:
        log.warning('Forecast request failed: %s', error)
        if cached:
            return {**cached, 'stale': True}
        raise WeatherUnavailable('The forecast service did not respond. Try again later.')


def trip_weather(trip):
    """Forecast for a trip's destination, with flags for days inside the trip. Never raises."""
    dest = trip.destination
    try:
        fc = fetch_forecast(getattr(dest, 'latitude', None), getattr(dest, 'longitude', None))
    except WeatherUnavailable as error:
        return {'error': str(error)}
    days = [{**d, 'in_trip': trip.start_date <= d['date'] <= trip.end_date} for d in fc['days']]
    last = days[-1]['date'] if days else None
    return {
        'days': days, 'source': fc['source'], 'fetched_at': fc['fetched_at'], 'stale': fc['stale'],
        'covers_trip': any(d['in_trip'] for d in days),
        'available_from': None if not last or trip.start_date <= last else trip.start_date.toordinal() - last.toordinal(),
        'wet_trip_days': [d for d in days if d['in_trip'] and d['wet'] and (d['rain_chance'] or 0) >= 60],
    }
