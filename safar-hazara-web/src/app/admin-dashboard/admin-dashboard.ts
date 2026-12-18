import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { Destination, DestinationApi } from '../destinations/destination-api';
import {
  CurrentRoadStatus,
  PendingRoadReport,
  ROAD_STATUS_LABELS,
  RoadApi,
  RoadRoute,
  verifiedAgo,
} from '../roads/road-api';
import { AdminApi, Stats } from '../admin/admin-api';
import { AuthApi, ROLE_LABELS, Role, UserProfile } from '../auth/auth-api';
import {
  BOOKING_STATUS_LABELS,
  BookingRequest,
  BookingStatus,
  HotelApi,
} from '../hotels/hotel-api';
import {
  TRANSPORT_STATUS_LABELS,
  TransportApi,
  TransportRequest,
  TransportRequestStatus,
  fareLabel,
} from '../transport/transport-api';
import {
  ADVISORY_TYPE_LABELS,
  Advisory,
  AdvisoryType,
  AssistanceApi,
  SEVERITY_LABELS,
  Severity,
  validityLabel,
} from '../assistance/assistance-api';
import {
  AuditLogEntry,
  CommunityApi,
  Review,
} from '../community/community-api';
import { NotificationBell } from '../community/notification-bell';
import { Icon, starStates } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';


@Component({
  selector: 'app-admin-dashboard',
  imports: [Icon, RouterLink, DatePipe, DecimalPipe, NotificationBell],
  templateUrl: './admin-dashboard.html',
  styleUrl: './admin-dashboard.css',
  host: { class: 'admin-page' },
})
export class AdminDashboard implements OnInit {
  private adminApi = inject(AdminApi);
  private hotelApi = inject(HotelApi);
  private transportApi = inject(TransportApi);
  private roadApi = inject(RoadApi);
  private destinationApi = inject(DestinationApi);
  private assistanceApi = inject(AssistanceApi);
  private auth = inject(AuthApi);
  private router = inject(Router);
  private community = inject(CommunityApi);

  stats = signal<Stats | null>(null);
  destinations = signal<Destination[]>([]);
  // Asal verification queue (Module 3): pending reports backend se aati
  // hain, approve/reject bhi wahin hota hai — session ka koi jhoota
  // "approve" nahi.
  pendingQueue = signal<PendingRoadReport[]>([]);
  decidingReport = signal<number | null>(null);
  roadRoutes = signal<RoadRoute[]>([]);
  queueError = signal('');
  errorMessage = signal('');

  // Asal booking requests (Module 4): backend se aati hain, confirm/
  // reject bhi wahin hota hai. Moderator ko ye panel nahi milta —
  // booking faisle sirf manager roles ke paas hain.
  bookingRequests = signal<BookingRequest[]>([]);
  bookingsError = signal('');
  decidingBooking = signal<number | null>(null);

  // Asal transport requests (Module 5): aam requests bhi yahin aati
  // hain kyun ke un ka koi operator nahi hota. Faisle sirf manager
  // roles ke paas hain, moderator ko panel nahi milta.
  transportRequests = signal<TransportRequest[]>([]);
  transportError = signal('');
  decidingTransport = signal<number | null>(null);
  searchText = signal('');
  showAiPlan = signal(false);

  // Advisories (Module 6): active list asal API se, Publish advisory
  // button yahin form kholta hai — moderator bhi publish kar sakta hai.
  advisories = signal<Advisory[]>([]);
  advisoriesError = signal('');
  showAdvisoryForm = signal(false);
  publishingAdvisory = signal(false);
  advisoryMessage = signal('');
  advisoryForm = {
    title: '',
    body: '',
    advisory_type: 'weather' as AdvisoryType,
    severity: 'warning' as Severity,
    scope: 'global' as 'global' | 'district' | 'destination',
    district_id: '',
    destination_id: '',
    source: '',
    ends_at: '',
  };
  advisoryTypeOptions = Object.entries(ADVISORY_TYPE_LABELS).map(
    ([value, label]) => ({ value: value as AdvisoryType, label }),
  );
  severityOptions = Object.entries(SEVERITY_LABELS).map(([value, label]) => ({
    value: value as Severity,
    label,
  }));

  activeAdvisories = computed(() => this.advisories().filter((a) => a.is_active));

  // Midnight Hazara header: asal naam, asal tareekh, asal queue halat.
  firstName = computed(
    () => (this.currentUser()?.name || 'Admin').trim().split(/\s+/)[0],
  );
  todayLabel = new Intl.DateTimeFormat('en-GB', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
  }).format(new Date());
  attentionCount = computed(
    () =>
      this.pendingQueue().length +
      this.pendingBookings() +
      this.pendingTransport() +
      this.pendingReviews().length,
  );
  heroLine = computed(() => {
    const pending = this.pendingQueue().length;
    const parts = [
      pending
        ? `${pending} road report${pending === 1 ? '' : 's'} awaiting verification`
        : 'Verification queue is empty',
    ];
    const hard = this.mapSegments().find(
      (s) => s.status === 'difficult' || s.status === 'closed' || s.status === 'restricted',
    );
    if (hard) parts.push(`${hard.label} ${ROAD_STATUS_LABELS[hard.status].toLowerCase()}`);
    const unknown = this.mapSegments().find((s) => s.status === 'unknown');
    if (unknown) parts.push(`${unknown.label} has no fresh report`);
    return parts.join(' · ');
  });

  districtOptions = computed(() => {
    const seen = new Map<number, string>();
    for (const d of this.destinations()) {
      if (d.district) seen.set(d.district.id, d.district.name);
    }
    return [...seen.entries()].map(([id, name]) => ({ id, name }));
  });

  severityLabel(advisory: Advisory): string {
    return SEVERITY_LABELS[advisory.severity];
  }

  advisoryValidity(advisory: Advisory): string {
    return validityLabel(advisory);
  }

  loadAdvisories() {
    this.assistanceApi.adminAdvisories().subscribe({
      next: (rows) => {
        this.advisories.set(rows);
        this.advisoriesError.set('');
      },
      error: (e) =>
        this.advisoriesError.set(apiErrorMessage(e, 'Could not load advisories.')),
    });
  }

  openAdvisoryForm() {
    this.showAdvisoryForm.set(true);
    this.advisoryMessage.set('');
    setTimeout(() =>
      document.getElementById('advisories')?.scrollIntoView({ behavior: 'smooth' }),
    );
  }

  setAdvisoryField(field: string, event: Event) {
    const value = (event.target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement).value;
    (this.advisoryForm as Record<string, string>)[field] = value;
  }

  publishAdvisory() {
    if (this.publishingAdvisory()) return;
    const form = this.advisoryForm;
    if (form.ends_at && new Date(form.ends_at).getTime() <= Date.now()) {
      this.advisoriesError.set('The end time must be in the future, not in the past.');
      return;
    }
    if (form.title.trim().length < 5 || form.body.trim().length < 10) {
      this.advisoriesError.set('The title must be at least 5 characters and the details at least 10 characters.');
      return;
    }
    if (form.scope === 'district' && !form.district_id) {
      this.advisoriesError.set('Choose a district, or set the scope to all of Hazara.');
      return;
    }
    if (form.scope === 'destination' && !form.destination_id) {
      this.advisoriesError.set('Choose a destination, or set the scope to all of Hazara.');
      return;
    }
    this.publishingAdvisory.set(true);
    this.advisoriesError.set('');
    this.assistanceApi
      .createAdvisory({
        title: form.title.trim(),
        body: form.body.trim(),
        advisory_type: form.advisory_type,
        severity: form.severity,
        district_id: form.scope === 'district' ? Number(form.district_id) : null,
        destination_id:
          form.scope === 'destination' ? Number(form.destination_id) : null,
        source: form.source.trim() || null,
        starts_at: null,
        ends_at: form.ends_at ? new Date(form.ends_at).toISOString() : null,
        status: 'published',
      })
      .subscribe({
        next: () => {
          this.publishingAdvisory.set(false);
          this.showAdvisoryForm.set(false);
          this.advisoryMessage.set('Advisory published — it will appear on the homepage and the advisories page.');
          this.advisoryForm = {
            title: '', body: '', advisory_type: 'weather', severity: 'warning',
            scope: 'global', district_id: '', destination_id: '', source: '', ends_at: '',
          };
          this.loadAdvisories();
          this.adminApi.stats().subscribe({ next: (st) => this.stats.set(st) });
        },
        error: (e) => {
          this.publishingAdvisory.set(false);
          this.advisoriesError.set(
            apiErrorMessage(e, 'Could not publish the advisory. Please try again.'),
          );
        },
      });
  }

  archiveAdvisory(advisory: Advisory) {
    if (!confirm(`Archive "${advisory.title}"? It will be removed from the public site.`)) return;
    this.assistanceApi.archiveAdvisory(advisory.id).subscribe({
      next: () => {
        this.loadAdvisories();
        this.adminApi.stats().subscribe({ next: (st) => this.stats.set(st) });
      },
      error: (e) =>
        this.advisoriesError.set(apiErrorMessage(e, 'Could not archive it.')),
    });
  }

  // Login wala user: greeting, role aur sidebar mein naam is se aata hai.
  currentUser = this.auth.currentUser;
  roleLabel = computed(() => {
    const user = this.currentUser();
    return user ? ROLE_LABELS[user.role] : '';
  });
  initials = computed(() => {
    const name = this.currentUser()?.name?.trim() ?? '';
    if (!name) return 'SH';
    return name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? '')
      .join('');
  });
  isSuperAdmin = computed(() => this.currentUser()?.role === 'super_admin');

  // Users & Roles section (sirf super admin; backend bhi yehi check karta hai)
  users = signal<UserProfile[]>([]);
  usersTotal = signal(0);
  userSearch = signal('');
  usersError = signal('');
  roleOptions = Object.entries(ROLE_LABELS).map(([value, label]) => ({
    value: value as Role,
    label,
  }));

  // Search server par hoti hai taake pehle 100 se aage ke user bhi milein.
  visibleUsers = computed(() => this.users());

  private userSearchTimer: ReturnType<typeof setTimeout> | null = null;

  onUserSearch(event: Event) {
    this.userSearch.set((event.target as HTMLInputElement).value);
    if (this.userSearchTimer) clearTimeout(this.userSearchTimer);
    this.userSearchTimer = setTimeout(() => this.loadUsers(), 350);
  }

  loadUsers() {
    if (!this.isSuperAdmin()) return;
    this.adminApi.getUsers(100, 0, this.userSearch()).subscribe({
      next: (res) => {
        this.users.set(res.items);
        this.usersTotal.set(res.total);
        this.usersError.set('');
      },
      error: (e) => this.usersError.set(apiErrorMessage(e, 'Could not load users.')),
    });
  }

  changeRole(user: UserProfile, event: Event) {
    const role = (event.target as HTMLSelectElement).value as Role;
    if (role === user.role) return;
    if (!confirm(`Change ${user.name || user.email}'s role to ${ROLE_LABELS[role]}?`)) {
      this.loadUsers(); // select wapas purani value par
      return;
    }
    this.adminApi.changeUserRole(user.id, role).subscribe({
      next: () => this.loadUsers(),
      error: (e) => {
        this.usersError.set(apiErrorMessage(e, 'Could not change the role.'));
        this.loadUsers();
      },
    });
  }

  toggleStatus(user: UserProfile) {
    const suspending = user.is_active;
    const question = suspending
      ? `Suspend ${user.name || user.email}? They will no longer be able to log in.`
      : `Reactivate ${user.name || user.email}?`;
    if (!confirm(question)) return;
    this.adminApi.changeUserStatus(user.id, !suspending).subscribe({
      next: () => this.loadUsers(),
      error: (e) => this.usersError.set(apiErrorMessage(e, 'Could not change the status.')),
    });
  }

  pendingReports = computed(() => {
    const text = this.searchText().trim().toLowerCase();
    return this.pendingQueue().filter(
      (r) =>
        !text ||
        r.segment_label.toLowerCase().includes(text) ||
        r.reporter_name.toLowerCase().includes(text) ||
        (r.note ?? '').toLowerCase().includes(text),
    );
  });

  // Live road map panel ke segments: Mansehra -> Babusar + Galiyat ka pehla hissa.
  mapSegments = computed(() => {
    const picked: { label: string; status: CurrentRoadStatus; sub: string }[] = [];
    for (const route of this.roadRoutes()) {
      for (const segment of route.segments) {
        if (route.slug === 'mansehra-babusar-top' && segment.sort_order > 1) {
          picked.push({
            label: `${segment.from_place} → ${segment.to_place}`,
            status: segment.current_status,
            sub:
              segment.current_status === 'unknown'
                ? segment.stale
                  ? 'Report is out of date'
                  : 'No verified report'
                : `${ROAD_STATUS_LABELS[segment.current_status]} · ${verifiedAgo(segment.last_verified_at)}`,
          });
        }
        if (route.slug === 'abbottabad-galiyat' && segment.sort_order === 1) {
          picked.push({
            label: `${segment.from_place} → ${segment.to_place}`,
            status: segment.current_status,
            sub:
              segment.current_status === 'unknown'
                ? segment.stale
                  ? 'Report is out of date'
                  : 'No verified report'
                : `${ROAD_STATUS_LABELS[segment.current_status]} · ${verifiedAgo(segment.last_verified_at)}`,
          });
        }
      }
    }
    return picked;
  });

  statusColor(status: CurrentRoadStatus): string {
    return {
      open: '#2ee59d',
      difficult: '#ffb020',
      restricted: '#ffb020',
      closed: '#ff7a5c',
      unknown: '#5b7266',
    }[status];
  }

  isManager = computed(() =>
    ['super_admin', 'regional_admin'].includes(this.currentUser()?.role ?? ''),
  );

  pendingBookings = computed(
    () => this.bookingRequests().filter((b) => b.status === 'pending').length,
  );

  visibleBookings = computed(() => {
    const text = this.searchText().trim().toLowerCase();
    if (!text) return this.bookingRequests().slice(0, 8);
    return this.bookingRequests()
      .filter(
        (b) =>
          b.guest_name.toLowerCase().includes(text) ||
          b.hotel_name.toLowerCase().includes(text),
      )
      .slice(0, 8);
  });

  bookingStatusLabel(status: BookingStatus): string {
    return BOOKING_STATUS_LABELS[status];
  }

  bookingInitials(booking: BookingRequest): string {
    return booking.guest_name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? '')
      .join('');
  }

  loadBookings() {
    if (!this.isManager()) return;
    this.hotelApi.adminBookingRequests().subscribe({
      next: (b) => {
        this.bookingRequests.set(b);
        this.bookingsError.set('');
      },
      error: (e) =>
        this.bookingsError.set(apiErrorMessage(e, 'Could not load booking requests.')),
    });
  }

  decideBooking(booking: BookingRequest, status: 'confirmed' | 'rejected') {
    const label = status === 'confirmed' ? 'Confirm' : 'Reject';
    const note = prompt(
      `${label} ${booking.guest_name}'s request?\nNote for the guest (optional):`,
      '',
    );
    if (note === null) return;
    this.decidingBooking.set(booking.id);
    this.hotelApi.adminDecideBooking(booking.id, status, note.trim() || undefined).subscribe({
      next: () => {
        this.decidingBooking.set(null);
        this.loadBookings();
        this.adminApi.stats().subscribe({ next: (s) => this.stats.set(s) });
      },
      error: (e) => {
        this.decidingBooking.set(null);
        this.bookingsError.set(apiErrorMessage(e, 'Could not save the decision.'));
      },
    });
  }

  pendingTransport = computed(
    () => this.transportRequests().filter((r) => r.status === 'pending').length,
  );

  visibleTransport = computed(() => {
    const text = this.searchText().trim().toLowerCase();
    if (!text) return this.transportRequests().slice(0, 8);
    return this.transportRequests()
      .filter(
        (r) =>
          r.guest_name.toLowerCase().includes(text) ||
          r.from_place.toLowerCase().includes(text) ||
          r.to_place.toLowerCase().includes(text),
      )
      .slice(0, 8);
  });

  transportStatusLabel(status: TransportRequestStatus): string {
    return TRANSPORT_STATUS_LABELS[status];
  }

  transportInitials(req: TransportRequest): string {
    return req.guest_name
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? '')
      .join('');
  }

  estimateLabel(req: TransportRequest): string {
    return fareLabel({
      fare_min: req.fare_estimate_min,
      fare_max: req.fare_estimate_max,
      fare_type: req.fare_type,
    });
  }

  loadTransportRequests() {
    if (!this.isManager()) return;
    this.transportApi.adminRequests().subscribe({
      next: (r) => {
        this.transportRequests.set(r);
        this.transportError.set('');
      },
      error: (e) =>
        this.transportError.set(apiErrorMessage(e, 'Could not load transport requests.')),
    });
  }

  decideTransport(req: TransportRequest, status: 'confirmed' | 'rejected') {
    const label = status === 'confirmed' ? 'Confirm' : 'Reject';
    const note = prompt(
      `${label} ${req.guest_name}'s transport request?\nNote for the passenger (optional):`,
      '',
    );
    if (note === null) return;
    this.decidingTransport.set(req.id);
    this.transportApi.adminDecideRequest(req.id, status, note.trim() || undefined).subscribe({
      next: () => {
        this.decidingTransport.set(null);
        this.loadTransportRequests();
        this.adminApi.stats().subscribe({ next: (s) => this.stats.set(s) });
      },
      error: (e) => {
        this.decidingTransport.set(null);
        this.transportError.set(apiErrorMessage(e, 'Could not save the decision.'));
      },
    });
  }

  onSearch(event: Event) {
    this.searchText.set((event.target as HTMLInputElement).value);
  }

  scrollTo(id: string) {
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' });
  }

  // Module 8: reviews ki moderation queue aur audit log (super admin).
  pendingReviews = signal<Review[]>([]);
  reviewsError = signal('');
  decidingReview = signal<number | null>(null);
  auditLogs = signal<AuditLogEntry[]>([]);
  auditTotal = signal(0);
  auditError = signal('');

  loadReviews() {
    this.community.adminReviews('pending').subscribe({
      next: (rows) => {
        this.pendingReviews.set(rows);
        this.reviewsError.set('');
      },
      error: (e) =>
        this.reviewsError.set(apiErrorMessage(e, 'Could not load reviews.')),
    });
  }

  decideReview(review: Review, status: 'approved' | 'rejected') {
    let reason: string | undefined;
    if (status === 'rejected') {
      const answer = prompt(
        'Enter the reason for rejection (the author will see it in their notification):',
      );
      if (answer === null) return;
      if (answer.trim().length < 3) {
        this.reviewsError.set('A reason for rejection is required.');
        return;
      }
      reason = answer.trim();
    } else if (!confirm(`Publish ${review.author_name}'s review?`)) {
      return;
    }
    this.decidingReview.set(review.id);
    this.community.decideReview(review.id, status, reason).subscribe({
      next: () => {
        this.decidingReview.set(null);
        this.loadReviews();
        this.adminApi.stats().subscribe({ next: (s) => this.stats.set(s) });
      },
      error: (e) => {
        this.decidingReview.set(null);
        this.reviewsError.set(apiErrorMessage(e, 'Could not save the decision.'));
      },
    });
  }

  reviewTarget(review: Review): string {
    return review.destination_name || review.hotel_name || '—';
  }

  stars(rating: number): boolean[] {
    return starStates(rating);
  }

  loadAuditLogs() {
    if (!this.isSuperAdmin()) return;
    this.community.auditLogs(1).subscribe({
      next: (res) => {
        this.auditLogs.set(res.items);
        this.auditTotal.set(res.total);
        this.auditError.set('');
      },
      error: (e) =>
        this.auditError.set(apiErrorMessage(e, 'Could not load the audit log.')),
    });
  }

  // Dashboard ke chart asal stats se bante hain (Module 8) — sample
  // visitors/views kahin nahi.
  requestBars = computed(() => {
    const stats = this.stats();
    const rows = [
      { label: 'Booking · Pending', count: stats?.booking_requests_by_status?.['pending'] ?? 0, color: '#F5A623' },
      { label: 'Booking · Confirmed', count: stats?.booking_requests_by_status?.['confirmed'] ?? 0, color: '#177E6C' },
      { label: 'Booking · Rejected', count: stats?.booking_requests_by_status?.['rejected'] ?? 0, color: '#D64545' },
      { label: 'Transport · Pending', count: stats?.transport_requests_by_status?.['pending'] ?? 0, color: '#E07B39' },
      { label: 'Transport · Confirmed', count: stats?.transport_requests_by_status?.['confirmed'] ?? 0, color: '#35C4A8' },
      { label: 'Transport · Rejected', count: stats?.transport_requests_by_status?.['rejected'] ?? 0, color: '#B02A2A' },
    ];
    const max = Math.max(1, ...rows.map((row) => row.count));
    return rows.map((row) => ({ ...row, width: Math.round((row.count / max) * 100) }));
  });

  // District ginti asal destinations list se banti hai taake khaali
  // district bhi chart mein jhooti ginti ke sath na aaye.
  districtBars = computed(() => {
    const counts = new Map<string, number>();
    for (const d of this.destinations()) {
      const name = d.district?.name ?? 'No district';
      counts.set(name, (counts.get(name) ?? 0) + 1);
    }
    const rows = [...counts.entries()]
      .map(([district, count]) => ({ district, count }))
      .sort((a, b) => b.count - a.count);
    const max = Math.max(1, ...rows.map((row) => row.count));
    const colors = ['#2EE59D', '#35C4A8', '#8FE6BB', '#7BC98F', '#1CB87C', '#5AD6B5'];
    return rows.map((row, index) => ({
      ...row,
      width: row.count ? Math.max(6, Math.round((row.count / max) * 100)) : 0,
      color: colors[index % colors.length],
    }));
  });

  roleBars = computed(() => {
    const byRole = this.stats()?.users_by_role ?? {};
    const rows = Object.entries(byRole)
      .map(([role, count]) => ({
        label: ROLE_LABELS[role as Role] ?? role,
        count,
      }))
      .sort((a, b) => b.count - a.count);
    const max = Math.max(1, ...rows.map((row) => row.count));
    return rows.map((row) => ({
      ...row,
      width: Math.round((row.count / max) * 100),
    }));
  });

  ngOnInit() {
    this.loadAll();
    this.loadUsers();
    this.loadReviews();
    this.loadAuditLogs();
  }

  loadAll() {
    this.adminApi.stats().subscribe({
      next: (s) => this.stats.set(s),
      error: (e) => this.fail(e),
    });
    this.destinationApi.getDestinations().subscribe({
      next: (d) => this.destinations.set(d),
      error: () => this.errorMessage.set('No data from the server. Is the backend running?'),
    });
    this.loadQueue();
    this.loadAdvisories();
    this.loadBookings();
    this.loadTransportRequests();
    this.roadApi.getRoutes().subscribe({
      next: (r) => this.roadRoutes.set(r),
      error: () => this.roadRoutes.set([]),
    });
  }

  statusLabel(status: CurrentRoadStatus): string {
    return ROAD_STATUS_LABELS[status];
  }

  sourceLabel(report: PendingRoadReport): string {
    return {
      verified_reporter: 'Verified reporter',
      local_contributor: 'Local contributor',
      official: 'Safar Hazara team',
      tourist: 'Community report',
    }[report.source] ?? 'Community report';
  }

  loadQueue() {
    this.roadApi.getPendingReports().subscribe({
      next: (r) => {
        this.pendingQueue.set(r);
        this.queueError.set('');
      },
      error: (e) => this.fail(e),
    });
  }

  approveReport(report: PendingRoadReport) {
    if (this.decidingReport() !== null) return;
    this.decidingReport.set(report.id);
    this.roadApi.approveReport(report.id).subscribe({
      next: () => {
        this.decidingReport.set(null);
        this.loadAll();
      },
      error: (e) => {
        this.decidingReport.set(null);
        this.queueError.set(apiErrorMessage(e, 'Could not approve it.'));
      },
    });
  }

  rejectReport(report: PendingRoadReport) {
    const reason = prompt(
      'Enter the reason for rejection (it stays on record and will not be public):',
    );
    if (reason === null) {
      return;
    }
    if (reason.trim().length < 3) {
      this.queueError.set('A reason for rejection is required (at least 3 characters).');
      return;
    }
    this.roadApi.rejectReport(report.id, reason.trim()).subscribe({
      next: () => this.loadAll(),
      error: (e) => this.queueError.set(apiErrorMessage(e, 'Could not reject it.')),
    });
  }

  logout() {
    this.auth.logout();
    this.router.navigate(['/']);
  }

  private fail(err: { status?: number; error?: { detail?: string } }) {
    if (err?.status === 401) {
      this.auth.logout();
      this.router.navigate(['/login']);
      return;
    }
    this.errorMessage.set(apiErrorMessage(err, 'Something went wrong. Please try again.'));
  }
}
