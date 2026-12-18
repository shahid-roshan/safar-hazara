import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { Destination, DestinationApi } from '../destinations/destination-api';
import { TransportRequestForm } from './request-form';
import {
  SERVICE_TYPE_LABELS,
  ServiceType,
  TransportApi,
  TransportFare,
  TransportOperator,
  VEHICLE_TYPE_LABELS,
  VehicleType,
  fareLabel,
  operatorBase,
  whatsappLink,
} from './transport-api';
import { Icon } from '../shared/icon';
import { NotificationBell } from '../community/notification-bell';

// Transport page: fare guide (takreeban kiraye), asal registered
// operators ki directory aur transport request form. Jab tak asal
// operator register nahi karta, directory khaali rehti hai aur page
// fare guide + aam request se mukammal lagta hai — farzi operator
// kabhi nahi dikhaya jata.

@Component({
  selector: 'app-transport',
  imports: [Icon, RouterLink, TransportRequestForm, NotificationBell],
  templateUrl: './transport.html',
  styleUrls: ['../hotels/hotels-shared.css', './transport.css'],
})
export class Transport implements OnInit, OnDestroy {
  private transportApi = inject(TransportApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private route = inject(ActivatedRoute);

  currentUser = this.auth.currentUser;
  operators = signal<TransportOperator[]>([]);
  total = signal(0);
  fares = signal<TransportFare[]>([]);
  destinations = signal<Destination[]>([]);
  loading = signal(true);
  faresLoading = signal(true);
  errorMessage = signal('');
  faresError = signal('');

  search = signal('');
  base = signal('');
  district = signal('');
  vehicleType = signal('');
  serviceType = signal('');
  verifiedOnly = signal(false);
  sort = signal('recommended');
  fareSearch = signal('');

  // Destination page se aayein to request form mein jagah pehle se bhari ho.
  requestFrom = signal('');
  requestTo = signal('');

  vehicleOptions = Object.entries(VEHICLE_TYPE_LABELS).map(([value, label]) => ({
    value: value as VehicleType,
    label,
  }));
  serviceOptions = Object.entries(SERVICE_TYPE_LABELS).map(([value, label]) => ({
    value: value as ServiceType,
    label,
  }));

  districts = computed(() => {
    const seen = new Map<string, string>();
    for (const place of this.destinations()) {
      if (place.district) seen.set(place.district.slug, place.district.name);
    }
    return [...seen.entries()].map(([slug, name]) => ({ slug, name }));
  });

  isOperator = computed(() => this.currentUser()?.role === 'transport_operator');

  ngOnInit() {
    const params = this.route.snapshot.queryParamMap;
    if (params.get('base')) this.base.set(params.get('base')!);
    if (params.get('from')) this.requestFrom.set(params.get('from')!);
    if (params.get('to')) this.requestTo.set(params.get('to')!);
    this.destinationApi.getDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: () => undefined,
    });
    this.loadOperators();
    this.loadFares();
  }

  private operatorsSequence = 0;
  private faresSequence = 0;

  ngOnDestroy() {
    if (this.searchTimer) clearTimeout(this.searchTimer);
    if (this.fareSearchTimer) clearTimeout(this.fareSearchTimer);
  }

  loadOperators() {
    const sequence = ++this.operatorsSequence;
    this.loading.set(true);
    this.errorMessage.set('');
    this.transportApi
      .listOperators({
        base: this.base() || undefined,
        district: this.district() || undefined,
        vehicle_type: this.vehicleType() || undefined,
        service_type: this.serviceType() || undefined,
        verified: this.verifiedOnly() ? true : undefined,
        search: this.search().trim() || undefined,
        sort: this.sort(),
        limit: 60,
      })
      .subscribe({
        next: (res) => {
          if (sequence !== this.operatorsSequence) return;
          this.operators.set(res.items);
          this.total.set(res.total);
          this.loading.set(false);
        },
        error: () => {
          if (sequence !== this.operatorsSequence) return;
          this.loading.set(false);
          this.errorMessage.set('Operators could not be loaded. The server could not be reached.');
        },
      });
  }

  loadFares() {
    const sequence = ++this.faresSequence;
    this.faresLoading.set(true);
    this.faresError.set('');
    this.transportApi
      .fareGuide({ search: this.fareSearch().trim() || undefined })
      .subscribe({
        next: (fares) => {
          if (sequence !== this.faresSequence) return;
          this.fares.set(fares);
          this.faresLoading.set(false);
        },
        error: () => {
          if (sequence !== this.faresSequence) return;
          this.faresLoading.set(false);
          this.faresError.set('The fare guide could not be loaded.');
        },
      });
  }

  private searchTimer: ReturnType<typeof setTimeout> | null = null;
  private fareSearchTimer: ReturnType<typeof setTimeout> | null = null;

  onSearch(event: Event) {
    this.search.set((event.target as HTMLInputElement).value);
    if (this.searchTimer) clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => this.loadOperators(), 350);
  }

  onFareSearch(event: Event) {
    this.fareSearch.set((event.target as HTMLInputElement).value);
    if (this.fareSearchTimer) clearTimeout(this.fareSearchTimer);
    this.fareSearchTimer = setTimeout(() => this.loadFares(), 350);
  }

  onBase(event: Event) {
    this.base.set((event.target as HTMLSelectElement).value);
    this.loadOperators();
  }

  onDistrict(event: Event) {
    this.district.set((event.target as HTMLSelectElement).value);
    this.loadOperators();
  }

  onVehicle(event: Event) {
    this.vehicleType.set((event.target as HTMLSelectElement).value);
    this.loadOperators();
  }

  onService(event: Event) {
    this.serviceType.set((event.target as HTMLSelectElement).value);
    this.loadOperators();
  }

  onVerified(event: Event) {
    this.verifiedOnly.set((event.target as HTMLInputElement).checked);
    this.loadOperators();
  }

  onSort(event: Event) {
    this.sort.set((event.target as HTMLSelectElement).value);
    this.loadOperators();
  }

  clearFilters() {
    this.search.set('');
    this.base.set('');
    this.district.set('');
    this.vehicleType.set('');
    this.serviceType.set('');
    this.verifiedOnly.set(false);
    this.sort.set('recommended');
    this.loadOperators();
  }

  serviceLabel(operator: TransportOperator): string {
    return SERVICE_TYPE_LABELS[operator.service_type] ?? 'Transport';
  }

  vehicleLabel(operator: TransportOperator): string {
    return VEHICLE_TYPE_LABELS[operator.vehicle_type] ?? operator.vehicle_type;
  }

  fareVehicleLabel(fare: TransportFare): string {
    return fare.vehicle_type ? VEHICLE_TYPE_LABELS[fare.vehicle_type] : '';
  }

  baseLabel(operator: TransportOperator): string {
    return operatorBase(operator);
  }

  areasList(operator: TransportOperator): string[] {
    return (operator.service_areas ?? '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .slice(0, 5);
  }

  fareText(fare: TransportFare): string {
    return fareLabel(fare);
  }

  whatsappFor(operator: TransportOperator): string {
    return whatsappLink(
      operator.whatsapp!,
      `Hello, I am contacting you through Safar Hazara. I need a vehicle from ${operator.base_place}.`,
    );
  }

  // Fare guide ki row se seedha request form bharna.
  requestForFare(fare: TransportFare) {
    this.requestFrom.set(fare.from_place);
    this.requestTo.set(fare.to_place);
    document.getElementById('request')?.scrollIntoView({ behavior: 'smooth' });
  }
}
