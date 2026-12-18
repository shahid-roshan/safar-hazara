import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import {
  CLOSURE_LABELS,
  CONDITION_LABELS,
  CurrentRoadStatus,
  ROAD_STATUS_LABELS,
  RoadApi,
  RoadRoute,
  RoadSegment,
  VEHICLE_LABELS,
  travelTime,
  verifiedAgo,
} from './road-api';
import { RoadReportForm } from './report-form';
import { AuthApi } from '../auth/auth-api';
import { AdvisoryCard } from '../assistance/advisory-card';
import { Advisory, AssistanceApi } from '../assistance/assistance-api';
import { Icon } from '../shared/icon';
import { NotificationBell } from '../community/notification-bell';

// Road Status page: har route ka hissa-ba-hissa verified haal.
// Jo khabar verified nahi ya 48 ghante se purani hai, woh saaf "no
// verified report / purani khabar" ke saath dikhti hai — andaza kabhi
// asal halat bana kar nahi dikhaya jata.

@Component({
  selector: 'app-road-status',
  imports: [Icon, RouterLink, RoadReportForm, AdvisoryCard, NotificationBell],
  templateUrl: './road-status.html',
  styleUrl: './road-status.css',
})
export class RoadStatus implements OnInit {
  private roadApi = inject(RoadApi);
  private route = inject(ActivatedRoute);
  private auth = inject(AuthApi);
  private assistanceApi = inject(AssistanceApi);

  currentUser = this.auth.currentUser;
  routes = signal<RoadRoute[]>([]);
  loading = signal(true);
  errorMessage = signal('');
  // Report form mein pehle se chuna hissa (?segment=12 ya button se).
  reportSegmentId = signal<number | null>(null);
  formKey = signal(0);
  // Road aur mosam ki active advisories (Module 6).
  advisories = signal<Advisory[]>([]);

  // Upar ka khulasa: kitne hisse khule, kitne band/restricted, kitne unknown.
  summary = computed(() => {
    const segments = this.routes().flatMap((r) => r.segments);
    return {
      total: segments.length,
      open: segments.filter((s) => s.current_status === 'open').length,
      restricted: segments.filter(
        (s) => s.current_status === 'restricted' || s.current_status === 'difficult',
      ).length,
      closed: segments.filter((s) => s.current_status === 'closed').length,
      unknown: segments.filter((s) => s.current_status === 'unknown').length,
    };
  });

  ngOnInit() {
    const segmentId = Number(this.route.snapshot.queryParamMap.get('segment'));
    if (Number.isInteger(segmentId) && segmentId > 0) {
      this.reportSegmentId.set(segmentId);
    }
    this.load();
  }

  load() {
    this.loading.set(true);
    // Road + mosam advisories; dono qismon ko mila kar severity tartib
    // backend wali hi rehti hai (khatra pehle).
    this.assistanceApi.advisories().subscribe({
      next: (rows) =>
        this.advisories.set(
          rows.filter(
            (a) => a.advisory_type === 'road' || a.advisory_type === 'weather',
          ),
        ),
      error: () => this.advisories.set([]),
    });
    this.roadApi.getRoutes().subscribe({
      next: (data) => {
        this.routes.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set(
          'Road status could not be loaded. Please try again in a little while.',
        );
        this.loading.set(false);
      },
    });
  }

  reportSegment(segment: RoadSegment) {
    this.reportSegmentId.set(segment.id);
    // Form dobara banta hai taake chuna hua hissa us mein aa jaye.
    this.formKey.update((k) => k + 1);
    document.getElementById('report-road')?.scrollIntoView({ behavior: 'smooth' });
  }

  statusLabel(status: CurrentRoadStatus): string {
    return ROAD_STATUS_LABELS[status];
  }

  vehicleLabel(segment: RoadSegment): string {
    return VEHICLE_LABELS[segment.vehicle_suitability];
  }

  distanceLabel(segment: RoadSegment): string {
    const parts: string[] = [];
    if (segment.distance_km) parts.push(`≈ ${segment.distance_km} km`);
    const time = travelTime(segment.travel_minutes);
    if (time) parts.push(time);
    return parts.join(' · ');
  }

  verifiedLabel(segment: RoadSegment): string {
    return verifiedAgo(segment.last_verified_at);
  }

  latestNote(segment: RoadSegment): string {
    const latest = segment.latest_report;
    if (!latest) return '';
    const parts: string[] = [];
    if (latest.closure_reason) parts.push(CLOSURE_LABELS[latest.closure_reason]);
    if (latest.condition) parts.push(CONDITION_LABELS[latest.condition]);
    if (latest.note) parts.push(latest.note);
    return parts.join(' · ');
  }

  reporterLabel(segment: RoadSegment): string {
    const latest = segment.latest_report;
    if (!latest) return '';
    const source =
      latest.source === 'verified_reporter'
        ? 'Verified reporter'
        : latest.source === 'local_contributor'
          ? 'Local contributor'
          : latest.source === 'official'
            ? 'Safar Hazara team'
            : 'Community report';
    return `${latest.reporter_name} · ${source}`;
  }
}
