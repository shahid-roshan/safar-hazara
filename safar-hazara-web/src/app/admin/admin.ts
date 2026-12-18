import { Component, inject, OnInit, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { CountryNode, DestinationApi, Destination } from '../destinations/destination-api';
import {
  AdminHotel,
  HOTEL_TYPE_LABELS,
  HotelApi,
  HotelForm,
  HotelRoom,
  HotelType,
  RoomForm,
  VerificationStatus,
} from '../hotels/hotel-api';
import { AdminApi, AdminReport, Stats, DestinationForm } from './admin-api';
import { AuthApi, UserProfile } from '../auth/auth-api';
import {
  AdminTransportFare,
  AdminTransportOperator,
  FARE_TYPE_LABELS,
  FareForm,
  FareType,
  OperatorForm,
  SERVICE_TYPE_LABELS,
  ServiceType,
  TRANSPORT_STATUS_LABELS,
  TransportApi,
  TransportRequest,
  VEHICLE_TYPE_LABELS,
  VehicleType,
  fareLabel,
} from '../transport/transport-api';
import {
  RoadApi,
  RoadRoute,
  RoadSegment,
  RouteForm,
  SegmentForm,
  VehicleSuitability,
} from '../roads/road-api';
import {
  ADVISORY_TYPE_LABELS,
  Advisory,
  AdvisoryStatus,
  AdvisoryType,
  AssistanceApi,
  EMERGENCY_CATEGORY_LABELS,
  EmergencyCategory,
  EmergencyContact,
  SEVERITY_LABELS,
  Severity,
  validityLabel,
} from '../assistance/assistance-api';
import { apiErrorMessage } from '../shared/error-message';

interface ApiError {
  status?: number;
  error?: { detail?: string };
}

@Component({
  selector: 'app-admin',
  imports: [ReactiveFormsModule, DatePipe],
  templateUrl: './admin.html',
  styleUrl: './admin.css',
})
export class Admin implements OnInit {
  private adminApi = inject(AdminApi);
  private hotelApi = inject(HotelApi);
  private roadApi = inject(RoadApi);
  private transportApi = inject(TransportApi);
  private assistanceApi = inject(AssistanceApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private router = inject(Router);

  stats = signal<Stats | null>(null);
  destinations = signal<Destination[]>([]);
  hotels = signal<AdminHotel[]>([]);
  hotelOwners = signal<UserProfile[]>([]);
  roomHotel = signal<AdminHotel | null>(null);
  editingRoom = signal<number | null>(null);
  hotelTypeOptions = Object.entries(HOTEL_TYPE_LABELS).map(([value, label]) => ({
    value: value as HotelType,
    label,
  }));
  reports = signal<AdminReport[]>([]);
  geography = signal<CountryNode[]>([]);
  message = signal('');
  errorMessage = signal('');
  editingDestination = signal<number | null>(null);
  editingHotel = signal<number | null>(null);
  roadRoutes = signal<RoadRoute[]>([]);
  editingRoute = signal<number | null>(null);
  editingSegment = signal<number | null>(null);
  // Transport (Module 5): operators, fare guide aur requests.
  transportOperators = signal<AdminTransportOperator[]>([]);
  transportOwners = signal<UserProfile[]>([]);
  transportFares = signal<AdminTransportFare[]>([]);
  transportRequests = signal<TransportRequest[]>([]);
  editingOperator = signal<number | null>(null);
  editingFare = signal<number | null>(null);
  serviceTypeOptions = Object.entries(SERVICE_TYPE_LABELS).map(([value, label]) => ({
    value: value as ServiceType,
    label,
  }));
  vehicleTypeOptions = Object.entries(VEHICLE_TYPE_LABELS).map(([value, label]) => ({
    value: value as VehicleType,
    label,
  }));
  fareTypeOptions = Object.entries(FARE_TYPE_LABELS).map(([value, label]) => ({
    value: value as FareType,
    label,
  }));
  // Advisories aur emergency directory (Module 6).
  advisories = signal<Advisory[]>([]);
  emergencyContacts = signal<EmergencyContact[]>([]);
  editingAdvisory = signal<number | null>(null);
  editingContact = signal<number | null>(null);
  advisoryTypeOptions = Object.entries(ADVISORY_TYPE_LABELS).map(([value, label]) => ({
    value: value as AdvisoryType,
    label,
  }));
  severityOptions = Object.entries(SEVERITY_LABELS).map(([value, label]) => ({
    value: value as Severity,
    label,
  }));
  emergencyCategoryOptions = Object.entries(EMERGENCY_CATEGORY_LABELS).map(
    ([value, label]) => ({ value: value as EmergencyCategory, label }),
  );

  advisoryForm = new FormGroup({
    title: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(5), Validators.maxLength(180)] }),
    body: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(10), Validators.maxLength(4000)] }),
    advisory_type: new FormControl<AdvisoryType>('weather', { nonNullable: true }),
    severity: new FormControl<Severity>('warning', { nonNullable: true }),
    district_id: new FormControl('', { nonNullable: true }),
    destination_id: new FormControl('', { nonNullable: true }),
    source: new FormControl('', { nonNullable: true }),
    starts_at: new FormControl('', { nonNullable: true }),
    ends_at: new FormControl('', { nonNullable: true }),
    status: new FormControl<AdvisoryStatus>('draft', { nonNullable: true }),
  });

  contactForm = new FormGroup({
    category: new FormControl<EmergencyCategory>('hospital', { nonNullable: true }),
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    phone: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    whatsapp: new FormControl('', { nonNullable: true }),
    district_id: new FormControl('', { nonNullable: true }),
    destination_id: new FormControl('', { nonNullable: true }),
    address: new FormControl('', { nonNullable: true }),
    notes: new FormControl('', { nonNullable: true }),
    is_24h: new FormControl(false, { nonNullable: true }),
    sort_order: new FormControl('0', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    status: new FormControl<'published' | 'draft'>('published', { nonNullable: true }),
  });

  destinationForm = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    slug: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)],
    }),
    description: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(5)] }),
    latitude: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.pattern(/^-?\d+(\.\d+)?$/)] }),
    longitude: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.pattern(/^-?\d+(\.\d+)?$/)] }),
    best_season: new FormControl('', { nonNullable: true }),
    transport: new FormControl('', { nonNullable: true }),
    packing_tips: new FormControl('', { nonNullable: true }),
    local_tips: new FormControl('', { nonNullable: true }),
    image_url: new FormControl('', { nonNullable: true }),
    district_id: new FormControl('', { nonNullable: true }),
    parent_id: new FormControl('', { nonNullable: true }),
    category: new FormControl('valley', { nonNullable: true }),
    altitude_m: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    entry_fee: new FormControl('', { nonNullable: true }),
    family_suitable: new FormControl('', { nonNullable: true }),
    mobile_coverage: new FormControl('', { nonNullable: true }),
    facilities: new FormControl('', { nonNullable: true }),
    accessibility: new FormControl('', { nonNullable: true }),
    restrictions: new FormControl('', { nonNullable: true }),
    history: new FormControl('', { nonNullable: true }),
    is_featured: new FormControl(false, { nonNullable: true }),
    status: new FormControl('published', { nonNullable: true }),
  });

  districtForm = new FormGroup({
    division_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    name_ur: new FormControl('', { nonNullable: true }),
    slug: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)],
    }),
  });

  divisionForm = new FormGroup({
    province_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    name_ur: new FormControl('', { nonNullable: true }),
    slug: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)],
    }),
  });

  hotelForm = new FormGroup({
    destination_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    description: new FormControl('', { nonNullable: true }),
    price_min: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.pattern(/^\d+(\.\d+)?$/)] }),
    price_max: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.pattern(/^\d+(\.\d+)?$/)] }),
    services: new FormControl('', { nonNullable: true }),
    phone: new FormControl('', { nonNullable: true }),
    image_url: new FormControl('', { nonNullable: true }),
    hotel_type: new FormControl<HotelType>('hotel', { nonNullable: true }),
    verification_status: new FormControl<VerificationStatus>('unverified', { nonNullable: true }),
    status: new FormControl('published', { nonNullable: true }),
    owner_id: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    whatsapp: new FormControl('', { nonNullable: true }),
    address: new FormControl('', { nonNullable: true }),
    star_category: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    check_in_time: new FormControl('', { nonNullable: true }),
    check_out_time: new FormControl('', { nonNullable: true }),
    family_policy: new FormControl('', { nonNullable: true }),
    cancellation_policy: new FormControl('', { nonNullable: true }),
  });

  roomForm = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    capacity_adults: new FormControl('2', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    capacity_children: new FormControl('0', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    beds: new FormControl('', { nonNullable: true }),
    price_normal: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.pattern(/^\d+(\.\d+)?$/)] }),
    price_weekend: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    price_peak: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    amenities: new FormControl('', { nonNullable: true }),
    total_units: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    status: new FormControl('published', { nonNullable: true }),
  });

  routeForm = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    slug: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^[a-z0-9-]+$/)],
    }),
    description: new FormControl('', { nonNullable: true }),
    start_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    end_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    total_distance_km: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    is_published: new FormControl(true, { nonNullable: true }),
    sort_order: new FormControl('0', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
  });

  segmentForm = new FormGroup({
    route_id: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    sort_order: new FormControl('1', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    from_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    to_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    from_destination_id: new FormControl('', { nonNullable: true }),
    to_destination_id: new FormControl('', { nonNullable: true }),
    distance_km: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    travel_minutes: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
    altitude_from_m: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    altitude_to_m: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    vehicle_suitability: new FormControl<VehicleSuitability>('car', { nonNullable: true }),
    seasonal_note: new FormControl('', { nonNullable: true }),
    alternative_note: new FormControl('', { nonNullable: true }),
  });

  operatorForm = new FormGroup({
    name: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    driver_name: new FormControl('', { nonNullable: true }),
    service_type: new FormControl<ServiceType>('jeep_service', { nonNullable: true }),
    vehicle_type: new FormControl<VehicleType>('jeep', { nonNullable: true }),
    vehicle_model: new FormControl('', { nonNullable: true }),
    seats_capacity: new FormControl('7', { nonNullable: true, validators: [Validators.required, Validators.pattern(/^\d+$/)] }),
    base_destination_id: new FormControl('', { nonNullable: true }),
    base_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    service_areas: new FormControl('', { nonNullable: true }),
    description: new FormControl('', { nonNullable: true }),
    phone: new FormControl('', { nonNullable: true }),
    whatsapp: new FormControl('', { nonNullable: true }),
    image_url: new FormControl('', { nonNullable: true }),
    verification_status: new FormControl<VerificationStatus>('unverified', { nonNullable: true }),
    status: new FormControl('published', { nonNullable: true }),
    owner_id: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
  });

  fareForm = new FormGroup({
    operator_id: new FormControl('', { nonNullable: true }),
    from_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    to_place: new FormControl('', { nonNullable: true, validators: [Validators.required, Validators.minLength(2)] }),
    from_destination_id: new FormControl('', { nonNullable: true }),
    to_destination_id: new FormControl('', { nonNullable: true }),
    fare_min: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    fare_max: new FormControl('', { nonNullable: true, validators: [Validators.pattern(/^\d+(\.\d+)?$/)] }),
    fare_type: new FormControl<FareType>('per_vehicle', { nonNullable: true }),
    vehicle_type: new FormControl('', { nonNullable: true }),
    season_note: new FormControl('', { nonNullable: true }),
    note: new FormControl('', { nonNullable: true }),
    status: new FormControl('published', { nonNullable: true }),
    sort_order: new FormControl('0', { nonNullable: true, validators: [Validators.pattern(/^\d+$/)] }),
  });

  ngOnInit() {
    this.loadAll();
  }

  loadAll() {
    this.adminApi.stats().subscribe({
      next: (s) => this.stats.set(s),
      error: (e) => this.fail(e),
    });
    this.adminApi.getAdminDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: (e) => this.fail(e),
    });
    this.destinationApi.getGeography().subscribe({
      next: (g) => this.geography.set(g),
      error: () => this.errorMessage.set('Geography load nahi hui.'),
    });
    // Admin list mein draft aur pending hotels bhi aate hain.
    this.hotelApi.adminHotels().subscribe({
      next: (h) => {
        this.hotels.set(h);
        const current = this.roomHotel();
        if (current) {
          this.roomHotel.set(h.find((hotel) => hotel.id === current.id) ?? null);
        }
      },
      error: () => this.errorMessage.set('Server se data nahi aaya. Backend chal raha hai?'),
    });
    // Owner assign karne ke liye hotel_owner users (sirf super admin ko
    // users list milti hai; regional admin owner ID likh sakta hai).
    this.adminApi.getUsers(100, 0).subscribe({
      next: (res) => {
        this.hotelOwners.set(res.items.filter((u) => u.role === 'hotel_owner'));
        this.transportOwners.set(
          res.items.filter((u) => u.role === 'transport_operator'),
        );
      },
      error: () => {
        this.hotelOwners.set([]);
        this.transportOwners.set([]);
      },
    });
    // Transport admin list mein draft/pending operators bhi aate hain.
    this.transportApi.adminOperators().subscribe({
      next: (o) => this.transportOperators.set(o),
      error: () => this.errorMessage.set('Transport operators load nahi hue.'),
    });
    this.transportApi.adminFares().subscribe({
      next: (f) => this.transportFares.set(f),
      error: () => this.errorMessage.set('Transport fares load nahi hue.'),
    });
    this.transportApi.adminRequests().subscribe({
      next: (r) => this.transportRequests.set(r),
      error: () => this.errorMessage.set('Transport requests load nahi hueen.'),
    });
    this.roadApi.getAdminRoutes().subscribe({
      next: (r) => this.roadRoutes.set(r),
      error: (e) => this.fail(e),
    });
    this.adminApi.getReports().subscribe({
      next: (r) => this.reports.set(r),
      error: (e) => this.fail(e),
    });
    this.assistanceApi.adminAdvisories().subscribe({
      next: (a) => this.advisories.set(a),
      error: () => this.errorMessage.set('Advisories load nahi hueen.'),
    });
    this.assistanceApi.adminEmergencyContacts().subscribe({
      next: (c) => this.emergencyContacts.set(c),
      error: () => this.errorMessage.set('Emergency contacts load nahi hue.'),
    });
  }

  // 401 aaye to token khatam ho chuka hai - wapas login par bhejo
  private fail(err: ApiError) {
    if (err?.status === 401) {
      this.auth.logout();
      this.router.navigate(['/login']);
      return;
    }
    this.errorMessage.set(apiErrorMessage(err, 'Kuch ghalat ho gaya. Dobara koshish karein.'));
  }

  private done(text: string) {
    this.message.set(text);
    this.errorMessage.set('');
    this.loadAll();
  }

  // Geography ke select options: saari divisions / provinces ek list mein.
  allDivisions() {
    return this.geography().flatMap((c) =>
      c.provinces.flatMap((p) =>
        p.divisions.map((d) => ({ ...d, provinceName: p.name })),
      ),
    );
  }

  allProvinces() {
    return this.geography().flatMap((c) => c.provinces);
  }

  allDistricts() {
    return this.allDivisions().flatMap((d) =>
      d.districts.map((district) => ({ ...district, divisionName: d.name })),
    );
  }

  destinationName(id: number): string {
    return this.destinations().find((d) => d.id === id)?.name || '';
  }

  // ---------- Destinations ----------

  editDestination(d: Destination) {
    this.editingDestination.set(d.id);
    this.destinationForm.setValue({
      name: d.name,
      slug: d.slug,
      description: d.description,
      latitude: String(d.latitude),
      longitude: String(d.longitude),
      best_season: d.best_season ?? '',
      transport: d.transport ?? '',
      packing_tips: d.packing_tips ?? '',
      local_tips: d.local_tips ?? '',
      image_url: d.image_url ?? '',
      district_id: d.district ? String(d.district.id) : '',
      parent_id: d.parent ? String(d.parent.id) : '',
      category: d.category || 'valley',
      altitude_m: d.altitude_m !== null ? String(d.altitude_m) : '',
      entry_fee: d.entry_fee ?? '',
      family_suitable:
        d.family_suitable === null ? '' : d.family_suitable ? 'yes' : 'no',
      mobile_coverage: d.mobile_coverage ?? '',
      facilities: d.facilities ?? '',
      accessibility: d.accessibility ?? '',
      restrictions: d.restrictions ?? '',
      history: d.history ?? '',
      is_featured: d.is_featured,
      status: d.status || 'published',
    });
  }

  cancelDestinationEdit() {
    this.editingDestination.set(null);
    this.destinationForm.reset();
  }

  saveDestination() {
    if (this.destinationForm.invalid) {
      this.destinationForm.markAllAsTouched();
      return;
    }
    const v = this.destinationForm.getRawValue();
    const latitude = Number(v.latitude);
    const longitude = Number(v.longitude);
    if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) {
      this.errorMessage.set('Latitude -90 se 90 aur longitude -180 se 180 ke darmiyan rakhein.');
      return;
    }
    const data: DestinationForm = {
      name: v.name,
      slug: v.slug,
      description: v.description,
      latitude: Number(v.latitude),
      longitude: Number(v.longitude),
      best_season: v.best_season || null,
      transport: v.transport || null,
      packing_tips: v.packing_tips || null,
      local_tips: v.local_tips || null,
      image_url: v.image_url || null,
      district_id: v.district_id ? Number(v.district_id) : null,
      parent_id: v.parent_id ? Number(v.parent_id) : null,
      category: v.category,
      altitude_m: v.altitude_m ? Number(v.altitude_m) : null,
      history: v.history || null,
      entry_fee: v.entry_fee || null,
      accessibility: v.accessibility || null,
      family_suitable:
        v.family_suitable === '' ? null : v.family_suitable === 'yes',
      facilities: v.facilities || null,
      mobile_coverage: v.mobile_coverage || null,
      restrictions: v.restrictions || null,
      is_featured: v.is_featured,
      status: v.status,
    };
    const id = this.editingDestination();
    const request =
      id === null
        ? this.adminApi.createDestination(data)
        : this.adminApi.updateDestination(id, data);
    request.subscribe({
      next: () => {
        this.cancelDestinationEdit();
        this.done(id === null ? 'Jagah add ho gayi.' : 'Jagah update ho gayi.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteDestination(d: Destination) {
    if (!confirm(`"${d.name}" delete karein? Jagah public site se hat jayegi; record aur us ke hotels/reports mehfooz rahenge.`)) {
      return;
    }
    this.adminApi.deleteDestination(d.id).subscribe({
      next: () => this.done('Jagah delete ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  toggleDestinationStatus(d: Destination) {
    const next = d.status === 'published' ? 'draft' : 'published';
    this.adminApi.setDestinationStatus(d.id, next).subscribe({
      next: () =>
        this.done(
          next === 'published'
            ? `"${d.name}" publish ho gayi.`
            : `"${d.name}" draft ho gayi, public site se hat gayi.`,
        ),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Geography ----------

  saveDistrict() {
    if (this.districtForm.invalid) {
      this.districtForm.markAllAsTouched();
      return;
    }
    const v = this.districtForm.getRawValue();
    this.adminApi
      .createDistrict({
        division_id: Number(v.division_id),
        name: v.name,
        name_ur: v.name_ur || null,
        slug: v.slug,
      })
      .subscribe({
        next: () => {
          this.districtForm.reset();
          this.done('District add ho gaya.');
        },
        error: (e) => this.fail(e),
      });
  }

  saveDivision() {
    if (this.divisionForm.invalid) {
      this.divisionForm.markAllAsTouched();
      return;
    }
    const v = this.divisionForm.getRawValue();
    this.adminApi
      .createDivision({
        province_id: Number(v.province_id),
        name: v.name,
        name_ur: v.name_ur || null,
        slug: v.slug,
      })
      .subscribe({
        next: () => {
          this.divisionForm.reset();
          this.done('Division add ho gayi.');
        },
        error: (e) => this.fail(e),
      });
  }

  // ---------- Hotels (Module 4) ----------

  hotelTypeLabel(h: AdminHotel): string {
    return HOTEL_TYPE_LABELS[h.hotel_type] ?? 'Hotel';
  }

  editHotel(h: AdminHotel) {
    this.editingHotel.set(h.id);
    this.hotelForm.setValue({
      destination_id: String(h.destination_id),
      name: h.name,
      description: h.description ?? '',
      price_min: String(h.price_min),
      price_max: String(h.price_max),
      services: h.services ?? '',
      phone: h.phone ?? '',
      image_url: h.image_url ?? '',
      hotel_type: h.hotel_type,
      verification_status: h.verification_status,
      status: h.status,
      owner_id: h.owner_id !== null ? String(h.owner_id) : '',
      whatsapp: h.whatsapp ?? '',
      address: h.address ?? '',
      star_category: h.star_category !== null ? String(h.star_category) : '',
      check_in_time: h.check_in_time ?? '',
      check_out_time: h.check_out_time ?? '',
      family_policy: h.family_policy ?? '',
      cancellation_policy: h.cancellation_policy ?? '',
    });
  }

  cancelHotelEdit() {
    this.editingHotel.set(null);
    this.hotelForm.reset({ hotel_type: 'hotel', verification_status: 'unverified', status: 'published' });
  }

  saveHotel() {
    if (this.hotelForm.invalid) {
      this.hotelForm.markAllAsTouched();
      return;
    }
    const v = this.hotelForm.getRawValue();
    if (Number(v.price_max) < Number(v.price_min)) {
      this.errorMessage.set('Zyada qeemat kam qeemat se kam nahi ho sakti.');
      return;
    }
    const data: HotelForm = {
      destination_id: Number(v.destination_id),
      name: v.name,
      description: v.description || null,
      price_min: Number(v.price_min),
      price_max: Number(v.price_max),
      services: v.services || null,
      phone: v.phone || null,
      image_url: v.image_url || null,
      hotel_type: v.hotel_type,
      verification_status: v.verification_status,
      status: v.status,
      owner_id: v.owner_id ? Number(v.owner_id) : null,
      whatsapp: v.whatsapp || null,
      address: v.address || null,
      star_category: v.star_category ? Number(v.star_category) : null,
      latitude: this.hotels().find((h) => h.id === this.editingHotel())?.latitude ?? null,
      longitude: this.hotels().find((h) => h.id === this.editingHotel())?.longitude ?? null,
      check_in_time: v.check_in_time || null,
      check_out_time: v.check_out_time || null,
      family_policy: v.family_policy || null,
      cancellation_policy: v.cancellation_policy || null,
    };
    const id = this.editingHotel();
    const request = id === null
      ? this.hotelApi.adminCreateHotel(data)
      : this.hotelApi.adminUpdateHotel(id, data);
    request.subscribe({
      next: () => {
        this.cancelHotelEdit();
        this.done(id === null ? 'Hotel add ho gaya.' : 'Hotel update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  setVerification(h: AdminHotel, status: VerificationStatus) {
    const label = status === 'verified' ? 'verify karke publish' : status;
    if (!confirm(`"${h.name}" ko ${label} karein?`)) return;
    this.hotelApi.adminSetVerification(h.id, status).subscribe({
      next: () => this.done(`Hotel ${status} ho gaya.`),
      error: (e) => this.fail(e),
    });
  }

  deleteHotel(h: AdminHotel) {
    if (!confirm(`"${h.name}" delete karein? Public site se hat jayega; record aur booking history mehfooz rahegi.`)) {
      return;
    }
    this.hotelApi.adminDeleteHotel(h.id).subscribe({
      next: () => this.done('Hotel delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Hotel rooms (admin) ----------

  manageRooms(h: AdminHotel) {
    this.roomHotel.set(h);
    this.editingRoom.set(null);
    this.roomForm.reset({ capacity_adults: '2', capacity_children: '0', status: 'published' });
  }

  closeRooms() {
    this.roomHotel.set(null);
    this.editingRoom.set(null);
  }

  editRoom(room: HotelRoom) {
    this.editingRoom.set(room.id);
    this.roomForm.setValue({
      name: room.name,
      capacity_adults: String(room.capacity_adults),
      capacity_children: String(room.capacity_children),
      beds: room.beds ?? '',
      price_normal: String(room.price_normal),
      price_weekend: room.price_weekend !== null ? String(room.price_weekend) : '',
      price_peak: room.price_peak !== null ? String(room.price_peak) : '',
      amenities: room.amenities ?? '',
      total_units: room.total_units !== null ? String(room.total_units) : '',
      status: room.status,
    });
  }

  saveRoom() {
    const hotel = this.roomHotel();
    if (!hotel || this.roomForm.invalid) {
      this.roomForm.markAllAsTouched();
      return;
    }
    const v = this.roomForm.getRawValue();
    const data: RoomForm = {
      name: v.name,
      capacity_adults: Number(v.capacity_adults) || 2,
      capacity_children: Number(v.capacity_children) || 0,
      beds: v.beds || null,
      price_normal: Number(v.price_normal),
      price_weekend: v.price_weekend ? Number(v.price_weekend) : null,
      price_peak: v.price_peak ? Number(v.price_peak) : null,
      amenities: v.amenities || null,
      total_units: v.total_units ? Number(v.total_units) : null,
      status: v.status,
      sort_order:
        this.roomHotel()?.rooms.find((r) => r.id === this.editingRoom())?.sort_order ?? 0,
    };
    const roomId = this.editingRoom();
    const request = roomId === null
      ? this.hotelApi.adminCreateRoom(hotel.id, data)
      : this.hotelApi.adminUpdateRoom(hotel.id, roomId, data);
    request.subscribe({
      next: () => {
        this.editingRoom.set(null);
        this.roomForm.reset({ capacity_adults: '2', capacity_children: '0', status: 'published' });
        this.done(roomId === null ? 'Kamra add ho gaya.' : 'Kamra update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteRoom(room: HotelRoom) {
    const hotel = this.roomHotel();
    if (!hotel) return;
    if (!confirm(`"${room.name}" delete karein?`)) return;
    this.hotelApi.adminDeleteRoom(hotel.id, room.id).subscribe({
      next: () => this.done('Kamra delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Routes aur segments (Module 3) ----------

  editRoute(r: RoadRoute) {
    this.editingRoute.set(r.id);
    this.routeForm.setValue({
      name: r.name,
      slug: r.slug,
      description: r.description ?? '',
      start_place: r.start_place,
      end_place: r.end_place,
      total_distance_km: r.total_distance_km !== null ? String(r.total_distance_km) : '',
      is_published: r.is_published,
      sort_order: String(r.sort_order),
    });
  }

  cancelRouteEdit() {
    this.editingRoute.set(null);
    this.routeForm.reset({ is_published: true, sort_order: '0' });
  }

  saveRoute() {
    if (this.routeForm.invalid) {
      this.routeForm.markAllAsTouched();
      return;
    }
    const v = this.routeForm.getRawValue();
    const data: RouteForm = {
      name: v.name,
      slug: v.slug,
      description: v.description || null,
      start_place: v.start_place,
      end_place: v.end_place,
      total_distance_km: v.total_distance_km ? Number(v.total_distance_km) : null,
      is_published: v.is_published,
      sort_order: Number(v.sort_order) || 0,
    };
    const id = this.editingRoute();
    const request =
      id === null ? this.roadApi.createRoute(data) : this.roadApi.updateRoute(id, data);
    request.subscribe({
      next: () => {
        this.cancelRouteEdit();
        this.done(id === null ? 'Route add ho gaya.' : 'Route update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteRoute(r: RoadRoute) {
    if (!confirm(`"${r.name}" delete karein? Reports wala route delete nahi hoga, pehle unpublish karein.`)) {
      return;
    }
    this.roadApi.deleteRoute(r.id).subscribe({
      next: () => this.done('Route delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  editSegment(route: RoadRoute, segment: RoadSegment) {
    this.editingSegment.set(segment.id);
    const destinationId = (slug: string | null) =>
      slug ? String(this.destinations().find((d) => d.slug === slug)?.id ?? '') : '';
    this.segmentForm.setValue({
      route_id: String(route.id),
      sort_order: String(segment.sort_order),
      from_place: segment.from_place,
      to_place: segment.to_place,
      from_destination_id: destinationId(segment.from_destination_slug),
      to_destination_id: destinationId(segment.to_destination_slug),
      distance_km: segment.distance_km !== null ? String(segment.distance_km) : '',
      travel_minutes: segment.travel_minutes !== null ? String(segment.travel_minutes) : '',
      altitude_from_m: segment.altitude_from_m !== null ? String(segment.altitude_from_m) : '',
      altitude_to_m: segment.altitude_to_m !== null ? String(segment.altitude_to_m) : '',
      vehicle_suitability: segment.vehicle_suitability,
      seasonal_note: segment.seasonal_note ?? '',
      alternative_note: segment.alternative_note ?? '',
    });
  }

  cancelSegmentEdit() {
    this.editingSegment.set(null);
    this.segmentForm.reset({ sort_order: '1', vehicle_suitability: 'car' });
  }

  saveSegment() {
    if (this.segmentForm.invalid) {
      this.segmentForm.markAllAsTouched();
      return;
    }
    const v = this.segmentForm.getRawValue();
    const num = (value: string) => (value ? Number(value) : null);
    const data: SegmentForm = {
      sort_order: Number(v.sort_order) || 0,
      from_place: v.from_place,
      to_place: v.to_place,
      from_destination_id: num(v.from_destination_id),
      to_destination_id: num(v.to_destination_id),
      distance_km: num(v.distance_km),
      travel_minutes: num(v.travel_minutes),
      altitude_from_m: num(v.altitude_from_m),
      altitude_to_m: num(v.altitude_to_m),
      vehicle_suitability: v.vehicle_suitability,
      seasonal_note: v.seasonal_note || null,
      alternative_note: v.alternative_note || null,
    };
    const id = this.editingSegment();
    const request =
      id === null
        ? this.roadApi.createSegment(Number(v.route_id), data)
        : this.roadApi.updateSegment(id, data);
    request.subscribe({
      next: () => {
        this.cancelSegmentEdit();
        this.done(id === null ? 'Segment add ho gaya.' : 'Segment update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteSegment(segment: RoadSegment) {
    if (!confirm(`"${segment.from_place} → ${segment.to_place}" delete karein? Reports wala hissa delete nahi hoga.`)) {
      return;
    }
    this.roadApi.deleteSegment(segment.id).subscribe({
      next: () => this.done('Segment delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Reports ----------

  deleteReport(r: AdminReport) {
    if (!confirm('Yeh road report delete karein?')) {
      return;
    }
    this.adminApi.deleteReport(r.id).subscribe({
      next: () => this.done('Report delete ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Transport (Module 5) ----------

  operatorLabel(o: AdminTransportOperator): string {
    return SERVICE_TYPE_LABELS[o.service_type] ?? 'Transport';
  }

  operatorVehicleLabel(o: AdminTransportOperator): string {
    return VEHICLE_TYPE_LABELS[o.vehicle_type] ?? o.vehicle_type;
  }

  fareText(f: AdminTransportFare): string {
    return fareLabel(f);
  }

  transportStatusLabel(r: TransportRequest): string {
    return TRANSPORT_STATUS_LABELS[r.status];
  }

  editOperator(o: AdminTransportOperator) {
    this.editingOperator.set(o.id);
    this.operatorForm.setValue({
      name: o.name,
      driver_name: o.driver_name ?? '',
      service_type: o.service_type,
      vehicle_type: o.vehicle_type,
      vehicle_model: o.vehicle_model ?? '',
      seats_capacity: String(o.seats_capacity),
      base_destination_id: o.base_destination_id ? String(o.base_destination_id) : '',
      base_place: o.base_place,
      service_areas: o.service_areas ?? '',
      description: o.description ?? '',
      phone: o.phone ?? '',
      whatsapp: o.whatsapp ?? '',
      image_url: o.image_url ?? '',
      verification_status: o.verification_status,
      status: o.status,
      owner_id: o.owner_id ? String(o.owner_id) : '',
    });
    document.getElementById('operator-form')?.scrollIntoView({ behavior: 'smooth' });
  }

  cancelOperatorEdit() {
    this.editingOperator.set(null);
    this.operatorForm.reset({
      service_type: 'jeep_service',
      vehicle_type: 'jeep',
      seats_capacity: '7',
      verification_status: 'unverified',
      status: 'published',
    });
  }

  saveOperator() {
    if (this.operatorForm.invalid) {
      this.operatorForm.markAllAsTouched();
      return;
    }
    const v = this.operatorForm.getRawValue();
    const data: OperatorForm = {
      name: v.name,
      driver_name: v.driver_name || null,
      service_type: v.service_type,
      vehicle_type: v.vehicle_type,
      vehicle_model: v.vehicle_model || null,
      seats_capacity: Number(v.seats_capacity),
      base_destination_id: v.base_destination_id ? Number(v.base_destination_id) : null,
      base_place: v.base_place,
      service_areas: v.service_areas || null,
      description: v.description || null,
      phone: v.phone || null,
      whatsapp: v.whatsapp || null,
      image_url: v.image_url || null,
      verification_status: v.verification_status,
      status: v.status,
      owner_id: v.owner_id ? Number(v.owner_id) : null,
    };
    const id = this.editingOperator();
    const request = id === null
      ? this.transportApi.adminCreateOperator(data)
      : this.transportApi.adminUpdateOperator(id, data);
    request.subscribe({
      next: () => {
        this.cancelOperatorEdit();
        this.done(id === null ? 'Operator add ho gaya.' : 'Operator update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  setOperatorVerification(o: AdminTransportOperator, status: VerificationStatus) {
    const label = status === 'verified' ? 'verify karke publish' : status;
    if (!confirm(`"${o.name}" ko ${label} karein?`)) return;
    this.transportApi.adminSetVerification(o.id, status).subscribe({
      next: () => this.done(`Operator ${status} ho gaya.`),
      error: (e) => this.fail(e),
    });
  }

  deleteOperator(o: AdminTransportOperator) {
    if (!confirm(`"${o.name}" delete karein? Public directory se hat jayega; record aur request history mehfooz rahegi.`)) {
      return;
    }
    this.transportApi.adminDeleteOperator(o.id).subscribe({
      next: () => this.done('Operator delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  editFare(f: AdminTransportFare) {
    this.editingFare.set(f.id);
    this.fareForm.setValue({
      operator_id: f.operator_id ? String(f.operator_id) : '',
      from_place: f.from_place,
      to_place: f.to_place,
      from_destination_id: f.from_destination ? String(f.from_destination.id) : '',
      to_destination_id: f.to_destination ? String(f.to_destination.id) : '',
      fare_min: f.fare_min !== null ? String(f.fare_min) : '',
      fare_max: f.fare_max !== null ? String(f.fare_max) : '',
      fare_type: f.fare_type,
      vehicle_type: f.vehicle_type ?? '',
      season_note: f.season_note ?? '',
      note: f.note ?? '',
      status: f.status,
      sort_order: String(f.sort_order),
    });
    document.getElementById('fare-form')?.scrollIntoView({ behavior: 'smooth' });
  }

  cancelFareEdit() {
    this.editingFare.set(null);
    this.fareForm.reset({ fare_type: 'per_vehicle', status: 'published', sort_order: '0' });
  }

  saveFare() {
    if (this.fareForm.invalid) {
      this.fareForm.markAllAsTouched();
      return;
    }
    const v = this.fareForm.getRawValue();
    if (v.fare_min && v.fare_max && Number(v.fare_max) < Number(v.fare_min)) {
      this.errorMessage.set('Zyada kiraya kam kiraye se kam nahi ho sakta.');
      return;
    }
    const data: FareForm = {
      operator_id: v.operator_id ? Number(v.operator_id) : null,
      from_place: v.from_place,
      to_place: v.to_place,
      from_destination_id: v.from_destination_id ? Number(v.from_destination_id) : null,
      to_destination_id: v.to_destination_id ? Number(v.to_destination_id) : null,
      fare_min: v.fare_min ? Number(v.fare_min) : null,
      fare_max: v.fare_max ? Number(v.fare_max) : null,
      fare_type: v.fare_type,
      vehicle_type: (v.vehicle_type || null) as VehicleType | null,
      season_note: v.season_note || null,
      note: v.note || null,
      status: v.status,
      sort_order: Number(v.sort_order) || 0,
    };
    const id = this.editingFare();
    const request = id === null
      ? this.transportApi.adminCreateFare(data)
      : this.transportApi.adminUpdateFare(id, data);
    request.subscribe({
      next: () => {
        this.cancelFareEdit();
        this.done(id === null ? 'Fare add ho gaya.' : 'Fare update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteFare(f: AdminTransportFare) {
    if (!confirm(`"${f.from_place} → ${f.to_place}" fare delete karein?`)) return;
    this.transportApi.adminDeleteFare(f.id).subscribe({
      next: () => this.done('Fare delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  decideTransportRequest(r: TransportRequest, status: 'confirmed' | 'rejected' | 'cancelled') {
    const labels = { confirmed: 'confirm', rejected: 'reject', cancelled: 'cancel' };
    const note = prompt(
      `${r.guest_name} ki transport request ${labels[status]} karein?\nMusafir ke liye note (ikhtiyari):`,
      '',
    );
    if (note === null) return;
    this.transportApi.adminDecideRequest(r.id, status, note.trim() || undefined).subscribe({
      next: () => this.done(`Transport request ${labels[status]} ho gayi.`),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Advisories (Module 6) ----------

  advisoryTypeLabel(a: Advisory): string {
    return ADVISORY_TYPE_LABELS[a.advisory_type];
  }

  severityLabel(a: Advisory): string {
    return SEVERITY_LABELS[a.severity];
  }

  advisoryValidity(a: Advisory): string {
    return a.is_active ? validityLabel(a) : a.status;
  }

  private toLocalInput(iso: string | null): string {
    if (!iso) return '';
    const date = new Date(iso);
    const pad = (n: number) => String(n).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  editAdvisory(a: Advisory) {
    this.editingAdvisory.set(a.id);
    this.advisoryForm.setValue({
      title: a.title,
      body: a.body,
      advisory_type: a.advisory_type,
      severity: a.severity,
      district_id: a.district ? String(a.district.id) : '',
      destination_id: a.destination ? String(a.destination.id) : '',
      source: a.source ?? '',
      starts_at: this.toLocalInput(a.starts_at),
      ends_at: this.toLocalInput(a.ends_at),
      status: a.status,
    });
    document.getElementById('advisory-form')?.scrollIntoView({ behavior: 'smooth' });
  }

  cancelAdvisoryEdit() {
    this.editingAdvisory.set(null);
    this.advisoryForm.reset({
      title: '', body: '', advisory_type: 'weather', severity: 'warning',
      district_id: '', destination_id: '', source: '', starts_at: '', ends_at: '',
      status: 'draft',
    });
  }

  saveAdvisory() {
    if (this.advisoryForm.invalid) {
      this.errorMessage.set('Advisory ka title (kam se kam 5) aur tafseel (kam se kam 10 haroof) lazmi hai.');
      return;
    }
    const v = this.advisoryForm.getRawValue();
    if (v.starts_at && v.ends_at && new Date(v.ends_at) <= new Date(v.starts_at)) {
      this.errorMessage.set('Muddat ka aakhir shuru se baad rakhein.');
      return;
    }
    const data = {
      title: v.title.trim(),
      body: v.body.trim(),
      advisory_type: v.advisory_type,
      severity: v.severity,
      district_id: v.district_id ? Number(v.district_id) : null,
      destination_id: v.destination_id ? Number(v.destination_id) : null,
      source: v.source.trim() || null,
      starts_at: v.starts_at ? new Date(v.starts_at).toISOString() : null,
      ends_at: v.ends_at ? new Date(v.ends_at).toISOString() : null,
      status: v.status,
    };
    const id = this.editingAdvisory();
    const request = id === null
      ? this.assistanceApi.createAdvisory(data)
      : this.assistanceApi.updateAdvisory(id, data);
    request.subscribe({
      next: () => {
        this.cancelAdvisoryEdit();
        this.done(id === null ? 'Advisory save ho gayi.' : 'Advisory update ho gayi.');
      },
      error: (e) => this.fail(e),
    });
  }

  publishAdvisory(a: Advisory) {
    this.assistanceApi.publishAdvisory(a.id).subscribe({
      next: () => this.done('Advisory publish ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  archiveAdvisory(a: Advisory) {
    if (!confirm(`"${a.title}" archive karein? Ye public se hat jayegi.`)) return;
    this.assistanceApi.archiveAdvisory(a.id).subscribe({
      next: () => this.done('Advisory archive ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  deleteAdvisory(a: Advisory) {
    if (!confirm(`"${a.title}" delete karein?`)) return;
    this.assistanceApi.deleteAdvisory(a.id).subscribe({
      next: () => this.done('Advisory delete ho gayi.'),
      error: (e) => this.fail(e),
    });
  }

  // ---------- Emergency contacts (Module 6) ----------

  contactCategoryLabel(c: EmergencyContact): string {
    return EMERGENCY_CATEGORY_LABELS[c.category];
  }

  editContact(c: EmergencyContact) {
    this.editingContact.set(c.id);
    this.contactForm.setValue({
      category: c.category,
      name: c.name,
      phone: c.phone,
      whatsapp: c.whatsapp ?? '',
      district_id: c.district ? String(c.district.id) : '',
      destination_id: c.destination ? String(c.destination.id) : '',
      address: c.address ?? '',
      notes: c.notes ?? '',
      is_24h: c.is_24h,
      sort_order: String(c.sort_order),
      status: c.status,
    });
    document.getElementById('contact-form')?.scrollIntoView({ behavior: 'smooth' });
  }

  cancelContactEdit() {
    this.editingContact.set(null);
    this.contactForm.reset({
      category: 'hospital', name: '', phone: '', whatsapp: '', district_id: '',
      destination_id: '', address: '', notes: '', is_24h: false,
      sort_order: '0', status: 'published',
    });
  }

  saveContact() {
    if (this.contactForm.invalid) {
      this.errorMessage.set('Contact ka naam aur phone lazmi hai. Number tasdeeq karke likhein.');
      return;
    }
    const v = this.contactForm.getRawValue();
    const data = {
      category: v.category,
      name: v.name.trim(),
      phone: v.phone.trim(),
      whatsapp: v.whatsapp.trim() || null,
      district_id: v.district_id ? Number(v.district_id) : null,
      destination_id: v.destination_id ? Number(v.destination_id) : null,
      address: v.address.trim() || null,
      notes: v.notes.trim() || null,
      is_24h: v.is_24h,
      sort_order: Number(v.sort_order) || 0,
      status: v.status,
    };
    const id = this.editingContact();
    const request = id === null
      ? this.assistanceApi.createEmergencyContact(data)
      : this.assistanceApi.updateEmergencyContact(id, data);
    request.subscribe({
      next: () => {
        this.cancelContactEdit();
        this.done(id === null ? 'Emergency contact add ho gaya.' : 'Emergency contact update ho gaya.');
      },
      error: (e) => this.fail(e),
    });
  }

  deleteContact(c: EmergencyContact) {
    if (!confirm(`"${c.name} (${c.phone})" directory se delete karein?`)) return;
    this.assistanceApi.deleteEmergencyContact(c.id).subscribe({
      next: () => this.done('Emergency contact delete ho gaya.'),
      error: (e) => this.fail(e),
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigate(['/']);
  }
}
