"""Development sample data. Every row is flagged is_sample=True and labelled as sample data in the UI.

Coordinates are approximate public landmark locations, for map markers only. No ratings, prices for
places, or opening hours are seeded: the product never shows invented facts.
"""
from .extensions import db
from .models import Destination, Place, RoomOption, Service, Stay

DESTINATIONS = [
    {
        'name': 'Goa', 'location': 'Goa', 'category': 'beaches', 'airport_iata': 'GOI',
        'lat': 15.4909, 'lng': 73.8278, 'season': 'November to February',
        'best': 'Dry, sunny weather from November to February. June to September is the monsoon: green and quiet, but many beach shacks close and the sea is rough.',
        'description': 'Portuguese-era churches and Latin quarters in the north, long quiet beaches in the south, and spice farms and waterfalls inland.',
        'places': [
            ('Basilica of Bom Jesus', 'heritage', 'Old Goa', 15.5009, 73.9116, 'A sixteenth-century Baroque basilica and UNESCO World Heritage site in Old Goa.'),
            ('Fontainhas', 'heritage', 'Panaji', 15.4970, 73.8310, 'The old Latin quarter of Panaji, known for narrow lanes and colourful Portuguese-style houses.'),
            ('Fort Aguada', 'heritage', 'Candolim', 15.4925, 73.7735, 'A seventeenth-century Portuguese fort and lighthouse overlooking the Mandovi estuary.'),
            ('Palolem Beach', 'beach', 'Canacona', 15.0100, 74.0232, 'A crescent-shaped beach in South Goa, calmer than the northern beaches.'),
            ('Dudhsagar Falls', 'nature', 'Sanguem', 15.3144, 74.3143, 'A four-tiered waterfall on the Mandovi river, at its fullest after the monsoon.'),
            ('Anjuna Flea Market', 'market', 'Anjuna', 15.5733, 73.7400, 'A weekly market near Anjuna beach, held on Wednesdays during the tourist season.'),
        ],
        'stays': [
            ('Casa Mandovi (sample)', 'hotel', 'Panaji', 'Wi-Fi, Breakfast, Air conditioning, Parking', 'free_48h', [('Deluxe double', 2, 420000), ('Family room', 4, 640000)]),
            ('Palolem Palms (sample)', 'resort', 'Canacona', 'Wi-Fi, Pool, Beach access, Restaurant', 'partial', [('Garden cottage', 2, 560000), ('Sea-view villa', 4, 980000)]),
        ],
    },
    {
        'name': 'Jaipur', 'location': 'Rajasthan', 'category': 'heritage', 'airport_iata': 'JAI',
        'lat': 26.9124, 'lng': 75.7873, 'season': 'October to March',
        'best': 'October to March is cool and dry. April to June is very hot, with daytime temperatures often above 40 °C.',
        'description': 'Rajasthan\'s capital: hill forts, the walled Pink City, block-printed textiles and busy bazaars.',
        'places': [
            ('Amber Fort', 'heritage', 'Amer', 26.9855, 75.8513, 'A hilltop fort-palace of red sandstone and marble above Maota Lake.'),
            ('Hawa Mahal', 'heritage', 'Pink City', 26.9239, 75.8267, 'The five-storey "Palace of Winds", with hundreds of small latticed windows.'),
            ('City Palace', 'museum', 'Pink City', 26.9258, 75.8237, 'The royal palace complex, part of it now a museum of textiles, arms and art.'),
            ('Jantar Mantar', 'heritage', 'Pink City', 26.9248, 75.8246, 'An eighteenth-century collection of astronomical instruments and a UNESCO site.'),
            ('Nahargarh Fort', 'heritage', 'Aravalli hills', 26.9373, 75.8155, 'A fort on the ridge above the city, popular for its views at sunset.'),
            ('Johari Bazaar', 'market', 'Pink City', 26.9196, 75.8270, 'The old jewellers\' market, also known for textiles and street food.'),
        ],
        'stays': [
            ('Haveli Gulabi (sample)', 'hotel', 'Pink City', 'Wi-Fi, Breakfast, Rooftop restaurant, Air conditioning', 'free_48h', [('Heritage room', 2, 380000), ('Suite', 3, 720000)]),
            ('Aravalli Homestay (sample)', 'homestay', 'Amer', 'Wi-Fi, Home-cooked meals, Parking', 'non_refundable', [('Double room', 2, 240000)]),
        ],
    },
    {
        'name': 'Udaipur', 'location': 'Rajasthan', 'category': 'heritage', 'airport_iata': 'UDR',
        'lat': 24.5854, 'lng': 73.7125, 'season': 'September to March',
        'best': 'September to March is the most comfortable; the lakes are usually fullest just after the monsoon.',
        'description': 'A city of lakes and palaces in southern Rajasthan, with old havelis along the ghats of Lake Pichola.',
        'places': [
            ('City Palace, Udaipur', 'museum', 'Old City', 24.5764, 73.6835, 'A palace complex on the east bank of Lake Pichola, partly open as a museum.'),
            ('Lake Pichola', 'nature', 'Old City', 24.5720, 73.6790, 'The artificial lake at the heart of the city, with boat rides to its island palaces.'),
            ('Jagdish Temple', 'spiritual', 'Old City', 24.5795, 73.6838, 'A seventeenth-century Indo-Aryan temple dedicated to Vishnu.'),
            ('Bagore Ki Haveli', 'museum', 'Gangaur Ghat', 24.5797, 73.6826, 'An eighteenth-century haveli on the waterfront, now a museum with evening folk performances.'),
            ('Sajjangarh (Monsoon Palace)', 'heritage', 'Bansdara hill', 24.5946, 73.6427, 'A hilltop palace with wide views over the lakes and the Aravalli range.'),
        ],
        'stays': [
            ('Pichola Ghat House (sample)', 'hotel', 'Gangaur Ghat', 'Wi-Fi, Lake view, Breakfast', 'free_48h', [('Lake-view double', 2, 460000)]),
            ('Aravali Retreat (sample)', 'villa', 'Badi', 'Pool, Kitchen, Wi-Fi, Parking', 'partial', [('Three-bedroom villa', 6, 1450000)]),
        ],
    },
    {
        'name': 'Manali', 'location': 'Himachal Pradesh', 'category': 'adventure', 'airport_iata': 'KUU',
        'lat': 32.2432, 'lng': 77.1892, 'season': 'March to June',
        'best': 'March to June is mild and good for sightseeing; December to February brings snow. Landslides can disrupt roads in July and August.',
        'description': 'A Himalayan town in the Kullu valley, a base for treks, river sports and the road towards Lahaul and Spiti.',
        'places': [
            ('Hadimba Devi Temple', 'spiritual', 'Dhungri', 32.2486, 77.1806, 'A wooden pagoda-style temple from 1553, set in a cedar forest.'),
            ('Old Manali', 'activity', 'Old Manali', 32.2560, 77.1820, 'The older village above the Manalsu stream, with guesthouses and cafés.'),
            ('Jogini Falls', 'nature', 'Vashisht', 32.2735, 77.1935, 'A waterfall reached by a short hike from Vashisht village.'),
            ('Solang Valley', 'activity', 'Solang', 32.3166, 77.1572, 'A side valley used for paragliding in summer and skiing in winter.'),
            ('Rohtang Pass', 'nature', 'Rohtang', 32.3716, 77.2466, 'A high mountain pass on the Manali–Leh road. Visits need a permit and the pass closes in winter.'),
        ],
        'stays': [
            ('Cedar Ridge Lodge (sample)', 'hotel', 'Log Huts area', 'Wi-Fi, Heating, Mountain view, Restaurant', 'free_48h', [('Standard double', 2, 300000), ('Family suite', 4, 560000)]),
        ],
    },
    {
        'name': 'Leh Ladakh', 'location': 'Ladakh', 'category': 'adventure', 'airport_iata': 'IXL',
        'lat': 34.1526, 'lng': 77.5771, 'season': 'May to September',
        'best': 'May to September, when the mountain roads are usually open. Leh is at about 3,500 m: plan a rest day to acclimatise on arrival.',
        'description': 'High-altitude desert, Buddhist monasteries and some of the world\'s highest motorable passes.',
        'places': [
            ('Leh Palace', 'heritage', 'Leh', 34.1655, 77.5848, 'A seventeenth-century royal palace overlooking the old town of Leh.'),
            ('Shanti Stupa', 'spiritual', 'Changspa', 34.1732, 77.5754, 'A white-domed stupa on a hilltop above Leh, built in 1991.'),
            ('Thiksey Monastery', 'spiritual', 'Thiksey', 34.0558, 77.6670, 'A twelve-storey Gelugpa monastery about 19 km from Leh.'),
            ('Khardung La', 'nature', 'Khardung La', 34.2783, 77.6047, 'A high mountain pass on the road from Leh to the Nubra valley.'),
            ('Pangong Tso', 'nature', 'Changthang', 33.7595, 78.6674, 'A long high-altitude lake that changes colour through the day. Inner Line Permit required.'),
        ],
        'stays': [
            ('Stok View Guesthouse (sample)', 'homestay', 'Changspa', 'Wi-Fi, Breakfast, Heating', 'non_refundable', [('Double room', 2, 260000)]),
        ],
    },
    {
        'name': 'Kochi', 'location': 'Kerala', 'category': 'beaches', 'airport_iata': 'COK',
        'lat': 9.9312, 'lng': 76.2673, 'season': 'October to February',
        'best': 'October to February is the most pleasant. Heavy south-west monsoon rain falls from June to August.',
        'description': 'A port city of Chinese fishing nets, Dutch and Portuguese buildings, spice warehouses and backwater trips.',
        'places': [
            ('Chinese Fishing Nets', 'heritage', 'Fort Kochi', 9.9676, 76.2422, 'Shore-operated cantilevered fishing nets along the Fort Kochi waterfront.'),
            ('St. Francis Church', 'heritage', 'Fort Kochi', 9.9659, 76.2421, 'One of the oldest European-built churches in India, dating to 1503.'),
            ('Mattancherry Palace', 'museum', 'Mattancherry', 9.9583, 76.2594, 'A Portuguese-built palace with Kerala murals depicting Hindu epics.'),
            ('Paradesi Synagogue', 'spiritual', 'Jew Town', 9.9572, 76.2595, 'A synagogue built in 1568, in the old Jew Town spice district.'),
            ('Marine Drive', 'activity', 'Ernakulam', 9.9796, 76.2753, 'A waterfront promenade facing the backwaters.'),
        ],
        'stays': [
            ('Fort House Kochi (sample)', 'hotel', 'Fort Kochi', 'Wi-Fi, Breakfast, Air conditioning, Garden', 'free_48h', [('Heritage double', 2, 350000)]),
        ],
    },
]


def load_sample_data():
    """Idempotent: adds sample destinations, places and stays that do not exist yet."""
    created = 0
    for d in DESTINATIONS:
        dest = Destination.query.filter(db.func.lower(Destination.name) == d['name'].lower()).first()
        if dest is None:
            dest = Destination(name=d['name'], is_sample=True)
            db.session.add(dest)
            created += 1
        dest.location = dest.location or d['location']
        dest.category = dest.category or d['category']
        dest.description = dest.description or d['description']
        dest.best_season = dest.best_season or d['season']
        dest.best_time_note = dest.best_time_note or d['best']
        dest.airport_iata = dest.airport_iata or d['airport_iata']
        dest.latitude = dest.latitude or d['lat']
        dest.longitude = dest.longitude or d['lng']
        db.session.flush()

        if dest.places.count() == 0:
            for name, category, area, lat, lng, desc in d['places']:
                db.session.add(Place(destination_id=dest.id, name=name, category=category, area=area,
                                     latitude=lat, longitude=lng, description=desc, is_sample=True))
        if Stay.query.filter_by(destination_id=dest.id).count() == 0:
            for name, ptype, area, facilities, policy, rooms in d['stays']:
                stay = Stay(destination_id=dest.id, name=name, property_type=ptype, area=area, facilities=facilities,
                            cancellation_policy=policy, is_sample=True,
                            description=f'Development sample listing in {area}, {d["name"]}. Not real inventory.')
                stay.rooms = [RoomOption(name=r[0], capacity=r[1], price_paise=r[2]) for r in rooms]
                db.session.add(stay)

    if Service.query.count() == 0:  # the original app's seed, kept so legacy routes still resolve
        db.session.add_all([
            Service(service_type='hotel', name='Lakeview Stay', location='Udaipur, Rajasthan', details='Comfortable room near major attractions', price=2500),
            Service(service_type='transport', name='City Cab', location='Udaipur', details='Local cab for sightseeing', price=1200),
        ])
    db.session.commit()
    return created
