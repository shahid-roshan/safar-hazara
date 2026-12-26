import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { Observable, retry, timer } from 'rxjs';
import { DecimalPipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { Destination, DestinationApi } from '../destinations/destination-api';
import { Hotel } from '../hotels/hotel-api';
import { hotelPhotos } from '../hotels/hotel-photos';
import { HomeApi } from './home-api';
import {
  TransportApi,
  TransportFare,
  VEHICLE_TYPE_LABELS,
  fareLabel,
} from '../transport/transport-api';
import { AuthApi } from '../auth/auth-api';
import {
  CurrentRoadStatus,
  ROAD_STATUS_LABELS,
  RoadApi,
  RoadRoute,
  RoadSegment,
  VEHICLE_LABELS,
  travelTime,
  verifiedAgo,
} from '../roads/road-api';
import { Reveal } from './reveal';
import { PlannerApi, TripPlan } from '../planner/planner-api';
import { AdvisoryCard } from '../assistance/advisory-card';
import { CommunityApi, ratingLabel } from '../community/community-api';
import { NotificationBell } from '../community/notification-bell';
import {
  Advisory,
  AssistanceApi,
  EmergencyContact,
  SEVERITY_LABELS,
} from '../assistance/assistance-api';
import { Icon, IconName } from '../shared/icon';

interface Category {
  key: string;
  label: string;
  icon: IconName;
}

// Card par woh label jo backend mein nahi hain (best months, price label).
// District, category, bulandi aur rating asal API se aati hain — rating
// Module 8 ke baad asal reviews se banti hai, farzi sitaare nahi hain.
// Baaki label slug ke hisaab se yahan hain taake design adhoora na lage.
interface CardExtras {
  categories: string[];
  badge?: string;
  meta: string;
  months: boolean[];
  bestTime: string;
  priceLabel: string;
  image: string;
}

const MONTHS = (from: number, to: number): boolean[] =>
  Array.from({ length: 12 }, (_, i) => i + 1 >= from && i + 1 <= to);

const EXTRAS: { match: string; extras: CardExtras }[] = [
  {
    match: 'saif',
    extras: {
      categories: ['lakes', 'family', 'jeep'],
      badge: 'Guest favourite',
      meta: 'Near Naran · Jeep required',
      months: MONTHS(6, 9),
      bestTime: 'Jun – Sep',
      priceLabel: 'Approx. Jeep Rs 6,500 return',
      image: '/saif.jpg',
    },
  },
  {
    match: 'dudipatsar',
    extras: {
      categories: ['lakes', 'camping'],
      meta: 'Kaghan Valley · 2-day trek',
      months: MONTHS(6, 9),
      bestTime: 'Jun – Sep',
      priceLabel: 'Approx. Guided trek Rs 15,000',
      image: '/dudipatsar.jpg',
    },
  },
  {
    match: 'ansoo',
    extras: {
      categories: ['lakes', 'camping'],
      meta: 'Near Saif-ul-Malook · Trek',
      months: MONTHS(6, 9),
      bestTime: 'Jun – Sep',
      priceLabel: 'Approx. Guided trek Rs 12,000',
      image: '/ansoo.jpg',
    },
  },
  {
    match: 'babusar',
    extras: {
      categories: ['passes', 'jeep'],
      meta: 'Kaghan Valley · 4,173 m',
      months: MONTHS(6, 9),
      bestTime: 'Jun – Sep',
      priceLabel: 'Approx. Jeep tour Rs 9,000',
      image: '/babusar.jpg',
    },
  },
  {
    match: 'shogran',
    extras: {
      categories: ['meadows', 'family', 'jeep'],
      meta: 'Meadows above the clouds',
      months: MONTHS(1, 12),
      bestTime: 'Year round',
      priceLabel: 'Approx. Hotels from Rs 3,800 / night',
      image: '/shogran.jpg',
    },
  },
  {
    match: 'manoor',
    extras: {
      categories: ['valleys', 'camping', 'family'],
      badge: 'Hidden gem',
      meta: 'Tehsil Balakot · Waterfalls',
      months: MONTHS(4, 10),
      bestTime: 'Apr – Oct',
      priceLabel: 'Approx. Hotels from Rs 3,000 / night',
      image: '/manoor.jpg',
    },
  },
  {
    match: 'nathia',
    extras: {
      categories: ['valleys', 'family', 'snow'],
      meta: 'Galiyat · District Abbottabad',
      months: MONTHS(1, 12),
      bestTime: 'Year round',
      priceLabel: 'Approx. Hotels from Rs 5,200 / night',
      image: '/nathia.jpg',
    },
  },
  {
    match: 'ayubia',
    extras: {
      categories: ['valleys', 'family', 'snow'],
      meta: 'Galiyat · Chairlift & pipeline walk',
      months: MONTHS(1, 12),
      bestTime: 'Year round',
      priceLabel: 'Approx. Chairlift Rs 600',
      image: '/ayubia.jpg',
    },
  },
  {
    match: 'thandiani',
    extras: {
      categories: ['meadows', 'snow', 'family'],
      meta: 'Near Abbottabad · Snow views',
      months: MONTHS(1, 12),
      bestTime: 'Year round',
      priceLabel: 'Approx. Hotels from Rs 2,800 / night',
      image: '/thandiani.jpg',
    },
  },
  {
    match: 'kaghan',
    extras: {
      categories: ['valleys', 'family'],
      meta: 'Kaghan Valley · Kunhar River',
      months: MONTHS(5, 10),
      bestTime: 'May – Oct',
      priceLabel: 'Approx. Hotels from Rs 4,000 / night',
      image: '/kaghan.jpg',
    },
  },
  {
    match: 'naran',
    extras: {
      categories: ['valleys', 'family', 'jeep'],
      meta: 'Kaghan Valley · 2,409 m',
      months: MONTHS(5, 10),
      bestTime: 'May – Oct',
      priceLabel: 'Approx. Hotels from Rs 4,500 / night',
      image: '/naran.jpg',
    },
  },
];

const FALLBACK_EXTRAS: CardExtras = {
  categories: ['valleys'],
  meta: 'Hazara Division',
  months: MONTHS(4, 10),
  bestTime: 'Apr – Oct',
  priceLabel: 'Hotels available',
  image: '/hero.jpg',
};

@Component({
  selector: 'app-home',
  // Global design system (styles.css) ke hero/nav/footer rules isi
  // class se homepage tak mehdood rehte hain.
  host: { class: 'home-page' },
  imports: [Icon, RouterLink, DecimalPipe, Reveal, AdvisoryCard, NotificationBell],
  templateUrl: './home.html',
  styleUrl: './home.css',
})
export class Home implements OnInit, OnDestroy {
  private destinationApi = inject(DestinationApi);
  private homeApi = inject(HomeApi);
  private roadApi = inject(RoadApi);
  private auth = inject(AuthApi);
  private transportApi = inject(TransportApi);
  private assistanceApi = inject(AssistanceApi);
  private plannerApi = inject(PlannerApi);
  private community = inject(CommunityApi);

  // Nav mein login ki halat: naam + Dashboard/Account, warna Log in/Register.
  currentUser = this.auth.currentUser;
  isAdminRole = computed(() => this.auth.isAdminRole());

  logout() {
    this.auth.logout();
  }

  // Hero gallery: Hazara ki 11 jagahon ki tasveerein khud badalti
  // rehti hain (counter ke saath), teeron se haath se bhi badal sakte
  // hain. Reduced-motion par auto-change band rehta hai.
  heroSlides = [
    { image: '/hero-1280.webp', name: 'Naran, Kaghan Valley', line: 'A town on the banks of the Kunhar River — the gateway to Saif-ul-Malook.' },
    { image: '/saif.jpg', name: 'Saif-ul-Malook', line: 'A blue lake on the jeep track from Naran, among snow-covered mountains.' },
    { image: '/shogran.jpg', name: 'Shogran', line: 'Pine forests and the green meadows of Siri Paye.' },
    { image: '/nathia.jpg', name: 'Nathia Gali', line: 'The cool air of the Galiyat, the pipeline walk and drifting clouds.' },
    { image: '/babusar.jpg', name: 'Babusar Top', line: 'The highest pass in the Kaghan Valley, at 4,173 metres.' },
    { image: '/kaghan.jpg', name: 'Kaghan', line: 'An old town following the course of the Kunhar River.' },
    { image: '/ayubia.jpg', name: 'Ayubia', line: 'A chairlift, forest trails and an easy outing for families.' },
    { image: '/thandiani.jpg', name: 'Thandiani', line: 'A cool hill near Abbottabad, an hour from the city.' },
    { image: '/manoor.jpg', name: 'Manoor Valley', line: 'A quiet valley hidden behind Balakot.' },
    { image: '/dudipatsar.jpg', name: 'Dudipatsar Lake', line: 'A lake among white peaks, reached by a two-day trek.' },
    { image: '/ansoo.jpg', name: 'Ansoo Lake', line: 'A teardrop-shaped lake in the shadow of Malika Parbat.' },
  ];
  heroIndex = signal(0);
  private heroTimer: ReturnType<typeof setInterval> | null = null;

  private startHeroTimer() {
    this.stopHeroTimer();
    if (typeof window !== 'undefined' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    this.heroTimer = setInterval(() => {
      this.heroIndex.update((i) => (i + 1) % this.heroSlides.length);
    }, 4000);
  }
  private stopHeroTimer() {
    if (this.heroTimer) clearInterval(this.heroTimer);
    this.heroTimer = null;
  }
  heroStep(step: number) {
    const n = this.heroSlides.length;
    this.heroIndex.update((i) => (i + step + n) % n);
    this.startHeroTimer();
  }
  ngOnDestroy() {
    this.stopHeroTimer();
  }

  destinations = signal<Destination[]>([]);
  roadRoutes = signal<RoadRoute[]>([]);
  roadsLoading = signal(true);
  hotels = signal<Hotel[]>([]);
  loading = signal(true);
  hotelsLoading = signal(true);
  transportFares = signal<TransportFare[]>([]);
  faresLoading = signal(true);
  // Module 6: asal advisories aur emergency number (API se).
  advisories = signal<Advisory[]>([]);
  advisoriesLoading = signal(true);
  emergencyContacts = signal<EmergencyContact[]>([]);
  errorMessage = signal('');
  searchText = signal('');
  season = signal<'summer' | 'winter'>('summer');
  activeCategory = signal('all');
  activeDistrict = signal('all');

  // District filter ke options asal data se bante hain.
  districts = computed(() => {
    const seen = new Map<string, string>();
    for (const d of this.destinations()) {
      if (d.district) seen.set(d.district.slug, d.district.name);
    }
    return [...seen.entries()].map(([slug, name]) => ({ slug, name }));
  });

  categories: Category[] = [
    { key: 'all', label: 'All places', icon: 'mountain' },
    { key: 'lakes', label: 'Lakes', icon: 'drop' },
    { key: 'valleys', label: 'Valleys', icon: 'tree' },
    { key: 'meadows', label: 'Meadows', icon: 'leaf' },
    { key: 'passes', label: 'Passes', icon: 'mountain' },
    { key: 'family', label: 'Family', icon: 'family' },
    { key: 'camping', label: 'Camping', icon: 'tent' },
    { key: 'jeep', label: 'Jeep tours', icon: 'car' },
    { key: 'snow', label: 'Snow', icon: 'snow' },
  ];

  filteredDestinations = computed(() => {
    const text = this.searchText().trim().toLowerCase();
    const cat = this.activeCategory();
    const district = this.activeDistrict();
    return this.destinations().filter((d) => {
      const matchesText = !text || d.name.toLowerCase().includes(text);
      const matchesDistrict = district === 'all' || d.district?.slug === district;
      return (
        matchesText &&
        matchesDistrict &&
        this.matchesCategory(d, cat) &&
        this.matchesSeason(d)
      );
    });
  });

  // Season toggle asal filter hai: summer mein Jun–Aug khuli jagahen,
  // winter mein Dec–Feb wali (card ke best months se).
  private matchesSeason(d: Destination): boolean {
    const months = this.extrasFor(d).months;
    return this.season() === 'summer'
      ? months[5] || months[6] || months[7]
      : months[11] || months[0] || months[1];
  }

  setSeason(season: 'summer' | 'winter') {
    this.season.set(season);
    this.scrollToDestinations();
  }

  // Lakes/Valleys/Passes/Family asal API fields se check hote hain;
  // Meadows/Camping/Jeep/Snow tajurbe wale label hain, woh abhi card
  // extras se aate hain.
  private matchesCategory(d: Destination, cat: string): boolean {
    switch (cat) {
      case 'all':
        return true;
      case 'lakes':
        return d.category === 'lake';
      case 'valleys':
        return d.category === 'valley' || d.category === 'town';
      case 'passes':
        return d.category === 'pass';
      case 'family':
        return d.family_suitable === true;
      default:
        return this.extrasFor(d).categories.includes(cat);
    }
  }

  // ---------- Road board (asal verified data, Module 3) ----------
  // Board par Mansehra -> Babusar Top wala route dikhta hai; status sirf
  // moderator ki verified taaza report se aata hai, warna saaf unknown.
  boardRoute = computed(
    () =>
      this.roadRoutes().find((r) => r.slug === 'mansehra-babusar-top') ??
      this.roadRoutes()[0] ??
      null,
  );

  boardStations = computed(() => {
    const route = this.boardRoute();
    if (!route || route.segments.length === 0) return [];
    const stations = [
      { name: route.segments[0].from_place, altitude: route.segments[0].altitude_from_m },
    ];
    for (const segment of route.segments) {
      stations.push({ name: segment.to_place, altitude: segment.altitude_to_m });
    }
    return stations;
  });

  // Ticker asal data se banta hai: pehle active advisories (khatra
  // sab se pehle), phir verified road status. Farzi temperature ya
  // "live weather" kahin nahi — jo elaan hai wohi hai.
  tickerAdvisories = computed(() => this.advisories().slice(0, 2));

  severityLabel(advisory: Advisory): string {
    return SEVERITY_LABELS[advisory.severity];
  }

  // Homepage par pehli 3 active advisories; baaki /advisories page par.
  featuredAdvisories = computed(() => this.advisories().slice(0, 3));

  // Emergency band ke number asal directory se; API na mile to sirf
  // mashhoor qaumi number rehte hain (yehi seed bhi hai).
  emergencyNums = computed(() => {
    // Sample B ke chaar number; label asal directory se, warna qaumi naam.
    const wanted: [string, string][] = [
      ['1122', 'Rescue'],
      ['130', 'Motorway Police'],
      ['1422', 'Tourist Helpline KP'],
      ['15', 'Police'],
    ];
    const contacts = this.emergencyContacts().filter(
      (c) => !c.district && !c.destination,
    );
    return wanted.map(([phone, label]) => ({
      phone,
      label: contacts.find((c) => c.phone === phone)?.name ?? label,
    }));
  });

  tickerItems = computed(() => {
    const items: { place: string; text: string; status: CurrentRoadStatus }[] = [];
    const wanted: [string, string][] = [
      ['mansehra-babusar-top', 'Naran'],
      ['mansehra-babusar-top', 'Babusar Top'],
      ['naran-saif-ul-malook', 'Lake Saif-ul-Malook'],
      ['abbottabad-galiyat', 'Nathia Gali'],
    ];
    for (const [slug, place] of wanted) {
      const route = this.roadRoutes().find((r) => r.slug === slug);
      const segment = route?.segments.find((seg) => seg.to_place === place);
      if (segment) {
        items.push({
          place,
          status: segment.current_status,
          text:
            segment.current_status === 'unknown'
              ? segment.stale
                ? 'Verified report is outdated'
                : 'No verified report yet'
              : ROAD_STATUS_LABELS[segment.current_status],
        });
      }
    }
    return items;
  });

  routeOverall(slug: string): CurrentRoadStatus {
    return this.roadRoutes().find((r) => r.slug === slug)?.overall_status ?? 'unknown';
  }

  statusLabel(status: CurrentRoadStatus): string {
    return ROAD_STATUS_LABELS[status];
  }

  segmentSubLabel(segment: RoadSegment): string {
    const parts = [VEHICLE_LABELS[segment.vehicle_suitability]];
    const time = travelTime(segment.travel_minutes);
    if (time) parts.push(time);
    if (segment.current_status !== 'unknown') {
      parts.push(verifiedAgo(segment.last_verified_at));
    } else if (segment.stale) {
      parts.push('report outdated');
    }
    return parts.join(' · ');
  }

  boardUpdatedLabel = computed(() => {
    const route = this.boardRoute();
    const times = (route?.segments ?? [])
      .map((s) => s.last_verified_at)
      .filter((t): t is string => !!t)
      .sort();
    if (times.length === 0) return 'No verified report yet';
    return verifiedAgo(times[times.length - 1]);
  });

  // Homepage par verified listings pehle (backend recommended tartib
  // deta hai); Sample B ki tarah 4 dikhte hain, baaki /hotels page par.
  featuredHotels = computed(() => this.hotels().slice(0, 4));

  // Homepage par fare guide ke pehle 4 raste (asal API se); baaki
  // /transport page par. Kiraye indicative hain, card par likha hai.
  featuredFares = computed(() => this.transportFares().slice(0, 4));

  fareTextFor(fare: TransportFare): string {
    return fareLabel(fare);
  }

  fareVehicleFor(fare: TransportFare): string {
    return fare.vehicle_type ? VEHICLE_TYPE_LABELS[fare.vehicle_type] : '';
  }

  // Planner inputs — quick version. Poora plan /planner page par hai;
  // yahan bhi hisaab backend ke asal engine se hi aata hai.
  planFrom = signal('Mansehra');
  planDestination = signal('naran');
  planDays = signal(3);
  planTravellers = signal(4);
  planBudget = signal(100000);
  quickPlan = signal<TripPlan | null>(null);
  quickPlanning = signal(false);
  quickPlanError = signal('');

  // Backend cold start par slow ho sakta hai; homepage kabhi khaali
  // error par nahi rukti — peeche dobara koshish hoti rehti hai.
  private withRetry<T>(source: Observable<T>): Observable<T> {
    return source.pipe(
      retry({ count: 5, delay: (_error, attempt) => timer(Math.min(1000 * 2 ** attempt, 10000)) }),
    );
  }

  ngOnInit() {
    this.startHeroTimer();
    this.community.ensureFavouritesLoaded();
    this.buildPlan(false);
    this.loadAll();
  }

  loadAll() {
    this.loading.set(true);
    this.roadsLoading.set(true);
    this.hotelsLoading.set(true);
    this.faresLoading.set(true);
    this.advisoriesLoading.set(true);
    this.errorMessage.set('');
    this.withRetry(this.destinationApi.getDestinations()).subscribe({
      next: (data) => {
        this.destinations.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Destinations could not be loaded. Please try again shortly.');
        this.loading.set(false);
      },
    });
    this.withRetry(this.roadApi.getRoutes()).subscribe({
      next: (data) => {
        this.roadRoutes.set(data);
        this.roadsLoading.set(false);
      },
      error: () => this.roadsLoading.set(false),
    });
    this.withRetry(this.homeApi.getAllHotels()).subscribe({
      next: (data) => {
        this.hotels.set(data);
        this.hotelsLoading.set(false);
      },
      error: () => this.hotelsLoading.set(false),
    });
    this.withRetry(this.transportApi.fareGuide()).subscribe({
      next: (data) => {
        this.transportFares.set(data);
        this.faresLoading.set(false);
      },
      error: () => this.faresLoading.set(false),
    });
    this.withRetry(this.assistanceApi.advisories()).subscribe({
      next: (data) => {
        this.advisories.set(data);
        this.advisoriesLoading.set(false);
      },
      error: () => this.advisoriesLoading.set(false),
    });
    this.withRetry(this.assistanceApi.emergencyContacts()).subscribe({
      next: (data) => this.emergencyContacts.set(data),
      error: () => this.emergencyContacts.set([]),
    });
  }

  onSearch(event: Event) {
    this.searchText.set((event.target as HTMLInputElement).value);
  }

  // Dil wale button se jagah save hoti hai: login ho to account par,
  // guest ho to isi device par — login par dono mil jate hain (Module 8).
  isFavourite(d: Destination): boolean {
    return this.community.isDestinationSaved(d.id);
  }

  toggleFavourite(d: Destination, event: Event) {
    event.preventDefault();
    event.stopPropagation();
    this.community.toggleDestination(d.id);
  }

  openAskSafar() {
    window.dispatchEvent(new CustomEvent('safar:open-ai'));
  }

  scrollToDestinations() {
    document.getElementById('destinations')?.scrollIntoView({ behavior: 'smooth' });
  }

  // ---------- Destination card helpers ----------

  private extrasFor(d: Destination): CardExtras {
    const key = `${d.slug} ${d.name}`.toLowerCase();
    return EXTRAS.find((e) => key.includes(e.match))?.extras ?? FALLBACK_EXTRAS;
  }

  // Jahan 2048px source maujood hai wahan card par bhi hi-res WebP
  // jaata hai (768w — card ke size par retina mein bhi saaf).
  private upgradeImage(url: string): string {
    const hi: Record<string, string> = {
      '/hero.jpg': '/hero-768.webp',
      '/saif.jpg': '/saif-hi-768.webp',
      '/nathia.jpg': '/nathia-hi-768.webp',
      '/shogran.jpg': '/shogran-hi-768.webp',
    };
    return hi[url] ?? url;
  }

  imageFor(d: Destination): string {
    return this.upgradeImage(d.image_url || this.extrasFor(d).image);
  }

  // Asal rating: approved reviews ka average, warna saaf khaali halat.
  ratingFor(d: Destination): string {
    return ratingLabel(d.rating_average, d.rating_count);
  }

  metaFor(d: Destination): string {
    // Asal maloomat pehle: district, category, bulandi. Kuch na ho to
    // purana card label.
    const parts: string[] = [];
    if (d.district) parts.push(`District ${d.district.name}`);
    if (d.altitude_m) parts.push(`${d.altitude_m.toLocaleString('en-US')} m`);
    return parts.length ? parts.join(' · ') : this.extrasFor(d).meta;
  }

  priceLabelFor(d: Destination): string {
    return this.extrasFor(d).priceLabel;
  }

  // ---------- Hotel card helpers ----------

  hotelImageFor(hotel: Hotel): string {
    const own = hotelPhotos(hotel.name)[0];
    if (own) return own.src;
    if (hotel.image_url) return this.upgradeImage(hotel.image_url);
    const dest = this.destinations().find((d) => d.id === hotel.destination_id);
    return dest ? this.imageFor(dest) : '/hero-768.webp';
  }

  hotelLocationFor(hotel: Hotel): string {
    const dest = this.destinations().find((d) => d.id === hotel.destination_id);
    return dest ? `${dest.name}, Hazara` : 'Hazara Division';
  }

  destinationSlugFor(hotel: Hotel): string {
    return this.destinations().find((d) => d.id === hotel.destination_id)?.slug ?? 'naran';
  }

  // ---------- Trip planner (quick, asal engine se) ----------

  setPlanDays(event: Event) {
    const value = Number((event.target as HTMLInputElement).value);
    this.planDays.set(Math.min(15, Math.max(1, value || 1)));
  }

  setPlanTravellers(event: Event) {
    const value = Number((event.target as HTMLInputElement).value);
    this.planTravellers.set(Math.min(20, Math.max(1, value || 1)));
  }

  setPlanBudget(event: Event) {
    const value = Number((event.target as HTMLInputElement).value);
    this.planBudget.set(Math.max(0, value || 0));
  }

  buildPlan(scroll = true) {
    this.quickPlanning.set(true);
    this.quickPlanError.set('');
    this.plannerApi
      .plan({
        start_place: this.planFrom().trim() || 'Mansehra',
        destination_slug: this.planDestination(),
        days: this.planDays(),
        adults: this.planTravellers(),
        children: 0,
        budget_pkr: this.planBudget() || null,
        vehicle: 'own_car',
        travel_type: 'family',
        accommodation_level: 'standard',
      })
      .subscribe({
        next: (plan) => {
          this.quickPlan.set(plan);
          this.quickPlanning.set(false);
        },
        error: () => {
          this.quickPlanning.set(false);
          this.quickPlanError.set(
            'Your plan could not be built yet. Please try again on the planner page.',
          );
        },
      });
    if (scroll) {
      document.getElementById('planner')?.scrollIntoView({ behavior: 'smooth' });
    }
  }

  budgetLineAmount(key: string): number {
    return (
      this.quickPlan()?.budget.lines.find((line) => line.key === key)
        ?.amount ?? 0
    );
  }
}
