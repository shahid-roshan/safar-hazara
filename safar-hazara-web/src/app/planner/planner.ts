import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { Destination, DestinationApi } from '../destinations/destination-api';
import { ROAD_STATUS_LABELS } from '../roads/road-api';
import {
  BASIS_LABELS,
  PlanInputs,
  PlannerApi,
  STAY_LEVEL_OPTIONS,
  StayLevel,
  TRAVEL_TYPE_OPTIONS,
  TravelType,
  TripPlan,
  TripVehicle,
  VEHICLE_OPTIONS,
} from './planner-api';
import { Icon } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';

// Manual Trip Planner — flagship page. Form bharein, backend ke rules
// asal data (route segments, fare guide, hotel qeematein) se day-by-day
// plan aur honest budget banate hain. AI nahi hai; har number ke neeche
// us ki bunyaad likhi hoti hai.
import { NotificationBell } from '../community/notification-bell';

// Safar ka waqt saade alfaaz mein: "45 minute", "2 ghante", "2 ghante 30 minute".
export function formatTravelMinutes(minutes: number | null): string {
  if (!minutes || minutes < 0) return '';
  const hours = Math.floor(minutes / 60);
  const mins = Math.round(minutes % 60);
  if (!hours) return `${mins} minute${mins === 1 ? '' : 's'}`;
  const hourText = `${hours} ${hours === 1 ? 'hour' : 'hours'}`;
  return mins ? `${hourText} ${mins} minute${mins === 1 ? '' : 's'}` : hourText;
}

@Component({
  selector: 'app-planner',
  imports: [Icon, RouterLink, DecimalPipe, NotificationBell],
  templateUrl: './planner.html',
  styleUrls: ['../hotels/hotels-shared.css', './planner.css'],
})
export class Planner implements OnInit {
  private api = inject(PlannerApi);
  private destinationApi = inject(DestinationApi);
  private auth = inject(AuthApi);
  private route = inject(ActivatedRoute);

  currentUser = this.auth.currentUser;
  destinations = signal<Destination[]>([]);
  destinationsLoading = signal(true);

  // Form ki halat
  startPlace = signal('Mansehra');
  destinationSlug = signal('naran');
  days = signal(3);
  adults = signal(2);
  children = signal(2);
  budgetPkr = signal<number | null>(100000);
  vehicle = signal<TripVehicle>('own_car');
  travelType = signal<TravelType>('family');
  stayLevel = signal<StayLevel>('standard');

  vehicleOptions = VEHICLE_OPTIONS;
  travelTypeOptions = TRAVEL_TYPE_OPTIONS;
  stayLevelOptions = STAY_LEVEL_OPTIONS;

  plan = signal<TripPlan | null>(null);
  planning = signal(false);
  errorMessage = signal('');
  savedTripId = signal<number | null>(null);
  shareToken = signal<string | null>(null);
  saving = signal(false);
  saveMessage = signal('');
  sharedView = signal(false);

  comparisonLevels: StayLevel[] = ['economy', 'standard', 'premium'];
  levelLabel = (level: StayLevel) =>
    STAY_LEVEL_OPTIONS.find((o) => o.value === level)?.label ?? level;

  shareUrl = computed(() => {
    const token = this.shareToken();
    return token ? `${window.location.origin}/planner/shared/${token}` : '';
  });

  ngOnInit() {
    const params = this.route.snapshot.queryParamMap;
    const token = this.route.snapshot.paramMap.get('token');
    if (params.get('destination')) this.destinationSlug.set(params.get('destination')!);
    if (params.get('from')) this.startPlace.set(params.get('from')!);
    if (params.get('days')) this.days.set(this.clamp(Number(params.get('days')), 1, 15));
    if (params.get('adults')) this.adults.set(this.clamp(Number(params.get('adults')), 1, 20));
    if (params.get('children')) {
      this.children.set(this.clamp(Number(params.get('children')), 0, 15));
    }

    this.destinationApi.getDestinations().subscribe({
      next: (data) => {
        this.destinations.set(data);
        this.destinationsLoading.set(false);
        if (!data.some((d) => d.slug === this.destinationSlug()) && data.length) {
          this.destinationSlug.set(data[0].slug);
        }
      },
      error: () => this.destinationsLoading.set(false),
    });

    if (token) {
      // Share link wala plan: sirf parhna hai, form nahi dikhta.
      this.sharedView.set(true);
      this.planning.set(true);
      this.api.sharedTrip(token).subscribe({
        next: (shared) => {
          this.plan.set(shared.result);
          this.planning.set(false);
        },
        error: () => {
          this.planning.set(false);
          this.errorMessage.set('This share link was not found. The link may have been turned off.');
        },
      });
      return;
    }

    const tripId = params.get('trip');
    if (tripId && this.currentUser()) {
      this.planning.set(true);
      this.api.getTrip(Number(tripId)).subscribe({
        next: (trip) => {
          if (trip.result) {
            this.plan.set(trip.result);
            this.applyInputs(trip.inputs);
          }
          this.savedTripId.set(trip.id);
          this.shareToken.set(trip.share_token);
          this.planning.set(false);
        },
        error: () => {
          this.planning.set(false);
          this.errorMessage.set('The saved trip could not be loaded.');
        },
      });
      return;
    }

    // Page khulte hi ek plan tayyar mile, taake khaali screen na lage.
    this.buildPlan();
  }

  private clamp(value: number, min: number, max: number): number {
    if (!Number.isFinite(value)) return min;
    return Math.min(max, Math.max(min, Math.round(value)));
  }

  private applyInputs(inputs: PlanInputs) {
    this.startPlace.set(inputs.start_place);
    this.destinationSlug.set(inputs.destination_slug);
    this.days.set(inputs.days);
    this.adults.set(inputs.adults);
    this.children.set(inputs.children);
    this.budgetPkr.set(inputs.budget_pkr ?? null);
    this.vehicle.set(inputs.vehicle);
    this.travelType.set(inputs.travel_type);
    this.stayLevel.set(inputs.accommodation_level);
  }

  inputs(): PlanInputs {
    return {
      start_place: this.startPlace().trim() || 'Mansehra',
      destination_slug: this.destinationSlug(),
      days: this.days(),
      adults: this.adults(),
      children: this.children(),
      budget_pkr: this.budgetPkr(),
      vehicle: this.vehicle(),
      travel_type: this.travelType(),
      accommodation_level: this.stayLevel(),
    };
  }

  step(field: 'days' | 'adults' | 'children', delta: number) {
    const limits = { days: [1, 15], adults: [1, 20], children: [0, 15] } as const;
    const [min, max] = limits[field];
    const target = { days: this.days, adults: this.adults, children: this.children }[field];
    target.set(this.clamp(target() + delta, min, max));
  }

  setBudget(event: Event) {
    const value = (event.target as HTMLInputElement).value;
    this.budgetPkr.set(value === '' ? null : Math.max(0, Number(value) || 0));
  }

  buildPlan() {
    this.planning.set(true);
    this.errorMessage.set('');
    this.saveMessage.set('');
    this.api.plan(this.inputs()).subscribe({
      next: (plan) => {
        this.plan.set(plan);
        this.planning.set(false);
        // Naya plan bane to purana save/share is plan ka nahi rehta.
        this.savedTripId.set(null);
        this.shareToken.set(null);
      },
      error: (e) => {
        this.planning.set(false);
        this.errorMessage.set(
          apiErrorMessage(e, 'The plan could not be built. Please try again in a little while.'),
        );
      },
    });
  }

  // Comparison card dabane se wohi level chun kar plan dobara banta hai.
  chooseLevel(level: StayLevel) {
    if (this.stayLevel() === level) return;
    this.stayLevel.set(level);
    this.buildPlan();
  }

  saveTrip() {
    if (!this.currentUser() || this.saving()) return;
    this.saving.set(true);
    this.saveMessage.set('');
    this.api.saveTrip(this.inputs()).subscribe({
      next: (trip) => {
        this.saving.set(false);
        this.savedTripId.set(trip.id);
        this.saveMessage.set('Plan saved. You will find it under "My trip plans" on your account page.');
      },
      error: (e) => {
        this.saving.set(false);
        this.saveMessage.set(apiErrorMessage(e, 'The plan could not be saved.'));
      },
    });
  }

  shareTrip() {
    const id = this.savedTripId();
    if (!id || this.saving()) return;
    this.saving.set(true);
    this.api.shareTrip(id).subscribe({
      next: (res) => {
        this.saving.set(false);
        this.shareToken.set(res.share_token);
        this.saveMessage.set('Your share link is ready — anyone who opens it will see this plan.');
      },
      error: () => {
        this.saving.set(false);
        this.saveMessage.set('The share link could not be created.');
      },
    });
  }

  copyShareLink() {
    const url = this.shareUrl();
    if (!url) return;
    if (!navigator.clipboard) {
      this.saveMessage.set('Please copy the link above manually.');
      return;
    }
    navigator.clipboard.writeText(url).then(
      () => this.saveMessage.set('Link copied.'),
      () => this.saveMessage.set('The link could not be copied — please copy it above manually.'),
    );
  }

  printPlan() {
    window.print();
  }

  basisLabel(basis: string): string {
    return BASIS_LABELS[basis] ?? basis;
  }

  statusLabel(status: string): string {
    return ROAD_STATUS_LABELS[status as keyof typeof ROAD_STATUS_LABELS] ?? status;
  }

  travelTimeLabel(minutes: number | null): string {
    return formatTravelMinutes(minutes);
  }
}
