# Safar Hazara: API list

Frontend backend se in addresses (endpoints) par baat karta hai. Jawab JSON format mein aata hai.
Do tarah ke endpoints hain: parhne ke (GET) aur report likhne ka (POST).

| Method | Address | Kaam |
|---|---|---|
| GET | / | Check ke server chal raha hai |
| GET | /destinations | Sab destinations ki list |
| GET | /destinations/{slug} | Ek destination ki detail (nahi mili to 404) |
| GET | /destinations/{slug}/reports | Rasta ka `current_status` (open / difficult / closed / unknown) aur aakhri 10 reports |
| POST | /destinations/{slug}/reports | Nayi report: `status`, `reporter_name`, `note` (optional). Kamyab ho to 201; ghalat data par 422; jagah na mile to 404 |
| GET | /hotels | Sab hotels; `?destination_id=3` se ek jagah ke hotels |
| GET | /hotels/{hotel_id} | Ek hotel ki detail (nahi mila to 404) |

Live list aur try karne ke liye: http://127.0.0.1:8000/docs
