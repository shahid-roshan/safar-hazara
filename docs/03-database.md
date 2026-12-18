# Safar Hazara: Database design

Shuruaat teen tables se hui thi (neeche wohi pehli shakal hai); Phase 1 ki
mukammal tables is file ke aakhir mein hain. Ek destination ke kai hotels
aur kai reports ho sakte hain (one-to-many).

```
destinations (1) ───< (many) hotels
destinations (1) ───< (many) reports
        id  <────────  destination_id
```

## destinations
Har row ek jagah hai (jaise Naran).

| Column | Type | Matlab |
|---|---|---|
| id | integer | Har destination ka alag number (primary key). |
| name | text | Jagah ka naam, jaise Naran. |
| slug | text | Address mein use hone wala chhota naam, jaise naran (unique). |
| description | text | Jagah ka taaruf. |
| latitude | float | Map par jagah ka pehla number. |
| longitude | float | Map par jagah ka doosra number. |
| best_season | text | Kab jana behtar hai. |
| transport | text | Kaise pahunchein. |
| packing_tips | text | Kya saath rakhein. |
| local_tips | text | Local logon ki salaah. |
| image_url | text | Photo ka address. |
| created_at | timestamp | Kab add hua. |

## hotels
Har row ek hotel hai. Har hotel kisi ek destination ka hota hai.

| Column | Type | Matlab |
|---|---|---|
| id | integer | Har hotel ka alag number (primary key). |
| destination_id | integer | Yeh hotel kis destination ka hai (foreign key, destinations.id). |
| name | text | Hotel ka naam. |
| description | text | Hotel ka taaruf. |
| price_min | integer | Ek raat ka kam az kam kiraya (rupay). |
| price_max | integer | Ek raat ka zyada se zyada kiraya (rupay). |
| services | text | Kya sahulat hai (khana, garam pani, parking wagaira). |
| phone | text | Rabta number. |
| image_url | text | Photo ka address. |
| created_at | timestamp | Kab add hua. |

## reports
Har row kisi jagah ke rasta ki ek khabar hai.

| Column | Type | Matlab |
|---|---|---|
| id | integer | Har report ka alag number (primary key). |
| destination_id | integer | Kis jagah ki report hai (foreign key, destinations.id). Segment wali report mein ye khaali ho sakta hai (Module 3). |
| status | text | `open`, `difficult`, `restricted` ya `closed`. Is ke ilawa kuch bhi reject hota hai. |
| note | text | Chhota note (zyada se zyada 300 harf), zaroori nahi. |
| reporter_name | text | Report karne wale ka naam (2 se 50 harf). |
| created_at | timestamp (time zone ke saath) | Kab report hui. |

## Faisle
- Taaza haal sirf pichle 48 ghante ki sab se nayi report se banta hai. Purani report par bharosa karna khatarnak hai (rasta kal band tha, aaj khul chuka ho sakta hai). Koi taaza report na ho to "unknown".
- Tips (packing, local) alag table mein nahi, ek hi column mein text rakhe. Chhote project ke liye simple; zaroorat par baad mein alag table.
- Kiraya ek number ke bajaye range (min aur max), kyunke rate season aur kamre ke hisaab se badalte hain.

## Module 2 (Dec 2026): geography aur destinations upgrade
- Nayi tables: `countries`, `provinces`, `divisions`, `districts` — tartib
  Country → Province → Division → District → Destination. Hazara code mein
  bandha nahi; naya ilaqa sirf nayi rows se add hota hai.
- `destinations` mein naye columns: `district_id`, `parent_id` (attraction
  apni bari jagah ke neeche, jaisay Saif-ul-Malook → Naran), `category`,
  `altitude_m`, `history`, `entry_fee`, `accessibility`, `family_suitable`,
  `facilities`, `mobile_coverage`, `restrictions`, `is_featured`, `status`
  (published/draft), `updated_at`, `deleted_at` (soft delete — record rehta
  hai, public site se hat jata hai).
- `destination_images`: gallery ki tasaveer, `sort_order` ke saath.
- Qareebi jaghein alag table mein nahi; coordinates se fasla (haversine)
  nikaal kar list banti hai, is liye data badle to list khud theek rehti hai.
- Jo maloomat pakki nahi (entry fee, facilities waghera) woh khaali (NULL)
  hai — andaza laga kar nahi bhari gayi.

## Module 3 (Dec 2026): routes, segments aur verification
- Nayi tables: `routes` (mukammal rasta) aur `road_segments` (raste ka har
  hissa). Road status destination par nahi, **segment** par hota hai —
  Mansehra→Balakot khula ho sakta hai jab ke Naran→Babusar band ho.
- Segment mein: `from_place`, `to_place`, destination links (jahan jagah
  platform par destination bhi hai), `distance_km` aur `travel_minutes`
  (**takreeban**, local maloomat — survey ka dawa nahi), bulandi,
  `vehicle_suitability` (car/suv/jeep/4x4), `seasonal_note`,
  `alternative_note`.
- `reports` upgrade: `segment_id`, `condition`
  (good/damaged/under_construction), `closure_reason`
  (snowfall/landslide/flooding/maintenance/other), `submitted_by`
  (login wala user; guest ke liye khaali), `source`, `evidence_url`,
  `verification_status` (pending/approved/rejected), `moderator_id`,
  `moderated_at`, `rejection_reason`, `expires_at`.
  `destination_id` ab khaali ho sakta hai (segment report mein).
- Workflow: report **pending** aati hai, moderator approve kare to publish
  hoti hai aur 48 ghante taaza rehti hai; us ke baad segment ka status
  `unknown` aur khabar **stale** kehlati hai. Purani (Module 3 se pehle
  ki) reports publish shuda theen, is liye woh `approved` maani jati hain.
- Seed ke 5 routes / 10 segments ka status seed se kabhi nahi banta —
  sirf verified reports se aata hai, warna `unknown`.

## Phase 1 ki mukammal tables (Modules 1-8)

Upar wali teen tables se shuruaat hui thi. Phase 1 mein ye sab tables hain
(asal definition `backend/models.py` mein hai):

| Table | Kaam |
|---|---|
| countries, provinces, divisions, districts | Geography hierarchy — Hazara hardcoded nahi, poora Pakistan aa sakta hai |
| destinations, destination_images | Jagahen, gallery, category, altitude, fees, family/accessibility info |
| routes, road_segments | Raste aur un ke hisse (segment level status, vehicle suitability) |
| reports | Community road reports — pending → moderator approve/reject → publish, 48 ghante baad expire |
| hotels, hotel_rooms, booking_requests | Hotels, kamre, booking requests (payment nahi, Phase 3) |
| transport_operators, transport_fares, transport_requests | Jeep/vehicle operators, indicative fares, requests |
| advisories | Admin ke manually publish kiye hue weather/travel alerts (live weather nahi) |
| emergency_contacts | Rescue, police, hospitals, helplines (1422, 130, 1122); latitude/longitude sirf wahan jahan jagah pakki maloom ho, taake map pin ghalat na lage |
| users, refresh_tokens | Accounts, 9 roles, hashed rotating refresh tokens |
| trips | Saved trip plans (inputs + result ka snapshot, share token) |
| reviews | Destination ya hotel ka review — ek user, ek target, ek review; status pending/approved/rejected, average sirf approved se |
| favourites | User ki saved jagahen/hotels (advisory notification bhi inhi se jaati hai) |
| notifications | In-app notifications (booking/transport faisla, report/review moderation, advisory) |
| audit_logs | Har ahem action ka record — kis ne, kab, kya kiya |

Ahem pabandiyan database level par hain: review/favourite ka target destination
ya hotel mein se bilkul ek hoga (check constraint), rating 1-5, ek user ka ek
target par ek hi review/favourite (unique index), soft delete jahan record
history ke liye zaroori hai. Nayi tables/columns hamesha additive aate hain —
purana data kabhi nahi udta (old-schema test se sabit hai).
