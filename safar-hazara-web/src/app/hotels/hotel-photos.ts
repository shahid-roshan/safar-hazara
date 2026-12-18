// Hotelon ki asal tasaveer (public/hotel-photos/*.webp). Har tasveer usi hotel
// ki hai — nishani (sign board) ya hotel ki apni website/listing se
// tasdeeq ki gayi hai; sources docs/hotel-photo-sources.md mein hain.
// Jin hotelon ki asal tasveer tasdeeq na ho saki (Pines Hotel Ayubia,
// Hotel Hill View Thandiani) wo yahan nahi hain — un par jagah ki
// tasveer lagti hai aur detail page par saaf note aata hai.
const HOTEL_PHOTOS: Record<string, string[]> = {
  'Heritage Huts Naran': ['heritage-huts-naran-1', 'heritage-huts-naran-2', 'heritage-huts-naran-3', 'heritage-huts-naran-4'],
  'Hotel Demanchi Naran': ['hotel-demanchi-naran-1', 'hotel-demanchi-naran-2', 'hotel-demanchi-naran-3', 'hotel-demanchi-naran-4'],
  'Millennium Inn Naran': ['millennium-inn-naran-1', 'millennium-inn-naran-2', 'millennium-inn-naran-3', 'millennium-inn-naran-4'],
  'Rose Valley Hotel Naran': ['rose-valley-hotel-naran-1', 'rose-valley-hotel-naran-2', 'rose-valley-hotel-naran-3', 'rose-valley-hotel-naran-4'],
  'Arcadian Riverside Khanian': ['arcadian-riverside-khanian-1', 'arcadian-riverside-khanian-2', 'arcadian-riverside-khanian-3', 'arcadian-riverside-khanian-4'],
  'Arcadian Sprucewoods Shogran': ['arcadian-sprucewoods-shogran-1', 'arcadian-sprucewoods-shogran-2', 'arcadian-sprucewoods-shogran-3', 'arcadian-sprucewoods-shogran-4'],
  'Pine Park Shogran': ['pine-park-shogran-1', 'pine-park-shogran-2', 'pine-park-shogran-3', 'pine-park-shogran-4'],
  'Hotel Lalazar Kaghan': ['hotel-lalazar-kaghan-1', 'hotel-lalazar-kaghan-2', 'hotel-lalazar-kaghan-3', 'hotel-lalazar-kaghan-4'],
  'Amore Hotel Nathia Gali': ['amore-hotel-nathia-gali-1', 'amore-hotel-nathia-gali-2', 'amore-hotel-nathia-gali-3', 'amore-hotel-nathia-gali-4'],
  'Hotel Elites Nathia Gali': ['hotel-elites-nathia-gali-1', 'hotel-elites-nathia-gali-2', 'hotel-elites-nathia-gali-3', 'hotel-elites-nathia-gali-4'],
  'PTDC Motel Ayubia': ['ptdc-motel-ayubia-1', 'ptdc-motel-ayubia-2', 'ptdc-motel-ayubia-3', 'ptdc-motel-ayubia-4'],
  'Thandiani Rest House': ['thandiani-rest-house-1', 'thandiani-rest-house-2', 'thandiani-rest-house-3'],
};

export interface HotelPhoto {
  src: string;
  srcset: string;
}

/** Hotel ki asal tasaveer; tasdeeq na ho to khaali list. */
export function hotelPhotos(name: string): HotelPhoto[] {
  return (HOTEL_PHOTOS[name] ?? []).map((base) => ({
    src: `/hotel-photos/${base}.webp`,
    srcset: `/hotel-photos/${base}-sm.webp 640w, /hotel-photos/${base}.webp 1280w`,
  }));
}
