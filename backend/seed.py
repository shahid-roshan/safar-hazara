"""
seed.py - database mein pehla data daalta hai.

Chalane ka tareeqa (backend folder se):   python seed.py

Yeh script SAFE hai: dobara chalane par kuch dobara nahi banta aur kuch delete nahi hota.
Jo destination ya hotel pehle se database mein hai, usay chhoo bhi nahi.
"""
from sqlalchemy import select

from database import Base, engine, SessionLocal
from models import (
    Destination,
    EmergencyContact,
    Hotel,
    RoadSegment,
    Route,
    TransportFare,
)
from places import ensure_geography
from roads import ensure_routes
from hotels import ensure_hotels
from transport import ensure_transport
from assistance import ensure_assistance

# Destinations ka data (tables main() mein banti hain — is file ko
# import karne se database ko haath nahi lagta)
DESTINATIONS = [
    {
        "name": "Naran",
        "slug": "naran",
        "description": "Naran is the best-known town in Kaghan Valley, on the banks of the Kunhar River and the gateway to Lake Saif-ul-Malook and Babusar Pass.",
        "latitude": 34.9026,
        "longitude": 73.6505,
        "best_season": "June to September",
        "transport": "About 3-4 hours from Balakot via Kaghan; coasters and jeeps are available",
        "packing_tips": "Warm jacket, sturdy shoes, raincoat",
        "local_tips": "The road can close with snow in winter; check the weather and road reports before you travel",
        "image_url": "/naran.jpg",
    },
    {
        "name": "Shogran",
        "slug": "shogran",
        "description": "Shogran is a beautiful hill station in Kaghan Valley.",
        "latitude": 34.62,
        "longitude": 73.47,
        "best_season": "May to September",
        "transport": "A jeep journey from Naran or Kaghan.",
        "packing_tips": "Warm clothes and good shoes.",
        "local_tips": "The weather changes quickly, so check before you go.",
        "image_url": "/shogran.jpg",
    },
    {
        "name": "Nathia Gali",
        "slug": "nathia-gali",
        "description": "Nathia Gali is a forested hill station in the Galiyat.",
        "latitude": 34.07,
        "longitude": 73.38,
        "best_season": "April to October",
        "transport": "By road from Abbottabad.",
        "packing_tips": "Light warm clothing and an umbrella.",
        "local_tips": "It gets crowded at weekends; weekdays are better.",
        "image_url": "/nathia.jpg",
    },
    {
        "name": "Ayubia",
        "slug": "ayubia",
        "description": "Ayubia is the heart of the Galiyat — dense pine forests, a chair lift and the well-known Pipeline Track.",
        "latitude": 34.0728,
        "longitude": 73.4728,
        "best_season": "April to October; it also snows in winter",
        "transport": "25 km from Murree; taxis and local transport are available from Abbottabad",
        "packing_tips": "Light jacket, comfortable shoes, a raincoat for wet weather",
        "local_tips": "The Pipeline Track is at its best in the morning; arrive before the chair lift queues build up",
        "image_url": "/ayubia.jpg",
    },
    {
        "name": "Thandiani",
        "slug": "thandiani",
        "description": "Thandiani is the highest and coldest spot near Abbottabad — a viewpoint above the clouds.",
        "latitude": 34.2453,
        "longitude": 73.3489,
        "best_season": "May to September; bitterly cold in winter",
        "transport": "A 31 km mountain road from Abbottabad; a jeep or your own vehicle is preferable",
        "packing_tips": "A warm jacket is essential, plus closed shoes and a bottle of water",
        "local_tips": "The sunset view here is at its most beautiful; the road is narrow, so travel in daylight",
        "image_url": "/thandiani.jpg",
    },
    {
        "name": "Kaghan",
        "slug": "kaghan",
        "description": "The centre of Kaghan Valley — the Kunhar River, green valleys and the gateway to Naran.",
        "latitude": 34.7728,
        "longitude": 73.5281,
        "best_season": "May to September; the road closes in winter",
        "transport": "100 km from Mansehra via Balakot; coasters and jeeps run this route",
        "packing_tips": "Warm clothes, sturdy shoes, sunglasses and sun cream",
        "local_tips": "Stop in Balakot to enjoy the river view; check the weather report first",
        "image_url": "/kaghan.jpg",
    },
    {
        "name": "Lake Saif-ul-Malook",
        "slug": "saif-ul-malook",
        "description": "Pakistan's most famous lake, above Naran at an altitude of 3,224 metres. It takes its name from the tale of Saif-ul-Malook by the Sufi poet Mian Muhammad Bakhsh, in which Prince Saif-ul-Malook comes here to meet the fairy Badi-ul-Jamal. On a clear morning, Malika Parbat, the highest peak in Kaghan, is reflected in its blue water.",
        "latitude": 34.8783,
        "longitude": 73.6953,
        "best_season": "June to September",
        "transport": "A jeep track from Naran bazaar, about 45 minutes; the walking trek takes 2-3 hours",
        "packing_tips": "Warm jacket (it is cold at altitude), sturdy shoes, sunglasses",
        "local_tips": "Altitude: 3,224 m. Arrive before 8 a.m. — it gets crowded later; horse rides are also available at the shore",
        "image_url": "/saif.jpg",
    },
    {
        "name": "Dudipatsar Lake",
        "slug": "dudipatsar-lake",
        "description": "Known as the Queen of Lakes, this hidden lake lies in Lulusar-Dudipatsar National Park at an altitude of 3,800 metres. There is no road to it; a day's trek from Besal through green valleys and streams leads here. Snow-covered peaks are reflected in its still turquoise water.",
        "latitude": 35.0186,
        "longitude": 73.7831,
        "best_season": "July to September",
        "transport": "Jeep from Naran to Besal, 2-3 hours, then a walking trek from Besal of about 6-8 hours",
        "packing_tips": "Trekking shoes, warm clothes, raincoat, food and water — there are no shops along the way",
        "local_tips": "Altitude: 3,800 m. A guide is essential; the weather changes suddenly, so start back before midday",
        "image_url": "/dudipatsar.jpg",
    },
    {
        "name": "Ansoo Lake",
        "slug": "ansoo-lake",
        "description": "'Ansoo' means a teardrop — seen from above, the lake is exactly the shape of a tear, with a small island of snow at its centre. At 4,126 metres, near Malika Parbat, it is one of the highest lakes in the region. The demanding trek means very few people reach it.",
        "latitude": 34.8133,
        "longitude": 73.7333,
        "best_season": "July and August only",
        "transport": "A demanding walking trek from the Lake Saif-ul-Malook side, about 5-7 hours; it can also be done on horseback",
        "packing_tips": "Full trekking gear, a warm jacket, water and food — nothing is available at the top",
        "local_tips": "Altitude: 4,126 m. For experienced trekkers only; never go without a guide",
        "image_url": "/ansoo.jpg",
    },
    {
        "name": "Babusar Pass",
        "slug": "babusar-pass",
        "description": "At 4,173 metres, Babusar Top is the highest point in Kaghan Valley. The pass connects Hazara with Chilas and Gilgit-Baltistan and opens only in summer, when the snow melts. Long ranges of mountains stretch out below — and on a clear day Nanga Parbat, the world's ninth-highest peak, is also visible.",
        "latitude": 35.1461,
        "longitude": 74.0475,
        "best_season": "June to October (depending on snow)",
        "transport": "About 70 km of mountain road from Naran, 2-3 hours; onward to Chilas and then the Karakoram Highway",
        "packing_tips": "A very warm jacket — there is a strong wind and bitter cold at the top; fill up with fuel beforehand",
        "local_tips": "Altitude: 4,173 m. You may feel short of breath at altitude — walk slowly and keep drinking water",
        "image_url": "/babusar.jpg",
    },
    {
        "name": "Manoor Valley",
        "slug": "manoor-valley",
        "description": "Away from Kaghan's main road, a jeep track near Mahandri leads into Manoor Valley — a green valley, flowing streams, wooden houses and quiet. This is a place the tourist crowds have not yet reached; the true, peaceful face of Hazara is found here.",
        "latitude": 34.7167,
        "longitude": 73.5167,
        "best_season": "May to September",
        "transport": "Main road from Balakot to Mahandri, then a jeep track from Mahandri of about 1 hour",
        "packing_tips": "Comfortable shoes, a light jacket, a camera — the view changes at every turn",
        "local_tips": "Altitude: about 2,200 m. Mobile signal weakens along the way; go in daylight and return before evening",
        "image_url": "/manoor.jpg",
    },
]

# Hotels ka data: destination ka slug -> (naam, taaruf, kam kiraya, zyada kiraya, sahulatein)
HOTELS = {
    "naran": [
        ("Millennium Inn Naran", "A clean, well-kept hotel near Naran bazaar, with views of the Kunhar River.", 8000, 15000, "WiFi, Restaurant, Parking, Hot Water"),
        ("Hotel Demanchi Naran", "A popular family hotel, a few minutes from the bazaar.", 6000, 12000, "WiFi, Restaurant, Parking, Room Service"),
        ("Rose Valley Hotel Naran", "A peaceful hotel among the mountains, with spacious rooms and an open lawn.", 5000, 10000, "WiFi, Parking, Breakfast, Garden"),
        ("Heritage Huts Naran", "Beautiful wooden huts on the banks of the Kunhar River, in a calm and quiet setting.", 10000, 20000, "WiFi, Restaurant, Parking, Garden Huts"),
    ],
    "shogran": [
        ("Pine Park Shogran", "Shogran's best-known hotel, set among pine forest.", 10000, 20000, "WiFi, Restaurant, Parking, Bonfire"),
        ("Arcadian Sprucewoods Shogran", "A luxury resort on the road to Siri Paye, with mountain views.", 15000, 30000, "WiFi, Restaurant, Spa, Parking"),
    ],
    "nathia-gali": [
        ("Hotel Elites Nathia Gali", "A well-known Nathia Gali hotel, on the main road.", 9000, 18000, "WiFi, Restaurant, Parking, Heating"),
        ("Amore Hotel Nathia Gali", "A new, clean hotel with open views over the valley.", 7000, 14000, "WiFi, Restaurant, Parking, Breakfast"),
    ],
    "kaghan": [
        ("Arcadian Riverside Khanian", "A luxury resort on the banks of the Kunhar River in Kaghan Valley, in a peaceful setting.", 15000, 28000, "WiFi, Restaurant, Parking, River View"),
        ("Hotel Lalazar Kaghan", "A clean, well-kept family hotel near Kaghan town.", 6000, 11000, "WiFi, Restaurant, Parking, Hot Water"),
    ],
    "ayubia": [
        ("PTDC Motel Ayubia", "A well-known motel near Ayubia National Park, set in the forest.", 7000, 13000, "WiFi, Restaurant, Parking, Garden"),
        ("Pines Hotel Ayubia", "A small, peaceful hotel among the pine forest.", 5000, 9000, "WiFi, Parking, Breakfast, Heating"),
    ],
    "thandiani": [
        ("Thandiani Rest House", "A rest house on the mountain top, with views above the clouds.", 6000, 10000, "Restaurant, Parking, Garden, Bonfire"),
        ("Hotel Hill View Thandiani", "A clean hotel on the Thandiani road, with open views over the valley.", 4500, 8500, "WiFi, Parking, Hot Water"),
    ],
}

# Hotelon ki asal tasaveer (frontend public/hotel-photos/); sources
# docs/hotel-photo-sources.md mein hain. Jin ki tasdeeq na ho saki
# wo yahan nahi — un par jagah ki tasveer lagti hai.
HOTEL_IMAGES = {
    "Millennium Inn Naran": "/hotel-photos/millennium-inn-naran-1.webp",
    "Hotel Demanchi Naran": "/hotel-photos/hotel-demanchi-naran-1.webp",
    "Rose Valley Hotel Naran": "/hotel-photos/rose-valley-hotel-naran-1.webp",
    "Heritage Huts Naran": "/hotel-photos/heritage-huts-naran-1.webp",
    "Pine Park Shogran": "/hotel-photos/pine-park-shogran-1.webp",
    "Arcadian Sprucewoods Shogran": "/hotel-photos/arcadian-sprucewoods-shogran-1.webp",
    "Hotel Elites Nathia Gali": "/hotel-photos/hotel-elites-nathia-gali-1.webp",
    "Amore Hotel Nathia Gali": "/hotel-photos/amore-hotel-nathia-gali-1.webp",
    "Arcadian Riverside Khanian": "/hotel-photos/arcadian-riverside-khanian-1.webp",
    "Hotel Lalazar Kaghan": "/hotel-photos/hotel-lalazar-kaghan-1.webp",
    "PTDC Motel Ayubia": "/hotel-photos/ptdc-motel-ayubia-1.webp",
    "Thandiani Rest House": "/hotel-photos/thandiani-rest-house-1.webp",
}


# Purana Roman Urdu seed text -> naya English text. Live database mein
# pehle se maujood rows ka text sirf tab badalta hai jab woh bilkul
# purane seed text jaisa ho; admin ki apni tabdeeli kabhi nahi badalti.
_OLD_SEED_TEXT_TO_ENGLISH = {
    'Naran Kaghan Valley ka sab se mashhoor qasba hai - Kunhar darya ke kinare, Saif-ul-Malook aur Babusar ka darwaza.': 'Naran is the best-known town in Kaghan Valley, on the banks of the Kunhar River and the gateway to Lake Saif-ul-Malook and Babusar Pass.',
    'June se September': 'June to September',
    'Balakot se Kaghan hote hue taqreeban 3-4 ghante; coaster aur jeep milti hai': 'About 3-4 hours from Balakot via Kaghan; coasters and jeeps are available',
    'Garam jacket, mazboot jootay, raincoat': 'Warm jacket, sturdy shoes, raincoat',
    'Sardiyon mein rasta baraf se band ho sakta hai; safar se pehle mosam aur road ki report check karein': 'The road can close with snow in winter; check the weather and road reports before you travel',
    'Shogran Kaghan Valley ka khoobsurat hill station hai.': 'Shogran is a beautiful hill station in Kaghan Valley.',
    'May se September': 'May to September',
    'Naran ya Kaghan se jeep ka safar.': 'A jeep journey from Naran or Kaghan.',
    'Garam kapre aur achay joote.': 'Warm clothes and good shoes.',
    'Mausam jaldi badal jata hai, pehle check kar lein.': 'The weather changes quickly, so check before you go.',
    'Nathia Gali Galiyat ka jungle wala hill station hai.': 'Nathia Gali is a forested hill station in the Galiyat.',
    'April se October': 'April to October',
    'Abbottabad se road ka safar.': 'By road from Abbottabad.',
    'Halka garam kapra aur chhatri.': 'Light warm clothing and an umbrella.',
    'Weekend par rush hota hai, hafte ke din behtar hain.': 'It gets crowded at weekends; weekdays are better.',
    'Ayubia Galiyat ka dil hai — pine ke ghane jangal, chair lift aur mashhoor Pipeline Track.': 'Ayubia is the heart of the Galiyat — dense pine forests, a chair lift and the well-known Pipeline Track.',
    'April to October; sardiyon mein baraf bhi parti hai': 'April to October; it also snows in winter',
    'Murree se 25 km; Abbottabad se taxi aur local transport milta hai': '25 km from Murree; taxis and local transport are available from Abbottabad',
    'Halki jacket, aram-deh jootay, barish ke liye raincoat': 'Light jacket, comfortable shoes, a raincoat for wet weather',
    'Pipeline Track subah ke waqt sab se behtar hai; chair lift ki line se pehle pohanchna': 'The Pipeline Track is at its best in the morning; arrive before the chair lift queues build up',
    'Thandiani Abbottabad ki sab se unchi aur thandi jagah hai — badalon se upar ka manzar.': 'Thandiani is the highest and coldest spot near Abbottabad — a viewpoint above the clouds.',
    'May to September; sardi mein sakht thand hoti hai': 'May to September; bitterly cold in winter',
    'Abbottabad se 31 km pahari rasta; jeep ya apni gari behtar hai': 'A 31 km mountain road from Abbottabad; a jeep or your own vehicle is preferable',
    'Garam jacket lazmi, band jootay, pani ki bottle sath rakhein': 'A warm jacket is essential, plus closed shoes and a bottle of water',
    'Suraj ghuroob ka manzar yahan sab se khoobsurat hai; rasta tang hai, din mein safar karein': 'The sunset view here is at its most beautiful; the road is narrow, so travel in daylight',
    'Kaghan Valley ka markaz — Kunhar darya, hari wadiyan aur Naran ka darwaza.': 'The centre of Kaghan Valley — the Kunhar River, green valleys and the gateway to Naran.',
    'May to September; sardiyon mein rasta band ho jata hai': 'May to September; the road closes in winter',
    'Mansehra se Balakot hote hue 100 km; coaster aur jeep chalti hai': '100 km from Mansehra via Balakot; coasters and jeeps run this route',
    'Garam kapray, mazboot jootay, dhoop ka chashma aur cream': 'Warm clothes, sturdy shoes, sunglasses and sun cream',
    'Balakot mein ruk kar darya ka manzar dekhein; mosam ki report pehle check karein': 'Stop in Balakot to enjoy the river view; check the weather report first',
    'Pakistan ki sab se mashhoor jheel - Naran se upar 3,224 metre ki bulandi par. Is ka naam Sufi shair Mian Muhammad Bakhsh ki likhi kahani Saif-ul-Malook se aya, jisme shehzada Saif-ul-Malook pari Badi-ul-Jamal se milne yahin ata hai. Saaf subah mein Kaghan ki sab se unchi choti Malika Parbat ka aks is ke neelay pani mein nazar ata hai.': "Pakistan's most famous lake, above Naran at an altitude of 3,224 metres. It takes its name from the tale of Saif-ul-Malook by the Sufi poet Mian Muhammad Bakhsh, in which Prince Saif-ul-Malook comes here to meet the fairy Badi-ul-Jamal. On a clear morning, Malika Parbat, the highest peak in Kaghan, is reflected in its blue water.",
    'Naran bazaar se jeep track, taqreeban 45 minute; paidal trek 2-3 ghante ka hai': 'A jeep track from Naran bazaar, about 45 minutes; the walking trek takes 2-3 hours',
    'Garam jacket (bulandi par thand hoti hai), mazboot jootay, dhoop ka chashma': 'Warm jacket (it is cold at altitude), sturdy shoes, sunglasses',
    'Altitude: 3,224 m. Subah 8 baje se pehle pohanchna - baad mein rush ho jata hai; kinare par ghora sawari bhi milti hai': 'Altitude: 3,224 m. Arrive before 8 a.m. — it gets crowded later; horse rides are also available at the shore',
    'Ise Queen of Lakes kaha jata hai - Lulusar-Dudipatsar National Park mein 3,800 metre ki bulandi par chhupi hui jheel. Yahan tak koi road nahi; Besal se ek din ka trek hari wadiyon aur nadiyon se guzar kar yahan pohanchata hai. Baraf se dhaki chotiyon ka aks is ke khamosh ferozi pani mein khara nazar ata hai.': "Known as the Queen of Lakes, this hidden lake lies in Lulusar-Dudipatsar National Park at an altitude of 3,800 metres. There is no road to it; a day's trek from Besal through green valleys and streams leads here. Snow-covered peaks are reflected in its still turquoise water.",
    'Naran se Besal tak jeep 2-3 ghante, phir Besal se paidal trek taqreeban 6-8 ghante': 'Jeep from Naran to Besal, 2-3 hours, then a walking trek from Besal of about 6-8 hours',
    'Trekking jootay, garam kapray, raincoat, khana aur pani sath - raste mein koi dukaan nahi': 'Trekking shoes, warm clothes, raincoat, food and water — there are no shops along the way',
    'Altitude: 3,800 m. Guide lazmi rakhein; mosam achanak badalta hai, dopahar se pehle wapsi karein': 'Altitude: 3,800 m. A guide is essential; the weather changes suddenly, so start back before midday',
    'Ansoo ka matlab hai aansu - upar se dekho to ye jheel bilkul aansu ki shakal ki hai, aur is ke beech mein baraf ka chhota sa jazeera hai. 4,126 metre ki bulandi par Malika Parbat ke qareeb ye ilaqe ki sab se unchi jheelon mein se ek hai. Sakht trek ki wajah se bohat kam log yahan pohanch pate hain.': "'Ansoo' means a teardrop — seen from above, the lake is exactly the shape of a tear, with a small island of snow at its centre. At 4,126 metres, near Malika Parbat, it is one of the highest lakes in the region. The demanding trek means very few people reach it.",
    'Saif-ul-Malook wali taraf se sakht paidal trek, taqreeban 5-7 ghante; ghore se bhi jaya jata hai': 'A demanding walking trek from the Lake Saif-ul-Malook side, about 5-7 hours; it can also be done on horseback',
    'Poora trekking samaan, garam jacket, pani aur khana - upar kuch nahi milta': 'Full trekking gear, a warm jacket, water and food — nothing is available at the top',
    'Altitude: 4,126 m. Sirf tajurba-kar logo ke liye; guide ke baghair hargiz na jayein': 'Altitude: 4,126 m. For experienced trekkers only; never go without a guide',
    '4,173 metre ki bulandi par Babusar Top Kaghan Valley ki sab se unchi jagah hai. Ye darra Hazara ko Chilas aur Gilgit-Baltistan se jorta hai aur sirf garmiyon mein khulta hai, jab baraf pighal jati hai. Upar se paharon ki lambi qatarein nazar ati hain - aur saaf din mein duniya ki 9th sab se unchi choti Nanga Parbat bhi dikhai deti hai.': "At 4,173 metres, Babusar Top is the highest point in Kaghan Valley. The pass connects Hazara with Chilas and Gilgit-Baltistan and opens only in summer, when the snow melts. Long ranges of mountains stretch out below — and on a clear day Nanga Parbat, the world's ninth-highest peak, is also visible.",
    'June to October (baraf ke hisab se)': 'June to October (depending on snow)',
    'Naran se taqreeban 70 km pahari road, 2-3 ghante; agey Chilas aur phir Karakoram Highway': 'About 70 km of mountain road from Naran, 2-3 hours; onward to Chilas and then the Karakoram Highway',
    'Bohat garam jacket - upar tez hawa aur sakht thand hoti hai; gari ka fuel pehle bharwa lein': 'A very warm jacket — there is a strong wind and bitter cold at the top; fill up with fuel beforehand',
    'Altitude: 4,173 m. Bulandi par saans phool sakta hai - ahista chalein, pani peete rahein': 'Altitude: 4,173 m. You may feel short of breath at altitude — walk slowly and keep drinking water',
    'Kaghan ki main road se alag, Mahandri ke qareeb ek jeep track Manoor Valley ki taraf jata hai - hari wadi, behte nadi-naale, lakri ke ghar aur khamoshi. Ye wo jagah hai jahan abhi tak tourists ka rush nahi gaya; Hazara ka asal aur pur-sukoon chehra yahin milta hai.': "Away from Kaghan's main road, a jeep track near Mahandri leads into Manoor Valley — a green valley, flowing streams, wooden houses and quiet. This is a place the tourist crowds have not yet reached; the true, peaceful face of Hazara is found here.",
    'Balakot se Mahandri tak main road, phir Mahandri se jeep track taqreeban 1 ghanta': 'Main road from Balakot to Mahandri, then a jeep track from Mahandri of about 1 hour',
    'Aram-deh jootay, halki jacket, camera - har mor par manzar badalta hai': 'Comfortable shoes, a light jacket, a camera — the view changes at every turn',
    'Altitude: taqreeban 2,200 m. Raste mein mobile signal kam ho jata hai; din ke waqt jayein, sham se pehle wapas ayen': 'Altitude: about 2,200 m. Mobile signal weakens along the way; go in daylight and return before evening',
    'Naran bazaar ke qareeb saaf suthra hotel, Kunhar darya ka manzar.': 'A clean, well-kept hotel near Naran bazaar, with views of the Kunhar River.',
    'Families ke liye mashhoor hotel, bazaar se chand minute ke faslay par.': 'A popular family hotel, a few minutes from the bazaar.',
    'Paharon ke darmiyan pur-sukoon hotel, baray kamray aur khula lawn.': 'A peaceful hotel among the mountains, with spacious rooms and an open lawn.',
    'Kunhar darya ke kinare lakri ke khoobsurat huts, pur-sukoon aur khamosh mahol.': 'Beautiful wooden huts on the banks of the Kunhar River, in a calm and quiet setting.',
    'Shogran ka sab se mashhoor hotel, pine jangal ke beech mein waqay.': "Shogran's best-known hotel, set among pine forest.",
    'Luxury resort, Siri Paye ke rastay par, pahari manzar ke sath.': 'A luxury resort on the road to Siri Paye, with mountain views.',
    'Nathia Gali ka mashhoor hotel, main road par waqay.': 'A well-known Nathia Gali hotel, on the main road.',
    'Naya aur saaf hotel, wadi ka khula manzar.': 'A new, clean hotel with open views over the valley.',
    'Kaghan Valley mein Kunhar darya ke kinare luxury resort, pur-sukoon mahol.': 'A luxury resort on the banks of the Kunhar River in Kaghan Valley, in a peaceful setting.',
    'Kaghan town ke qareeb saaf suthra family hotel.': 'A clean, well-kept family hotel near Kaghan town.',
    'Ayubia National Park ke qareeb mashhoor motel, jangal ke darmiyan.': 'A well-known motel near Ayubia National Park, set in the forest.',
    'Pine jangal ke beech chhota sa pur-sukoon hotel.': 'A small, peaceful hotel among the pine forest.',
    'Pahar ki choti par waqay rest house, badalon se upar ka manzar.': 'A rest house on the mountain top, with views above the clouds.',
    'Thandiani road par saaf hotel, wadi ka khula manzar.': 'A clean hotel on the Thandiani road, with open views over the valley.',
    'Kaghan Valley ki asal shahrah: Mansehra se Balakot, Kaghan aur Naran hote hue Babusar Top tak.': 'The main highway of Kaghan Valley: from Mansehra through Balakot, Kaghan and Naran to Babusar Top.',
    'Galiyat ka rasta: Abbottabad se Nathia Gali aur Donga Gali hote hue Ayubia tak.': 'The Galiyat road: from Abbottabad through Nathia Gali and Donga Gali to Ayubia.',
    'Abbottabad se Thandiani tak ka chadhai wala pahari rasta.': 'The steep mountain road from Abbottabad to Thandiani.',
    'Balakot se Kiwai tak aam road, phir Shogran tak sakht chadhai jahan jeep behtar rehti hai.': 'An ordinary road from Balakot to Kiwai, then a steep climb to Shogran where a jeep is preferable.',
    'Naran se jheel tak ka jeep track; aam car is raste ke liye nahi hai.': 'The jeep track from Naran to the lake; an ordinary car is not suitable for this route.',
    'Baraf ke mausam mein aksar band ho jata hai; garmiyon mein bhi jeep/4x4 behtar hai.': 'Often closed in the snow season; a jeep/4x4 is preferable even in summer.',
    'Sakht chadhai hai; baraf mein phislan ho sakti hai.': 'A steep climb; it can be slippery in snow.',
    'Sakht chadhai; local jeep aam tor par istemal hoti hai.': 'A steep climb; a local jeep is usually used.',
    'Sirf jeep track hai; baraf ke mausam mein band rehta hai.': 'Jeep track only; closed in the snow season.',
    'June se September; baraf mein jeep track band ho jata hai': 'June to September; the jeep track closes in snow',
    'July se September; Babusar road baraf mein band rehta hai': 'July to September; the Babusar road stays closed in snow',
    'Garmiyon mein; sardiyon mein Naran ka rasta band ho sakta hai': 'In summer; the road to Naran can close in winter',
    'Saal bhar; baraf mein jeep behtar hai': 'All year round; a jeep is preferable in snow',
    'May se October; baraf mein rasta mushkil ho jata hai': 'May to October; the route becomes difficult in snow',
    'Saal bhar': 'All year round',
    'May se October; tang pahari rasta hai': 'May to October; a narrow mountain road',
    'May se October': 'May to October',
    'Takreeban kiraya hai, sirf andaze ke liye. Asal kiraya season, gaari aur driver par hai — safar se pehle driver se pakka tay karein.': 'An approximate fare, for guidance only. The actual fare depends on the season, the vehicle and the driver — agree the exact fare with the driver before you travel.',
    'Medical emergency, aag aur rescue ke liye. Poore Pakistan mein muft hai.': 'For medical emergencies, fire and rescue. Free of charge across Pakistan.',
    'Police ki fori madad ke liye.': 'For immediate police assistance.',
    'National highways aur motorway par madad aur road ki maloomat.': 'Help and road information on national highways and motorways.',
    'Khyber Pakhtunkhwa mein tourist ki rehnumai aur shikayat ke liye.': 'Tourist guidance and complaints in Khyber Pakhtunkhwa.',
    'Raste mein mobile signal kam ho jata hai': 'Mobile signal is weak along the way',
}


def ensure_english_content(db) -> None:
    """Seeded user-visible text ko English mein badalta hai. Idempotent.

    Sirf wohi field badalta hai jis ka maujooda text purane Roman Urdu
    seed text se bilkul milta ho (_OLD_SEED_TEXT_TO_ENGLISH ki key).
    Admin ne jo text khud badla hai woh is mapping mein nahi aata, is
    liye woh mehfooz rehta hai. Dobara chalane par kuch nahi hota,
    kyun ke English text mapping ki key nahi hai.
    """
    # (model, woh text fields jo seed se aate hain aur user ko dikhte hain)
    targets = [
        (Destination, ("description", "best_season", "transport",
                       "packing_tips", "local_tips", "mobile_coverage")),
        (Hotel, ("description",)),
        (Route, ("description",)),
        (RoadSegment, ("seasonal_note",)),
        (TransportFare, ("season_note", "note")),
        (EmergencyContact, ("notes",)),
    ]
    changed = False
    for model, fields in targets:
        for row in db.scalars(select(model)).all():
            for field in fields:
                current = getattr(row, field)
                english = _OLD_SEED_TEXT_TO_ENGLISH.get(current)
                if english is not None and english != current:
                    setattr(row, field, english)
                    changed = True
    if changed:
        db.commit()


def main():
    # 1. Tables banao (agar pehle se hain to kuch nahi hota)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for data in DESTINATIONS:
            exists = db.scalar(select(Destination).where(Destination.slug == data["slug"]))
            if exists:
                print("already exists:", data["name"])
                continue
            db.add(Destination(**data))
            print("added:", data["name"])
        db.commit()

        for slug, hotels in HOTELS.items():
            destination = db.scalar(select(Destination).where(Destination.slug == slug))
            if destination is None:
                print("destination not found, skipping hotels:", slug)
                continue
            for name, description, price_min, price_max, services in hotels:
                exists = db.scalar(
                    select(Hotel).where(Hotel.name == name, Hotel.destination_id == destination.id)
                )
                if exists:
                    print("already exists:", name)
                    continue
                db.add(Hotel(
                    destination_id=destination.id,
                    name=name,
                    description=description,
                    price_min=price_min,
                    price_max=price_max,
                    services=services,
                    image_url=HOTEL_IMAGES.get(name),
                ))
                print("added:", name)
        db.commit()
        # Geography (Pakistan -> KP -> Hazara -> districts) aur har jagah
        # ko us ke district se jodna. Dobara chalane par kuch nahi bigarta.
        ensure_geography(db)
        # Routes aur un ke hisse (segments). Status seed se nahi banta,
        # woh sirf verified reports se aata hai.
        ensure_routes(db)
        # Curated hotels ki type/verified listing aur ek indicative
        # Standard Room (maujooda price range se). Dobara chalane par
        # owner/admin ki tabdeeli nahi badalti.
        ensure_hotels(db)
        # Fare guide: mashhoor raston ke takreeban kiraye, bina kisi
        # operator ke naam ke. Farzi operator kabhi seed nahi hota.
        ensure_transport(db)
        # Emergency directory ke sirf pakke mashhoor number (1122, 15,
        # 130, 1422). Local number admin tasdeeq karke jodega.
        ensure_assistance(db)
        # Purana Roman Urdu seed text English mein (sirf exact match par).
        ensure_english_content(db)
    print("DONE")


if __name__ == "__main__":
    main()
