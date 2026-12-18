import { Component, inject, OnInit, OnDestroy, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { DestinationApi, DestinationDetail as Detail } from '../destination-api';
import { HotelApi, Hotel } from '../hotel-api';
import { ReportApi, Report } from '../report-api';
import {
  CurrentRoadStatus,
  ROAD_STATUS_LABELS,
  RoadApi,
  RoadSegment,
  RoadStatus,
  VerifiedRoadReport,
  verifiedAgo,
} from '../../roads/road-api';
import { AuthApi } from '../../auth/auth-api';
import {
  TransportApi,
  TransportFare,
  TransportOperator,
  VEHICLE_TYPE_LABELS,
  fareLabel,
} from '../../transport/transport-api';
import * as L from 'leaflet';
import { AdvisoryCard } from '../../assistance/advisory-card';
import { Advisory, AssistanceApi } from '../../assistance/assistance-api';
import { Reviews } from '../../community/reviews';
import { FavouriteButton } from '../../community/favourite-button';
import { NotificationBell } from '../../community/notification-bell';
import { ratingLabel } from '../../community/community-api';
import { Icon, iconSvg } from '../../shared/icon';
import { escapeHtml } from '../../shared/escape-html';
import { apiErrorMessage } from '../../shared/error-message';

@Component({
  selector: 'app-destination-detail',
  imports: [Icon, RouterLink, ReactiveFormsModule, DatePipe, DecimalPipe, AdvisoryCard, Reviews, FavouriteButton, NotificationBell],
  templateUrl: './destination-detail.html',
  // Leaflet ki CSS bundle ke saath aati hai — bahar ke server par nirbhar nahi.
  styleUrls: ['./destination-detail.css', '../../../../node_modules/leaflet/dist/leaflet.css'],
})
export class DestinationDetail implements OnInit, OnDestroy {
  private route = inject(ActivatedRoute);
  private destinationApi = inject(DestinationApi);
  private hotelApi = inject(HotelApi);
  private reportApi = inject(ReportApi);
  private roadApi = inject(RoadApi);
  private auth = inject(AuthApi);
  private transportApi = inject(TransportApi);
  private assistanceApi = inject(AssistanceApi);

  currentUser = this.auth.currentUser;

  // Asal review rating (Module 8).
  ratingText(d: Detail): string {
    return ratingLabel(d.rating_average, d.rating_count);
  }

  destination = signal<Detail | null>(null);
  hotels = signal<Hotel[]>([]);
  // Is jagah se juday transport kiraye aur yahan base rakhne wale
  // operators (Module 5). Data na ho to section sirf request ka
  // rasta dikhata hai, farzi operator kabhi nahi.
  transportFares = signal<TransportFare[]>([]);
  transportOperators = signal<TransportOperator[]>([]);
  // Is jagah par laagu advisories (jagah, district aur poori Hazara).
  advisories = signal<Advisory[]>([]);
  reports = signal<Report[]>([]);
  currentStatus = signal<CurrentRoadStatus>('unknown');
  // Is jagah ko chhoone wale road segments (Module 3). Segment ho to
  // banner aur report form usi se chalte hain; na ho to purana
  // destination-level rasta (masalan trek wali jheelein).
  segments = signal<RoadSegment[]>([]);
  segmentReports = signal<(VerifiedRoadReport & { segmentLabel: string })[]>([]);
  statusStale = signal(false);
  lastVerifiedAt = signal<string | null>(null);
  errorMessage = signal('');
  submitting = signal(false);
  formMessage = signal('');
  private map: L.Map | null = null;
  private marker: L.Marker | null = null;
  private routeSub: Subscription | null = null;

  statusLabel = ROAD_STATUS_LABELS;

  verifiedAgo = verifiedAgo;

  categoryLabel: Record<string, string> = {
    town: 'Town',
    valley: 'Valley',
    lake: 'Lake',
    pass: 'Mountain pass',
    hill_station: 'Hill station',
    waterfall: 'Waterfall',
    historical: 'Historical place',
  };

  // Report ka form. Qaide yahan likhe hain, aur backend bhi yehi qaide dobara check karta hai.
  form = new FormGroup({
    reporter_name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(50)],
    }),
    status: new FormControl<RoadStatus>('open', { nonNullable: true }),
    segment_id: new FormControl('', { nonNullable: true }),
    note: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(300)] }),
  });

  ngOnInit() {
    // Qareebi jagah par click karne se yehi page nayi jagah ke saath
    // dobara load hota hai, is liye slug ki tabdeeli sunte rehte hain.
    this.routeSub = this.route.paramMap.subscribe((params) => {
      const slug = params.get('slug');
      if (slug) {
        this.load(slug);
      }
    });
  }

  ngOnDestroy() {
    this.routeSub?.unsubscribe();
    this.map?.remove();
  }

  private loadSequence = 0;

  private load(slug: string) {
    const sequence = ++this.loadSequence;
    this.errorMessage.set('');
    this.destinationApi.getDestination(slug).subscribe({
      next: (data) => {
        if (sequence !== this.loadSequence) return;
        this.destination.set(data);
        window.scrollTo({ top: 0 });
        // Map wala div data aane ke baad banta hai; ek pal ruk kar lagate hain.
        setTimeout(() => this.showMap(data.latitude, data.longitude, data.name));
        this.loadHotels(data.id);
        this.loadTransport(data.slug);
        this.loadReports(data.slug);
        this.loadSegments(data.slug);
        this.loadAdvisories(data.id);
      },
      error: (e) => {
        if (sequence !== this.loadSequence) return;
        this.destination.set(null);
        this.errorMessage.set(
          e?.status === 404
            ? 'This place was not found.'
            : 'The place could not be loaded. The server could not be reached.',
        );
      },
    });
  }

  private loadAdvisories(destinationId: number) {
    this.assistanceApi.advisories({ destinationId }).subscribe({
      next: (rows) => this.advisories.set(rows),
      error: () => this.advisories.set([]),
    });
  }

  submitReport() {
    const slug = this.destination()?.slug;
    if (this.submitting() || !slug) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    this.submitting.set(true);
    this.formMessage.set('');

    if (this.segments().length > 0 && value.segment_id) {
      // Nayi report segment par jati hai aur moderator verification ke
      // baad publish hoti hai.
      this.roadApi
        .submitReport(Number(value.segment_id), {
          status: value.status,
          reporter_name: value.reporter_name.trim(),
          note: value.note.trim() || null,
          condition: null,
          closure_reason: null,
          evidence_url: null,
        })
        .subscribe({
          next: (res) => {
            this.form.patchValue({ note: '' });
            this.formMessage.set('Thank you! ' + res.message);
            this.submitting.set(false);
          },
          error: (err) => {
            this.formMessage.set(
              apiErrorMessage(err, 'The report could not be sent. Please try again.'),
            );
            this.submitting.set(false);
          },
        });
      return;
    }

    this.reportApi
      .addReport(slug, {
        status: value.status === 'restricted' ? 'difficult' : value.status,
        reporter_name: value.reporter_name.trim(),
        note: value.note.trim() || null,
      })
      .subscribe({
        next: () => {
          this.form.patchValue({ note: '' });
          this.formMessage.set(
            'Thank you! Your report has been received — it will be published after moderator verification.',
          );
          this.submitting.set(false);
          this.loadReports(slug);
        },
        error: () => {
          this.formMessage.set('The report could not be sent. Please try again.');
          this.submitting.set(false);
        },
      });
  }

  private loadSegments(slug: string) {
    this.roadApi.getRoutes().subscribe({
      next: (routes) => {
        const touching = routes.flatMap((route) =>
          route.segments.filter(
            (segment) =>
              segment.to_destination_slug === slug ||
              segment.from_destination_slug === slug,
          ),
        );
        this.segments.set(touching);
        if (touching.length === 0) {
          return; // purana destination-level status hi chalega
        }
        // Banner sab se sakht taaza hisse se banta hai.
        const severity: Record<string, number> = {
          open: 0,
          difficult: 1,
          restricted: 2,
          closed: 3,
        };
        const known = touching.filter((seg) => seg.current_status !== 'unknown');
        this.currentStatus.set(
          known.length
            ? known.reduce((worst, seg) =>
                severity[seg.current_status] > severity[worst.current_status]
                  ? seg
                  : worst,
              ).current_status
            : 'unknown',
        );
        this.statusStale.set(touching.some((seg) => seg.stale));
        const times = touching
          .map((seg) => seg.last_verified_at)
          .filter((t): t is string => !!t)
          .sort();
        this.lastVerifiedAt.set(times.length ? times[times.length - 1] : null);

        const primary =
          touching.find((seg) => seg.to_destination_slug === slug) ?? touching[0];
        this.form.controls.segment_id.setValue(String(primary.id));
        // Is jagah ko chhoone wale saare hisson ki verified reports,
        // nayi sab se pehle.
        this.segmentReports.set([]);
        for (const segment of touching) {
          this.roadApi.getSegment(segment.id).subscribe({
            next: (detail) =>
              this.segmentReports.update((existing) =>
                [
                  ...existing,
                  ...detail.recent_reports.map((report) => ({
                    ...report,
                    segmentLabel: `${detail.from_place} → ${detail.to_place}`,
                  })),
                ]
                  .sort((a, b) => b.created_at.localeCompare(a.created_at))
                  .slice(0, 10),
              ),
            error: () => undefined,
          });
        }
      },
      error: () => this.segments.set([]),
    });
  }

  private loadReports(slug: string) {
    this.reportApi.getReports(slug).subscribe({
      next: (data) => {
        this.reports.set(data.reports);
        if (this.segments().length === 0) {
          this.currentStatus.set(data.current_status);
        }
      },
      error: () => this.reports.set([]),
    });
  }

  private loadTransport(slug: string) {
    this.transportApi.fareGuide({ destination: slug }).subscribe({
      next: (data) => this.transportFares.set(data),
      error: () => this.transportFares.set([]),
    });
    this.transportApi.listOperators({ base: slug, limit: 6 }).subscribe({
      next: (res) => this.transportOperators.set(res.items),
      error: () => this.transportOperators.set([]),
    });
  }

  fareText(fare: TransportFare): string {
    return fareLabel(fare);
  }

  fareVehicle(fare: TransportFare): string {
    return fare.vehicle_type ? VEHICLE_TYPE_LABELS[fare.vehicle_type] : '';
  }

  vehicleLabel(operator: TransportOperator): string {
    return VEHICLE_TYPE_LABELS[operator.vehicle_type] ?? operator.vehicle_type;
  }

  private loadHotels(destinationId: number) {
    this.hotelApi.getHotels(destinationId).subscribe({
      next: (data) => this.hotels.set(data),
      error: () => this.hotels.set([]),
    });
  }

  private showMap(lat: number, lng: number, name: string) {
    if (!document.getElementById('map')) {
      return;
    }
    if (!this.map) {
      this.map = L.map('map', { scrollWheelZoom: false });
      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
      }).addTo(this.map);
    }
    this.map.setView([lat, lng], 11);
    // Apna SVG pin — bahar ke server se marker tasveer nahi mangwate.
    const icon = L.divIcon({
      className: 'dest-pin-wrap',
      html: `<span class="dest-pin">${iconSvg('mountain')}</span>`,
      iconSize: [30, 30],
      iconAnchor: [15, 28],
      popupAnchor: [0, -26],
    });
    this.marker?.remove();
    this.marker = L.marker([lat, lng], { icon }).addTo(this.map).bindPopup(escapeHtml(name));
  }
}
