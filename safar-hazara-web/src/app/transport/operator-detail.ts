import { Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { TransportRequestForm } from './request-form';
import {
  SERVICE_TYPE_LABELS,
  TransportApi,
  TransportFare,
  TransportOperatorDetail,
  VEHICLE_TYPE_LABELS,
  fareLabel,
  operatorBase,
  whatsappLink,
} from './transport-api';
import { Icon } from '../shared/icon';
import { NotificationBell } from '../community/notification-bell';

// Operator ka profile: gaari, seats, base, us ki indicative fares,
// call/WhatsApp aur seedhi request. Kiraya pakka operator confirm
// karega; payment safar par driver ko.

@Component({
  selector: 'app-operator-detail',
  imports: [Icon, RouterLink, TransportRequestForm, NotificationBell],
  templateUrl: './operator-detail.html',
  styleUrls: ['../hotels/hotels-shared.css', './operator-detail.css'],
})
export class OperatorDetail implements OnInit {
  private transportApi = inject(TransportApi);
  private auth = inject(AuthApi);
  private route = inject(ActivatedRoute);

  currentUser = this.auth.currentUser;
  operator = signal<TransportOperatorDetail | null>(null);
  loading = signal(true);
  errorMessage = signal('');
  requestFrom = signal('');
  requestTo = signal('');

  ngOnInit() {
    const id = Number(this.route.snapshot.paramMap.get('id'));
    this.load(id);
  }

  load(id: number) {
    if (!Number.isInteger(id) || id <= 0) {
      this.loading.set(false);
      this.errorMessage.set('This operator was not found. The profile may have been removed.');
      return;
    }
    this.loading.set(true);
    this.errorMessage.set('');
    this.transportApi.getOperator(id).subscribe({
      next: (operator) => {
        this.operator.set(operator);
        this.loading.set(false);
        this.requestFrom.set(operator.base_place);
      },
      error: (e) => {
        this.loading.set(false);
        this.errorMessage.set(
          e?.status === 404
            ? 'This operator was not found. The profile may have been removed.'
            : 'The operator could not be loaded. The server could not be reached.',
        );
      },
    });
  }

  serviceLabel(operator: TransportOperatorDetail): string {
    return SERVICE_TYPE_LABELS[operator.service_type] ?? 'Transport';
  }

  vehicleLabel(operator: TransportOperatorDetail): string {
    return VEHICLE_TYPE_LABELS[operator.vehicle_type] ?? operator.vehicle_type;
  }

  baseLabel(operator: TransportOperatorDetail): string {
    return operatorBase(operator);
  }

  areasList(operator: TransportOperatorDetail): string[] {
    return (operator.service_areas ?? '')
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
  }

  fareText(fare: TransportFare): string {
    return fareLabel(fare);
  }

  fareVehicleLabel(fare: TransportFare): string {
    return fare.vehicle_type ? VEHICLE_TYPE_LABELS[fare.vehicle_type] : '';
  }

  whatsappFor(operator: TransportOperatorDetail): string {
    return whatsappLink(
      operator.whatsapp!,
      `Hello, I am contacting you through Safar Hazara. I need a vehicle from ${operator.base_place}.`,
    );
  }

  requestForFare(fare: TransportFare) {
    this.requestFrom.set(fare.from_place);
    this.requestTo.set(fare.to_place);
    document.getElementById('request')?.scrollIntoView({ behavior: 'smooth' });
  }
}
