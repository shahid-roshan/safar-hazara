import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { DestinationApi } from '../destinations/destination-api';
import {
  AssistanceApi,
  EMERGENCY_CATEGORY_ICONS,
  EMERGENCY_CATEGORY_LABELS,
  EmergencyCategory,
  EmergencyContact,
  EmergencyGroup,
} from './assistance-api';

// Emergency page: bare call buttons, category ke hisaab se directory,
// district filter aur search. Mobile pe pehle number, phir baaki sab —
// mushkil waqt mein tourist ko sochna na pare, bas tap kare.
import { NotificationBell } from '../community/notification-bell';

@Component({
  selector: 'app-emergency',
  imports: [RouterLink, NotificationBell],
  templateUrl: './emergency.html',
  styleUrls: ['../hotels/hotels-shared.css', './assistance.css'],
})
export class Emergency implements OnInit {
  private api = inject(AssistanceApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);

  currentUser = this.auth.currentUser;
  groups = signal<EmergencyGroup[]>([]);
  loading = signal(true);
  errorMessage = signal('');
  districts = signal<{ id: number; name: string }[]>([]);
  districtFilter = signal<number | null>(null);
  searchText = signal('');

  // Upar ke bare button: qaumi/soobai number jo har jagah kaam karte
  // hain. Ye asal API se aate hain (scope poori Hazara, 24 ghante).
  quickCall = computed<EmergencyContact[]>(() => {
    const all = this.groups().flatMap((g) => g.contacts);
    return all
      .filter((c) => !c.district && !c.destination)
      .sort((a, b) => a.sort_order - b.sort_order)
      .slice(0, 4);
  });

  totalContacts = computed(() =>
    this.groups().reduce((sum, g) => sum + g.contacts.length, 0),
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

  load() {
    this.loading.set(true);
    this.api
      .emergencyGroups({
        districtId: this.districtFilter() ?? undefined,
        q: this.searchText().trim() || undefined,
      })
      .subscribe({
        next: (groups) => {
          this.groups.set(groups);
          this.loading.set(false);
          this.errorMessage.set('');
        },
        error: () => {
          this.loading.set(false);
          this.errorMessage.set(
            'Emergency directory load nahi hui. Neeche wale mashhoor number phir bhi kaam karte hain.',
          );
        },
      });
  }

  setDistrict(event: Event) {
    const value = (event.target as HTMLSelectElement).value;
    this.districtFilter.set(value ? Number(value) : null);
    this.load();
  }

  onSearch(event: Event) {
    this.searchText.set((event.target as HTMLInputElement).value);
    this.load();
  }

  categoryLabel(category: EmergencyCategory): string {
    return EMERGENCY_CATEGORY_LABELS[category];
  }

  categoryIcon(category: EmergencyCategory): string {
    return EMERGENCY_CATEGORY_ICONS[category];
  }

  telHref(contact: EmergencyContact): string {
    return `tel:${contact.phone.replace(/[\s-]/g, '')}`;
  }

  whatsappHref(contact: EmergencyContact): string {
    const digits = (contact.whatsapp ?? '').replace(/\D/g, '');
    const international = digits.startsWith('0') ? `92${digits.slice(1)}` : digits;
    return `https://wa.me/${international}`;
  }
}
