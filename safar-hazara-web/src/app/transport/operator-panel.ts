import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { Destination, DestinationApi } from '../destinations/destination-api';
import {
  FARE_TYPE_LABELS,
  FareForm,
  FareType,
  OperatorForm,
  SERVICE_TYPE_LABELS,
  ServiceType,
  TRANSPORT_STATUS_LABELS,
  TransportApi,
  TransportFare,
  TransportOperatorDetail,
  TransportRequest,
  TransportRequestStatus,
  VEHICLE_TYPE_LABELS,
  VehicleType,
  fareLabel,
} from './transport-api';
import { Icon } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';

// Transport operator ka panel: sirf apna profile, apni fares aur apni
// requests. Dusre operator ka data yahan nazar hi nahi aata — backend
// har request par ownership check karta hai. Naya profile admin ki
// verification ke baad public directory mein aata hai.
@Component({
  selector: 'app-operator-panel',
  imports: [Icon, RouterLink, DatePipe, ReactiveFormsModule],
  templateUrl: './operator-panel.html',
  styleUrls: ['../hotels/hotels-shared.css', '../hotels/owner-hotels.css'],
})
export class OperatorPanel implements OnInit {
  private transportApi = inject(TransportApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private router = inject(Router);

  currentUser = this.auth.currentUser;
  operators = signal<TransportOperatorDetail[]>([]);
  destinations = signal<Destination[]>([]);
  requests = signal<TransportRequest[]>([]);
  requestFilter = signal<TransportRequestStatus | ''>('');
  loading = signal(true);
  errorMessage = signal('');
  notice = signal('');

  editingOperator = signal<number | null>(null);
  showOperatorForm = signal(false);
  savingOperator = signal(false);
  fareOperatorId = signal<number | null>(null);
  editingFare = signal<number | null>(null);
  savingFare = signal(false);
  deciding = signal<number | null>(null);

  serviceOptions = Object.entries(SERVICE_TYPE_LABELS).map(([value, label]) => ({
    value: value as ServiceType,
    label,
  }));
  vehicleOptions = Object.entries(VEHICLE_TYPE_LABELS).map(([value, label]) => ({
    value: value as VehicleType,
    label,
  }));
  fareTypeOptions = Object.entries(FARE_TYPE_LABELS).map(([value, label]) => ({
    value: value as FareType,
    label,
  }));

  pendingCount = computed(
    () => this.requests().filter((r) => r.status === 'pending').length,
  );

  operatorForm = new FormGroup({
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    driver_name: new FormControl('', { nonNullable: true }),
    service_type: new FormControl<ServiceType>('jeep_service', { nonNullable: true }),
    vehicle_type: new FormControl<VehicleType>('jeep', { nonNullable: true }),
    vehicle_model: new FormControl('', { nonNullable: true }),
    seats_capacity: new FormControl(7, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1), Validators.max(60)],
    }),
    base_destination_id: new FormControl<number | null>(null),
    base_place: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    service_areas: new FormControl('', { nonNullable: true }),
    description: new FormControl('', { nonNullable: true }),
    phone: new FormControl('', { nonNullable: true }),
    whatsapp: new FormControl('', { nonNullable: true }),
  });

  fareForm = new FormGroup({
    from_place: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    to_place: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    from_destination_id: new FormControl<number | null>(null),
    to_destination_id: new FormControl<number | null>(null),
    fare_min: new FormControl<number | null>(null, [Validators.min(0)]),
    fare_max: new FormControl<number | null>(null, [Validators.min(0)]),
    fare_type: new FormControl<FareType>('per_vehicle', { nonNullable: true }),
    vehicle_type: new FormControl<string>('', { nonNullable: true }),
    season_note: new FormControl('', { nonNullable: true }),
    note: new FormControl('', { nonNullable: true }),
    status: new FormControl('published', { nonNullable: true }),
  });

  ngOnInit() {
    this.destinationApi.getDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: () => undefined,
    });
    this.load();
  }

  load() {
    this.loading.set(true);
    this.errorMessage.set('');
    this.transportApi.ownOperators().subscribe({
      next: (operators) => {
        this.operators.set(operators);
        this.loading.set(false);
      },
      error: (e) => {
        this.loading.set(false);
        this.errorMessage.set(apiErrorMessage(e, 'The profile could not be loaded.'));
      },
    });
    this.loadRequests();
  }

  loadRequests() {
    const filter = this.requestFilter();
    this.transportApi.operatorRequests(filter || undefined).subscribe({
      next: (r) => this.requests.set(r),
      error: () => this.errorMessage.set('Requests could not be loaded.'),
    });
  }

  onRequestFilter(event: Event) {
    this.requestFilter.set(
      (event.target as HTMLSelectElement).value as TransportRequestStatus | '',
    );
    this.loadRequests();
  }

  serviceLabel(operator: TransportOperatorDetail): string {
    return SERVICE_TYPE_LABELS[operator.service_type] ?? 'Transport';
  }

  vehicleLabel(operator: TransportOperatorDetail): string {
    return VEHICLE_TYPE_LABELS[operator.vehicle_type] ?? operator.vehicle_type;
  }

  statusLabel(status: TransportRequestStatus): string {
    return TRANSPORT_STATUS_LABELS[status];
  }

  fareText(fare: TransportFare): string {
    return fareLabel(fare);
  }

  estimateText(req: TransportRequest): string {
    return fareLabel({
      fare_min: req.fare_estimate_min,
      fare_max: req.fare_estimate_max,
      fare_type: req.fare_type,
    });
  }

  private done(message: string) {
    this.notice.set(message);
    this.load();
  }

  // ---------- Profile add / edit / delete ----------

  newOperator() {
    this.editingOperator.set(null);
    this.operatorForm.reset({ service_type: 'jeep_service', vehicle_type: 'jeep', seats_capacity: 7 });
    this.showOperatorForm.set(true);
  }

  editOperator(operator: TransportOperatorDetail) {
    this.editingOperator.set(operator.id);
    this.operatorForm.setValue({
      name: operator.name,
      driver_name: operator.driver_name ?? '',
      service_type: operator.service_type,
      vehicle_type: operator.vehicle_type,
      vehicle_model: operator.vehicle_model ?? '',
      seats_capacity: operator.seats_capacity,
      base_destination_id: operator.base_destination_id,
      base_place: operator.base_place,
      service_areas: operator.service_areas ?? '',
      description: operator.description ?? '',
      phone: operator.phone ?? '',
      whatsapp: operator.whatsapp ?? '',
    });
    this.showOperatorForm.set(true);
    document.getElementById('operator-form')?.scrollIntoView({ behavior: 'smooth' });
  }

  cancelOperatorForm() {
    this.showOperatorForm.set(false);
    this.editingOperator.set(null);
  }

  saveOperator() {
    if (this.savingOperator()) return;
    if (this.operatorForm.invalid) {
      this.operatorForm.markAllAsTouched();
      return;
    }
    const v = this.operatorForm.getRawValue();
    const data: OperatorForm = {
      name: v.name.trim(),
      driver_name: v.driver_name.trim() || null,
      service_type: v.service_type,
      vehicle_type: v.vehicle_type,
      vehicle_model: v.vehicle_model.trim() || null,
      seats_capacity: v.seats_capacity,
      base_destination_id: v.base_destination_id,
      base_place: v.base_place.trim(),
      service_areas: v.service_areas.trim() || null,
      description: v.description.trim() || null,
      phone: v.phone.trim() || null,
      whatsapp: v.whatsapp.trim() || null,
      image_url:
        this.operators().find((o) => o.id === this.editingOperator())?.image_url ?? null,
    };
    const id = this.editingOperator();
    this.savingOperator.set(true);
    const request =
      id === null
        ? this.transportApi.createOwnOperator(data)
        : this.transportApi.updateOwnOperator(id, data);
    request.subscribe({
      next: () => {
        this.savingOperator.set(false);
        this.cancelOperatorForm();
        this.done(
          id === null
            ? 'Profile added. An admin will verify and publish it, then it will appear in the public directory.'
            : 'Profile updated.',
        );
      },
      error: (e) => {
        this.savingOperator.set(false);
        this.errorMessage.set(apiErrorMessage(e, 'The profile could not be saved.'));
      },
    });
  }

  deleteOperator(operator: TransportOperatorDetail) {
    if (
      !confirm(
        `Delete the "${operator.name}" profile? It will be removed from the public directory, and past requests will be kept safe.`,
      )
    ) {
      return;
    }
    this.transportApi.deleteOwnOperator(operator.id).subscribe({
      next: () => this.done('Profile deleted.'),
      error: (e) => this.errorMessage.set(apiErrorMessage(e, 'The profile could not be deleted.')),
    });
  }

  // ---------- Fares ----------

  newFare(operator: TransportOperatorDetail) {
    this.fareOperatorId.set(operator.id);
    this.editingFare.set(null);
    this.fareForm.reset({ fare_type: 'per_vehicle', status: 'published', vehicle_type: '' });
    this.fareForm.patchValue({ from_place: operator.base_place });
  }

  editFare(operator: TransportOperatorDetail, fare: TransportFare) {
    this.fareOperatorId.set(operator.id);
    this.editingFare.set(fare.id);
    this.fareForm.setValue({
      from_place: fare.from_place,
      to_place: fare.to_place,
      from_destination_id: fare.from_destination?.id ?? null,
      to_destination_id: fare.to_destination?.id ?? null,
      fare_min: fare.fare_min,
      fare_max: fare.fare_max,
      fare_type: fare.fare_type,
      vehicle_type: fare.vehicle_type ?? '',
      season_note: fare.season_note ?? '',
      note: fare.note ?? '',
      status: fare.status,
    });
  }

  cancelFareForm() {
    this.fareOperatorId.set(null);
    this.editingFare.set(null);
  }

  saveFare() {
    if (this.savingFare()) return;
    const operatorId = this.fareOperatorId();
    if (operatorId === null || this.fareForm.invalid) {
      this.fareForm.markAllAsTouched();
      return;
    }
    const v = this.fareForm.getRawValue();
    if (v.fare_min !== null && v.fare_max !== null && v.fare_max < v.fare_min) {
      this.errorMessage.set('The maximum fare cannot be lower than the minimum fare.');
      return;
    }
    const data: FareForm = {
      from_place: v.from_place.trim(),
      to_place: v.to_place.trim(),
      from_destination_id: v.from_destination_id,
      to_destination_id: v.to_destination_id,
      fare_min: v.fare_min,
      fare_max: v.fare_max,
      fare_type: v.fare_type,
      vehicle_type: (v.vehicle_type || null) as VehicleType | null,
      season_note: v.season_note.trim() || null,
      note: v.note.trim() || null,
      status: v.status,
      sort_order:
        this.operators()
          .flatMap((o) => o.fares)
          .find((f) => f.id === this.editingFare())?.sort_order ?? 0,
    };
    const fareId = this.editingFare();
    this.savingFare.set(true);
    const request =
      fareId === null
        ? this.transportApi.createOwnFare(operatorId, data)
        : this.transportApi.updateOwnFare(operatorId, fareId, data);
    request.subscribe({
      next: () => {
        this.savingFare.set(false);
        this.cancelFareForm();
        this.done(fareId === null ? 'Fare added.' : 'Fare updated.');
      },
      error: (e) => {
        this.savingFare.set(false);
        this.errorMessage.set(apiErrorMessage(e, 'The fare could not be saved.'));
      },
    });
  }

  deleteFare(operator: TransportOperatorDetail, fare: TransportFare) {
    if (!confirm(`Delete the "${fare.from_place} → ${fare.to_place}" fare?`)) return;
    this.transportApi.deleteOwnFare(operator.id, fare.id).subscribe({
      next: () => this.done('Fare deleted.'),
      error: (e) => this.errorMessage.set(apiErrorMessage(e, 'The fare could not be deleted.')),
    });
  }

  // ---------- Request decisions ----------

  decide(req: TransportRequest, status: 'confirmed' | 'rejected' | 'cancelled') {
    const labels = { confirmed: 'confirm', rejected: 'reject', cancelled: 'cancel' };
    const note = prompt(
      `${labels[status][0].toUpperCase() + labels[status].slice(1)} ${req.guest_name}’s request?\nNote for the passenger (optional) — write the exact fare here:`,
      '',
    );
    if (note === null) return;
    this.deciding.set(req.id);
    this.transportApi.operatorDecideRequest(req.id, status, note.trim() || undefined).subscribe({
      next: () => {
        this.deciding.set(null);
        this.done(`Request ${status}. Please also let the passenger know by phone.`);
      },
      error: (e) => {
        this.deciding.set(null);
        this.errorMessage.set(apiErrorMessage(e, 'The decision could not be saved.'));
      },
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigate(['/']);
  }
}
