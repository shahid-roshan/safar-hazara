# Safar Hazara: Database design

Teen tables hain. Ek destination ke kai hotels aur kai reports ho sakte hain (one-to-many).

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
| destination_id | integer | Kis jagah ki report hai (foreign key, destinations.id). |
| status | text | `open`, `difficult` ya `closed`. Is ke ilawa kuch bhi reject hota hai. |
| note | text | Chhota note (zyada se zyada 300 harf), zaroori nahi. |
| reporter_name | text | Report karne wale ka naam (2 se 50 harf). |
| created_at | timestamp (time zone ke saath) | Kab report hui. |

## Faisle
- Taaza haal sirf pichle 48 ghante ki sab se nayi report se banta hai. Purani report par bharosa karna khatarnak hai (rasta kal band tha, aaj khul chuka ho sakta hai). Koi taaza report na ho to "unknown".
- Tips (packing, local) alag table mein nahi, ek hi column mein text rakhe. Chhote project ke liye simple; zaroorat par baad mein alag table.
- Kiraya ek number ke bajaye range (min aur max), kyunke rate season aur kamre ke hisaab se badalte hain.
