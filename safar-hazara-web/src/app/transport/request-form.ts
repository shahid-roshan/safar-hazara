import { Component, OnInit, effect, inject, input, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import {
  TransportApi,
  TransportRequest,
  VEHICLE_TYPE_LABELS,
  VehicleType,
  fareLabel,
} from './transport-api';
import { Icon } from '../shared/icon';
import { isoDate } from '../shared/date';
import { apiErrorMessage } from '../shared/error-message';

// Transport request form — transport page (aam request) aur operator
// page (khaas operator ko request) dono par yehi istemal hota hai.
// Wording jaan boojh kar saaf hai: ye request hai, pakki booking
// nahi; operator confirm karega aur payment safar par driver ko hogi.
@Component({
  selector: 'app-transport-request-form',
  imports: [Icon, ReactiveFormsModule, RouterLink],
  templateUrl: './request-form.html',
  styleUrls: ['../hotels/hotels-shared.css', './request-form.css'],
})
export class TransportRequestForm implements OnInit {
  private transportApi = inject(TransportApi);
  private auth = inject(AuthApi);

  // Khaas operator ko request ho to us ki id aur naam; warna aam request.
  operatorId = input<number | null>(null);
  operatorName = input<string>('');
  fromPlace = input<string>('');
  toPlace = input<string>('');

  currentUser = this.auth.currentUser;
  sending = signal(false);
  errorMessage = signal('');
  sent = signal<TransportRequest | null>(null);

  vehicleOptions = Object.entries(VEHICLE_TYPE_LABELS).map(([value, label]) => ({
    value: value as VehicleType,
    label,
  }));

  today = isoDate(0);

  form = new FormGroup({
    guest_name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    guest_phone: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.pattern(/^\+?[0-9][0-9\s-]{6,18}$/)],
    }),
    guest_email: new FormControl('', { nonNullable: true, validators: [Validators.email] }),
    from_place: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    to_place: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2)],
    }),
    travel_date: new FormControl('', { nonNullable: true, validators: [Validators.required] }),
    passengers: new FormControl(2, {
      nonNullable: true,
      validators: [Validators.required, Validators.min(1), Validators.max(50)],
    }),
    vehicle_preference: new FormControl<string>('', { nonNullable: true }),
    message: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(1000)] }),
  });

  constructor() {
    // Fare guide ki row se "request karein" dabayein to kahan se / kahan
    // tak khud bhar jata hai.
    effect(() => {
      const from = this.fromPlace();
      const to = this.toPlace();
      if (from) this.form.patchValue({ from_place: from });
      if (to) this.form.patchValue({ to_place: to });
    });
  }

  ngOnInit() {
    const user = this.currentUser();
    if (user) {
      this.form.patchValue({
        guest_name: user.name ?? '',
        guest_phone: user.phone ?? '',
        guest_email: user.email ?? '',
      });
    }
    if (this.fromPlace()) this.form.patchValue({ from_place: this.fromPlace() });
    if (this.toPlace()) this.form.patchValue({ to_place: this.toPlace() });
  }

  estimateLabel(req: TransportRequest): string {
    return fareLabel({
      fare_min: req.fare_estimate_min,
      fare_max: req.fare_estimate_max,
      fare_type: req.fare_type,
    });
  }

  submit() {
    if (this.sending()) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const v = this.form.getRawValue();
    if (v.travel_date < this.today) {
      this.errorMessage.set('The travel date cannot be before today.');
      return;
    }
    if (v.from_place.trim().toLowerCase() === v.to_place.trim().toLowerCase()) {
      this.errorMessage.set('The starting place and destination cannot be the same.');
      return;
    }
    this.sending.set(true);
    this.errorMessage.set('');
    this.transportApi
      .createRequest({
        operator_id: this.operatorId(),
        guest_name: v.guest_name.trim(),
        guest_phone: v.guest_phone.trim(),
        guest_email: v.guest_email.trim() || null,
        from_place: v.from_place.trim(),
        to_place: v.to_place.trim(),
        travel_date: v.travel_date,
        passengers: v.passengers,
        vehicle_preference: (v.vehicle_preference || null) as VehicleType | null,
        message: v.message.trim() || null,
      })
      .subscribe({
        next: (req) => {
          this.sending.set(false);
          this.sent.set(req);
        },
        error: (e) => {
          this.sending.set(false);
          this.errorMessage.set(
            apiErrorMessage(e, 'The request was not sent. Please try again.'),
          );
        },
      });
  }

  sendAnother() {
    this.sent.set(null);
    this.form.patchValue({ message: '' });
  }
}
