# Safar Hazara: API list

Frontend backend se in addresses (endpoints) par baat karta hai. Jawab JSON format mein aata hai.
Neeche pehle bunyadi endpoints hain, phir har module ke endpoints tartib se.
Login wale endpoints par `Authorization: Bearer <access token>` header jata hai.

| Method | Address | Kaam |
|---|---|---|
| GET | / | Check ke server chal raha hai |
| GET | /destinations | Sab destinations ki list |
| GET | /destinations/{slug} | Ek destination ki detail (nahi mili to 404) |
| GET | /destinations/{slug}/reports | Rasta ka `current_status` (open / difficult / restricted / closed / unknown) aur aakhri 10 approved reports |
| POST | /destinations/{slug}/reports | Nayi report: `status`, `reporter_name`, `note` (optional). Report **pending** rehti hai, moderator approve kare tab publish hoti hai. Kamyab ho to 201; duplicate pending par 409; ghalat data par 422; jagah na mile to 404 |
| GET | /hotels | Sab hotels; `?destination_id=3` se ek jagah ke hotels |
| GET | /hotels/{hotel_id} | Ek hotel ki detail (nahi mila to 404) |

Live list aur try karne ke liye: http://127.0.0.1:8000/docs

## Module 1 ke endpoints (accounts aur roles)
| Method | Address | Kaam |
|---|---|---|
| POST | /auth/register | Naya account (role hamesha tourist); jawab mein access + refresh token. Email pehle se ho to 409 |
| POST | /auth/login | Login; ghalat email/password par ek hi jawab 401 (pata nahi chalta kaun sa ghalat hai) |
| POST | /auth/refresh | Refresh token de kar naya jora; purana token usi waqt khatam (rotation) |
| POST | /auth/logout | Refresh token khatam karna |
| GET | /auth/me | Apna account (login lazmi) |
| GET | /admin/users | Saare users (sirf super admin), search + pagination |
| PATCH | /admin/users/{id}/role | Role badalna (sirf super admin, audit log mein likha jata hai) |
| PATCH | /admin/users/{id}/status | Account suspend/activate (suspend par refresh tokens khatam) |

## Module 2 ke naye endpoints
| Method | Address | Kaam |
|---|---|---|
| GET | /geography | Poori tartib (mulk → district), har district ki jaghon ki ginti ke saath |
| GET | /destinations?district=mansehra&category=lake&search=naran&limit=50&offset=0 | Filter, search, sort aur pagination; kul ginti `X-Total-Count` header mein. Sirf published jaghein |
| GET | /destinations/{slug} | Detail + breadcrumb (district/division/province/country), gallery, attractions, qareebi jaghein faslay ke saath |
| GET/POST/PUT/DELETE | /admin/destinations | Admin CRUD (super/regional admin); draft bhi dikhte hain; delete soft hai |
| PATCH | /admin/destinations/{id}/status | Publish / draft karna |
| POST/DELETE | /admin/destinations/{id}/images | Gallery tasveer add/delete |
| POST | /admin/geography/divisions, /admin/geography/districts | Nayi division/district (expansion ke liye) |

Admin ki har tabdeeli `audit_logs` mein likhi jati hai.

## Module 3 ke naye endpoints (roads aur verification)
| Method | Address | Kaam |
|---|---|---|
| GET | /routes | Saare published raste, har hisse ke verified status ke saath |
| GET | /routes/{slug} | Ek route, segments tartib se, majmooi status ke saath |
| GET | /segments/{id} | Segment ki detail + aakhri verified reports |
| POST | /segments/{id}/reports | Community report — **pending** rehti hai, moderator ke baad publish. Duplicate pending par 409, zyada reports par 429 |
| GET | /admin/reports/pending | Verification queue (moderator aur us se upar) |
| POST | /admin/reports/{id}/approve | Approve — report publish, 48 ghante taaza |
| POST | /admin/reports/{id}/reject | Reject — wajah lazmi, record mein rehti hai |
| GET/POST/PUT/DELETE | /admin/routes | Routes ka management (super/regional admin) |
| POST | /admin/routes/{id}/segments | Naya segment |
| PUT/DELETE | /admin/segments/{id} | Segment edit/delete (reports wala hissa delete nahi hota) |

Purana `POST /destinations/{slug}/reports` purani app ke liye rakha hai,
lekin ab woh bhi pending se shuru hota hai aur moderator ke approve karne
par hi publish hota hai; nayi reports segment workflow se jati hain.
Verified reporter ki report bhi pending se shuru hoti hai — roadmap
auto-publish nahi kehta.

## Module 4 ke naye endpoints (hotels, rooms, booking requests)
| Method | Address | Kaam |
|---|---|---|
| GET | /hotels | Published hotels; filters: `destination_id`, `destination` (slug), `district`, `hotel_type`, `verified`, `max_price`, `search`, `sort`, `limit`/`offset` (kul ginti `X-Total-Count` header mein) |
| GET | /hotels/{hotel_id} | Hotel detail + published kamray (indicative qeematein) |
| POST | /hotels/{hotel_id}/booking-requests | Booking request — guest bhi bhej sakta hai, login ho to account jud jata hai. Rate limit 20/ghaanta. Ye pakki booking nahi, payment hotel par |
| GET | /auth/me/booking-requests | Tourist ki apni requests aur un ki halat |
| PATCH | /auth/me/booking-requests/{id} | Apni pending/confirmed request cancel |
| GET/POST/PUT | /owner/hotels | Hotel owner ke sirf apne hotels (naya hotel draft + pending verification se shuru) |
| POST/PUT/DELETE | /owner/hotels/{id}/rooms | Apne hotel ke kamray |
| GET/PATCH | /owner/booking-requests | Apne hotels ki requests; confirm/reject/cancel |
| GET/POST/PUT/DELETE | /admin/hotels | Saare hotels (draft bhi); delete soft hai, history mehfooz |
| PATCH | /admin/hotels/{id}/verification | Verification badlein; verified par publish bhi ho jata hai |
| POST/PUT/DELETE | /admin/hotels/{id}/rooms | Kisi bhi hotel ke kamray |
| GET/PATCH | /admin/booking-requests | Saari requests; confirm/reject/cancel |

Faisle ki tabdeeliyan bandhi hui hain: pending → confirmed/rejected/cancelled,
confirmed → sirf cancelled. Har faisla aur verification tabdeeli `audit_logs`
mein likhi jati hai. Owner dusre owner ke hotel/request ko haath nahi laga
sakta — jawab 404 aata hai, taake pata bhi na chale ke woh maujood hai.

## Module 5 ke naye endpoints (transport)
| Method | Address | Kaam |
|---|---|---|
| GET | /transport/operators | Published operators; filters: `base`, `district`, `vehicle_type`, `service_type`, `verified`, `search`, `sort`, `limit`/`offset` (kul ginti `X-Total-Count` header mein). Farzi operator kabhi nahi banta |
| GET | /transport/operators/{id} | Operator profile + us ki published fares |
| GET | /transport/fares | Fare guide (platform ke takreeban kiraye, bina operator ke); `destination`, `from_place`, `to_place`, `vehicle_type`, `search` filters |
| POST | /transport/requests | Transport request — guest bhi bhej sakta hai, kisi operator ko ya aam (admin dekhta hai). Rate limit 20/ghaanta. Pakki booking nahi, kiraya safar par |
| GET/PATCH | /auth/me/transport-requests | Tourist ki apni requests; apni pending/confirmed request cancel |
| GET/POST/PUT/DELETE | /operator/operators | Operator ke sirf apne profile (naya profile draft + pending verification se shuru) |
| POST/PUT/DELETE | /operator/operators/{id}/fares | Apne profile ki fares |
| GET/PATCH | /operator/transport-requests | Apne profile par aayi requests; confirm/reject/cancel |
| GET/POST/PUT/DELETE | /admin/transport/operators | Saare operators (draft bhi); delete soft hai |
| PATCH | /admin/transport/operators/{id}/verification | Verification badlein; verified par publish bhi ho jata hai |
| GET/POST/PUT/DELETE | /admin/transport/fares | Saari fares, fare guide samet |
| GET/PATCH | /admin/transport/requests | Saari requests (aam bhi); confirm/reject/cancel |

## Module 6 ke naye endpoints (advisories aur emergency)
| Method | Address | Kaam |
|---|---|---|
| GET | /advisories | Sirf active advisories (published aur muddat ke andar); `type`, `severity`, `district_id`, `destination_id` filters. Khaas jagah ki advisory dusri jagah par nahi aati; district/poori Hazara wali saath aati hai |
| GET | /advisories/{id} | Ek active advisory (draft/archived/muddat khatam ho to 404) |
| GET | /emergency-contacts | Emergency directory; `category`, `district_id`, `destination_id`, `q`, `grouped` — qaumi number (1122, 15, 130, 1422) filter par bhi hamesha saath aate hain |
| GET/POST/PUT/DELETE | /admin/advisories | Advisory management (moderator bhi kar sakta hai, audit log ke saath) |
| PATCH | /admin/advisories/{id}/publish, /archive | Publish/archive; publish par save ki hui jagah walon ko in-app khabar |
| GET/POST/PUT/DELETE | /admin/emergency-contacts | Emergency directory (sirf super/regional admin — ghalat number seedha nuqsan hai) |

Advisories admin haath se publish karta hai — platform par koi live weather
feed nahi hai, aur ye baat jawab mein source/muddat ke saath saaf hoti hai.

## Module 7 ke naye endpoints (trip planner aur budget)
| Method | Address | Kaam |
|---|---|---|
| POST | /planner/plan | Day-by-day plan + budget (guest bhi). Deterministic rules, AI nahi; har number ke saath us ki bunyaad (fare guide / indicative hotel price / estimate). Rate limit 60/10 minute |
| POST | /planner/budget | Sirf budget ka hisaab, teeno stay levels ki comparison ke saath |
| GET | /planner/shared/{token} | Share link wala plan — sirf parhna, badalna nahi |
| POST/GET | /auth/me/trips | Plan save karna (result server khud dobara banata hai, client ke number par bharosa nahi) aur apne plans |
| GET/DELETE | /auth/me/trips/{id} | Apna plan parhna/delete (dusre ka ho to 404) |
| POST/DELETE | /auth/me/trips/{id}/share | Share link banana/khatam karna |

## Module 8 ke naye endpoints (community, map, audit)

| Method | Address | Kaam |
|---|---|---|
| GET | /destinations/{slug}/reviews | Approved reviews + asal average/count; login ho to apna review bhi |
| POST | /destinations/{slug}/reviews | Review likho/badlo (login lazmi, ek user ek review, moderator approval ke baad public) |
| GET/POST | /hotels/{id}/reviews | Hotel reviews; owner apne hotel ko review nahi kar sakta |
| GET | /auth/me/reviews | Mere reviews aur un ki halat |
| DELETE | /reviews/{id} | Apna review delete |
| GET | /admin/reviews?status=pending | Moderation queue (moderator+) |
| PATCH | /admin/reviews/{id} | Approve/reject (reject par wajah lazmi), author ko notification |
| GET | /auth/me/favourites | Meri saved jagahen/hotels |
| POST | /auth/me/favourites/toggle | Save/unsave |
| POST | /auth/me/favourites/merge | Guest hearts login par account mein merge |
| GET | /auth/me/notifications | Notifications + unread count |
| GET | /auth/me/notifications/unread-count | Sirf unread ginti (bell badge) |
| PATCH | /auth/me/notifications/{id}/read | Ek notification parhi hui |
| POST | /auth/me/notifications/read-all | Sab parhi hui |
| GET | /map/layers | Map ke chaar layers ek jawab mein (destinations, hotels, road segments, emergency); hotel/emergency coords na hon to destination ke coords `approximate: true` ke saath |
| GET | /admin/audit-logs | Audit log (sirf super admin, action/actor filter, paginated) |
| GET | /admin/stats | Dashboard ke asal statistics (moderator aur us se upar) |
| GET | /admin/reports | Saari reports jagah ke naam ke saath (moderator aur us se upar, `limit`/`offset`) |
| DELETE | /admin/reports/{id} | Report delete karna (moderator aur us se upar) |

## API ke usool (har module par laagu)

- Har error ek hi shape mein: `{"detail": "..."}` — stack trace kabhi client ko nahi jata.
- Security headers har jawab par: `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`, `Referrer-Policy`,
  `Permissions-Policy` (camera/mic/location band). HSTS hosting (Vercel) ki zimmedari hai.
- Request body 1 MB se bari ho to 413.
- CORS sirf `.env` mein likhi websites ke liye; headers sirf Authorization/Content-Type.
- Har public POST par rate limit (login, register, refresh, reports, booking/transport
  requests, planner, reviews, favourites).
- Rating averages hamesha asal approved reviews se; review na ho to
  `rating_average: null, rating_count: 0` — koi banawati stars nahi.
