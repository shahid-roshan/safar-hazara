"""
seed.py - database mein pehla data daalta hai.

Chalane ka tareeqa (backend folder se):   python seed.py

Yeh script SAFE hai: dobara chalane par kuch dobara nahi banta aur kuch delete nahi hota.
Jo destination ya hotel pehle se database mein hai, usay chhoo bhi nahi.
"""
from sqlalchemy import select

from database import Base, engine, SessionLocal
from models import Destination, Hotel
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
        "description": "Naran Kaghan Valley ka sab se mashhoor qasba hai - Kunhar darya ke kinare, Saif-ul-Malook aur Babusar ka darwaza.",
        "latitude": 34.9026,
        "longitude": 73.6505,
        "best_season": "June se September",
        "transport": "Balakot se Kaghan hote hue taqreeban 3-4 ghante; coaster aur jeep milti hai",
        "packing_tips": "Garam jacket, mazboot jootay, raincoat",
        "local_tips": "Sardiyon mein rasta baraf se band ho sakta hai; safar se pehle mosam aur road ki report check karein",
        "image_url": "/naran.jpg",
    },
    {
        "name": "Shogran",
        "slug": "shogran",
        "description": "Shogran Kaghan Valley ka khoobsurat hill station hai.",
        "latitude": 34.62,
        "longitude": 73.47,
        "best_season": "May se September",
        "transport": "Naran ya Kaghan se jeep ka safar.",
        "packing_tips": "Garam kapre aur achay joote.",
        "local_tips": "Mausam jaldi badal jata hai, pehle check kar lein.",
        "image_url": "/shogran.jpg",
    },
    {
        "name": "Nathia Gali",
        "slug": "nathia-gali",
        "description": "Nathia Gali Galiyat ka jungle wala hill station hai.",
        "latitude": 34.07,
        "longitude": 73.38,
        "best_season": "April se October",
        "transport": "Abbottabad se road ka safar.",
        "packing_tips": "Halka garam kapra aur chhatri.",
        "local_tips": "Weekend par rush hota hai, hafte ke din behtar hain.",
        "image_url": "/nathia.jpg",
    },
    {
        "name": "Ayubia",
        "slug": "ayubia",
        "description": "Ayubia Galiyat ka dil hai — pine ke ghane jangal, chair lift aur mashhoor Pipeline Track.",
        "latitude": 34.0728,
        "longitude": 73.4728,
        "best_season": "April to October; sardiyon mein baraf bhi parti hai",
        "transport": "Murree se 25 km; Abbottabad se taxi aur local transport milta hai",
        "packing_tips": "Halki jacket, aram-deh jootay, barish ke liye raincoat",
        "local_tips": "Pipeline Track subah ke waqt sab se behtar hai; chair lift ki line se pehle pohanchna",
        "image_url": "/ayubia.jpg",
    },
    {
        "name": "Thandiani",
        "slug": "thandiani",
        "description": "Thandiani Abbottabad ki sab se unchi aur thandi jagah hai — badalon se upar ka manzar.",
        "latitude": 34.2453,
        "longitude": 73.3489,
        "best_season": "May to September; sardi mein sakht thand hoti hai",
        "transport": "Abbottabad se 31 km pahari rasta; jeep ya apni gari behtar hai",
        "packing_tips": "Garam jacket lazmi, band jootay, pani ki bottle sath rakhein",
        "local_tips": "Suraj ghuroob ka manzar yahan sab se khoobsurat hai; rasta tang hai, din mein safar karein",
        "image_url": "/thandiani.jpg",
    },
    {
        "name": "Kaghan",
        "slug": "kaghan",
        "description": "Kaghan Valley ka markaz — Kunhar darya, hari wadiyan aur Naran ka darwaza.",
        "latitude": 34.7728,
        "longitude": 73.5281,
        "best_season": "May to September; sardiyon mein rasta band ho jata hai",
        "transport": "Mansehra se Balakot hote hue 100 km; coaster aur jeep chalti hai",
        "packing_tips": "Garam kapray, mazboot jootay, dhoop ka chashma aur cream",
        "local_tips": "Balakot mein ruk kar darya ka manzar dekhein; mosam ki report pehle check karein",
        "image_url": "/kaghan.jpg",
    },
    {
        "name": "Lake Saif-ul-Malook",
        "slug": "saif-ul-malook",
        "description": "Pakistan ki sab se mashhoor jheel - Naran se upar 3,224 metre ki bulandi par. Is ka naam Sufi shair Mian Muhammad Bakhsh ki likhi kahani Saif-ul-Malook se aya, jisme shehzada Saif-ul-Malook pari Badi-ul-Jamal se milne yahin ata hai. Saaf subah mein Kaghan ki sab se unchi choti Malika Parbat ka aks is ke neelay pani mein nazar ata hai.",
        "latitude": 34.8783,
        "longitude": 73.6953,
        "best_season": "June to September",
        "transport": "Naran bazaar se jeep track, taqreeban 45 minute; paidal trek 2-3 ghante ka hai",
        "packing_tips": "Garam jacket (bulandi par thand hoti hai), mazboot jootay, dhoop ka chashma",
        "local_tips": "Altitude: 3,224 m. Subah 8 baje se pehle pohanchna - baad mein rush ho jata hai; kinare par ghora sawari bhi milti hai",
        "image_url": "/saif.jpg",
    },
    {
        "name": "Dudipatsar Lake",
        "slug": "dudipatsar-lake",
        "description": "Ise Queen of Lakes kaha jata hai - Lulusar-Dudipatsar National Park mein 3,800 metre ki bulandi par chhupi hui jheel. Yahan tak koi road nahi; Besal se ek din ka trek hari wadiyon aur nadiyon se guzar kar yahan pohanchata hai. Baraf se dhaki chotiyon ka aks is ke khamosh ferozi pani mein khara nazar ata hai.",
        "latitude": 35.0186,
        "longitude": 73.7831,
        "best_season": "July to September",
        "transport": "Naran se Besal tak jeep 2-3 ghante, phir Besal se paidal trek taqreeban 6-8 ghante",
        "packing_tips": "Trekking jootay, garam kapray, raincoat, khana aur pani sath - raste mein koi dukaan nahi",
        "local_tips": "Altitude: 3,800 m. Guide lazmi rakhein; mosam achanak badalta hai, dopahar se pehle wapsi karein",
        "image_url": "/dudipatsar.jpg",
    },
    {
        "name": "Ansoo Lake",
        "slug": "ansoo-lake",
        "description": "Ansoo ka matlab hai aansu - upar se dekho to ye jheel bilkul aansu ki shakal ki hai, aur is ke beech mein baraf ka chhota sa jazeera hai. 4,126 metre ki bulandi par Malika Parbat ke qareeb ye ilaqe ki sab se unchi jheelon mein se ek hai. Sakht trek ki wajah se bohat kam log yahan pohanch pate hain.",
        "latitude": 34.8133,
        "longitude": 73.7333,
        "best_season": "July and August only",
        "transport": "Saif-ul-Malook wali taraf se sakht paidal trek, taqreeban 5-7 ghante; ghore se bhi jaya jata hai",
        "packing_tips": "Poora trekking samaan, garam jacket, pani aur khana - upar kuch nahi milta",
        "local_tips": "Altitude: 4,126 m. Sirf tajurba-kar logo ke liye; guide ke baghair hargiz na jayein",
        "image_url": "/ansoo.jpg",
    },
    {
        "name": "Babusar Pass",
        "slug": "babusar-pass",
        "description": "4,173 metre ki bulandi par Babusar Top Kaghan Valley ki sab se unchi jagah hai. Ye darra Hazara ko Chilas aur Gilgit-Baltistan se jorta hai aur sirf garmiyon mein khulta hai, jab baraf pighal jati hai. Upar se paharon ki lambi qatarein nazar ati hain - aur saaf din mein duniya ki 9th sab se unchi choti Nanga Parbat bhi dikhai deti hai.",
        "latitude": 35.1461,
        "longitude": 74.0475,
        "best_season": "June to October (baraf ke hisab se)",
        "transport": "Naran se taqreeban 70 km pahari road, 2-3 ghante; agey Chilas aur phir Karakoram Highway",
        "packing_tips": "Bohat garam jacket - upar tez hawa aur sakht thand hoti hai; gari ka fuel pehle bharwa lein",
        "local_tips": "Altitude: 4,173 m. Bulandi par saans phool sakta hai - ahista chalein, pani peete rahein",
        "image_url": "/babusar.jpg",
    },
    {
        "name": "Manoor Valley",
        "slug": "manoor-valley",
        "description": "Kaghan ki main road se alag, Mahandri ke qareeb ek jeep track Manoor Valley ki taraf jata hai - hari wadi, behte nadi-naale, lakri ke ghar aur khamoshi. Ye wo jagah hai jahan abhi tak tourists ka rush nahi gaya; Hazara ka asal aur pur-sukoon chehra yahin milta hai.",
        "latitude": 34.7167,
        "longitude": 73.5167,
        "best_season": "May to September",
        "transport": "Balakot se Mahandri tak main road, phir Mahandri se jeep track taqreeban 1 ghanta",
        "packing_tips": "Aram-deh jootay, halki jacket, camera - har mor par manzar badalta hai",
        "local_tips": "Altitude: taqreeban 2,200 m. Raste mein mobile signal kam ho jata hai; din ke waqt jayein, sham se pehle wapas ayen",
        "image_url": "/manoor.jpg",
    },
]

# Hotels ka data: destination ka slug -> (naam, taaruf, kam kiraya, zyada kiraya, sahulatein)
HOTELS = {
    "naran": [
        ("Millennium Inn Naran", "Naran bazaar ke qareeb saaf suthra hotel, Kunhar darya ka manzar.", 8000, 15000, "WiFi, Restaurant, Parking, Hot Water"),
        ("Hotel Demanchi Naran", "Families ke liye mashhoor hotel, bazaar se chand minute ke faslay par.", 6000, 12000, "WiFi, Restaurant, Parking, Room Service"),
        ("Rose Valley Hotel Naran", "Paharon ke darmiyan pur-sukoon hotel, baray kamray aur khula lawn.", 5000, 10000, "WiFi, Parking, Breakfast, Garden"),
        ("Heritage Huts Naran", "Kunhar darya ke kinare lakri ke khoobsurat huts, pur-sukoon aur khamosh mahol.", 10000, 20000, "WiFi, Restaurant, Parking, Garden Huts"),
    ],
    "shogran": [
        ("Pine Park Shogran", "Shogran ka sab se mashhoor hotel, pine jangal ke beech mein waqay.", 10000, 20000, "WiFi, Restaurant, Parking, Bonfire"),
        ("Arcadian Sprucewoods Shogran", "Luxury resort, Siri Paye ke rastay par, pahari manzar ke sath.", 15000, 30000, "WiFi, Restaurant, Spa, Parking"),
    ],
    "nathia-gali": [
        ("Hotel Elites Nathia Gali", "Nathia Gali ka mashhoor hotel, main road par waqay.", 9000, 18000, "WiFi, Restaurant, Parking, Heating"),
        ("Amore Hotel Nathia Gali", "Naya aur saaf hotel, wadi ka khula manzar.", 7000, 14000, "WiFi, Restaurant, Parking, Breakfast"),
    ],
    "kaghan": [
        ("Arcadian Riverside Khanian", "Kaghan Valley mein Kunhar darya ke kinare luxury resort, pur-sukoon mahol.", 15000, 28000, "WiFi, Restaurant, Parking, River View"),
        ("Hotel Lalazar Kaghan", "Kaghan town ke qareeb saaf suthra family hotel.", 6000, 11000, "WiFi, Restaurant, Parking, Hot Water"),
    ],
    "ayubia": [
        ("PTDC Motel Ayubia", "Ayubia National Park ke qareeb mashhoor motel, jangal ke darmiyan.", 7000, 13000, "WiFi, Restaurant, Parking, Garden"),
        ("Pines Hotel Ayubia", "Pine jangal ke beech chhota sa pur-sukoon hotel.", 5000, 9000, "WiFi, Parking, Breakfast, Heating"),
    ],
    "thandiani": [
        ("Thandiani Rest House", "Pahar ki choti par waqay rest house, badalon se upar ka manzar.", 6000, 10000, "Restaurant, Parking, Garden, Bonfire"),
        ("Hotel Hill View Thandiani", "Thandiani road par saaf hotel, wadi ka khula manzar.", 4500, 8500, "WiFi, Parking, Hot Water"),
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


def main():
    # 1. Tables banao (agar pehle se hain to kuch nahi hota)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        for data in DESTINATIONS:
            exists = db.scalar(select(Destination).where(Destination.slug == data["slug"]))
            if exists:
                print("pehle se hai:", data["name"])
                continue
            db.add(Destination(**data))
            print("added:", data["name"])
        db.commit()

        for slug, hotels in HOTELS.items():
            destination = db.scalar(select(Destination).where(Destination.slug == slug))
            if destination is None:
                print("destination nahi mili, hotels skip:", slug)
                continue
            for name, description, price_min, price_max, services in hotels:
                exists = db.scalar(
                    select(Hotel).where(Hotel.name == name, Hotel.destination_id == destination.id)
                )
                if exists:
                    print("pehle se hai:", name)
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
    print("DONE")


if __name__ == "__main__":
    main()
