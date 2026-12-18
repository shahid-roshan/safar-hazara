import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { NotificationBell } from '../community/notification-bell';
import { AppNotification, CommunityApi } from '../community/community-api';
import { Icon, IconName } from '../shared/icon';
import { isInternalLink } from '../shared/error-message';

// Saari khabrein ek page par: booking/transport ka faisla, advisory,
// road report aur review ki moderation. Sirf app ke andar ki khabrein
// hain — email/SMS ka dawa platform nahi karta.
@Component({
  selector: 'app-notifications',
  imports: [Icon, DatePipe, RouterLink, NotificationBell],
  template: `
    <header class="floatnav">
      <a class="logo" routerLink="/">
        <span class="mark">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none"><path d="M3 19L9.5 7l3.5 5.5L15.5 9 21 19H3z" fill="#fff"/></svg>
        </span>
        Safar&nbsp;<small>Hazara</small>
      </a>
      <nav>
        <a routerLink="/destinations">Destinations</a>
        <a routerLink="/road-status">Road Status</a>
        <a routerLink="/planner">Planner</a>
        <a routerLink="/hotels">Hotels</a>
        <a routerLink="/map">Map</a>
      </nav>
      <div class="right">
        <app-notification-bell />
        <a routerLink="/account">{{ currentUser()?.name || 'Account' }}</a>
        <a class="ask" routerLink="/planner"><app-icon name="sparkle" /> Ask Safar</a>
      </div>
    </header>

    <main class="wrap">
      <div class="page-head">
        <div>
          <div class="eyebrow">Notifications</div>
          <h1>Your notifications</h1>
          <p>
            Booking and transport decisions, advisories for your saved places,
            and updates on your reports and reviews — all in one place.
          </p>
        </div>
        @if (unread() > 0) {
          <button class="btn outline" type="button" (click)="markAll()">
            Mark all as read ({{ unread() }})
          </button>
        }
      </div>

      @if (loading()) {
        <p class="note">Loading notifications…</p>
      } @else if (errorMessage()) {
        <p class="note error">{{ errorMessage() }}</p>
      } @else {
        @for (note of notes(); track note.id) {
          <button
            class="note-card"
            type="button"
            [class.unread]="!note.is_read"
            (click)="openNote(note)"
          >
            <span class="note-icon"><app-icon [name]="iconFor(note.type)" /></span>
            <span class="note-body">
              <b>{{ note.title }}</b>
              <span>{{ note.body }}</span>
              <small>{{ note.created_at | date: 'd MMM yyyy, h:mm a' }}</small>
            </span>
            @if (!note.is_read) {
              <span class="dot" aria-label="Unread notification"></span>
            }
          </button>
        } @empty {
          <div class="empty">
            <h2>No notifications yet</h2>
            <p>
              When a decision is made on your booking request, or an advisory
              is issued for a saved place, you will see it here.
            </p>
            <a class="btn teal" routerLink="/destinations">Browse destinations</a>
          </div>
        }
      }
    </main>
  `,
  styleUrl: './notifications.css',
})
export class Notifications implements OnInit {
  private community = inject(CommunityApi);
  private auth = inject(AuthApi);
  private router = inject(Router);

  currentUser = this.auth.currentUser;
  unread = this.community.unreadNotifications;
  notes = signal<AppNotification[]>([]);
  loading = signal(true);
  errorMessage = signal('');

  ngOnInit() {
    this.community.notifications(50).subscribe({
      next: (res) => {
        this.notes.set(res.notifications);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Could not load notifications. Please try again.');
        this.loading.set(false);
      },
    });
  }

  iconFor(type: string): IconName {
    switch (type) {
      case 'booking_decided':
        return 'ticket';
      case 'transport_decided':
        return 'car';
      case 'advisory_published':
        return 'warning';
      case 'report_moderated':
        return 'road';
      case 'review_moderated':
        return 'star';
      default:
        return 'bell';
    }
  }

  openNote(note: AppNotification) {
    if (!note.is_read) {
      this.community.markNotificationRead(note.id).subscribe({
        error: () => undefined,
      });
      this.notes.update((rows) =>
        rows.map((row) => (row.id === note.id ? { ...row, is_read: true } : row)),
      );
    }
    if (isInternalLink(note.link)) this.router.navigateByUrl(note.link);
  }

  markAll() {
    this.community.markAllNotificationsRead().subscribe({
      next: () =>
        this.notes.update((rows) => rows.map((row) => ({ ...row, is_read: true }))),
      error: () =>
        this.errorMessage.set('Could not mark notifications as read. Please try again.'),
    });
  }
}
