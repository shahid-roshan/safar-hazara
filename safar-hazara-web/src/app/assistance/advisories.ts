import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { DestinationApi } from '../destinations/destination-api';
import { AdvisoryCard } from './advisory-card';
import {
  ADVISORY_TYPE_LABELS,
  Advisory,
  AdvisoryType,
  AssistanceApi,
  SEVERITY_LABELS,
  Severity,
} from './assistance-api';
import { Icon } from '../shared/icon';
import { NotificationBell } from '../community/notification-bell';

// Advisories page: admin ke publish kiye hue elaan, muddat ke saath.
// Ye "live weather" nahi hai — jo advisory hai wohi dikhti hai, aur
// muddat khatam ho jaye to woh yahan se khud hat jati hai.

@Component({
  selector: 'app-advisories',
  imports: [Icon, RouterLink, AdvisoryCard, NotificationBell],
  templateUrl: './advisories.html',
  styleUrls: ['../hotels/hotels-shared.css', './assistance.css'],
})
export class Advisories implements OnInit {
  private api = inject(AssistanceApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);

  currentUser = this.auth.currentUser;
  advisories = signal<Advisory[]>([]);
  loading = signal(true);
  errorMessage = signal('');
  districts = signal<{ id: number; name: string }[]>([]);

  typeFilter = signal<'all' | AdvisoryType>('all');
  severityFilter = signal<'all' | Severity>('all');
  districtFilter = signal<number | null>(null);

  typeOptions = Object.entries(ADVISORY_TYPE_LABELS).map(([value, label]) => ({
    value: value as AdvisoryType,
    label,
  }));
  severityOptions = Object.entries(SEVERITY_LABELS).map(([value, label]) => ({
    value: value as Severity,
    label,
  }));

  dangerCount = computed(
    () => this.advisories().filter((a) => a.severity === 'danger').length,
  );

  ngOnInit() {
    this.load();
    this.destinationApi.getGeography().subscribe({
      next: (countries) =>
        this.districts.set(
          countries.flatMap((c) =>
            c.provinces.flatMap((p) =>
              p.divisions.flatMap((d) =>
                d.districts.map((district) => ({
                  id: district.id,
                  name: district.name,
                })),
              ),
            ),
          ),
        ),
      error: () => this.districts.set([]),
    });
  }

  private loadSequence = 0;

  load() {
    const sequence = ++this.loadSequence;
    this.loading.set(true);
    const type = this.typeFilter();
    const severity = this.severityFilter();
    this.api
      .advisories({
        type: type === 'all' ? undefined : type,
        severity: severity === 'all' ? undefined : severity,
        districtId: this.districtFilter() ?? undefined,
      })
      .subscribe({
        next: (rows) => {
          if (sequence !== this.loadSequence) return;
          this.advisories.set(rows);
          this.loading.set(false);
          this.errorMessage.set('');
        },
        error: () => {
          if (sequence !== this.loadSequence) return;
          this.loading.set(false);
          this.errorMessage.set(
            'Advisories could not be loaded. Please try again in a little while.',
          );
        },
      });
  }

  setType(value: 'all' | AdvisoryType) {
    this.typeFilter.set(value);
    this.load();
  }

  setSeverity(event: Event) {
    this.severityFilter.set(
      (event.target as HTMLSelectElement).value as 'all' | Severity,
    );
    this.load();
  }

  setDistrict(event: Event) {
    const value = (event.target as HTMLSelectElement).value;
    this.districtFilter.set(value ? Number(value) : null);
    this.load();
  }

  clearFilters() {
    this.typeFilter.set('all');
    this.severityFilter.set('all');
    this.districtFilter.set(null);
    this.load();
  }
}
