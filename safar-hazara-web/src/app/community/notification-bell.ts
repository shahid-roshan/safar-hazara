import { Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { AppNotification, CommunityApi } from './community-api';

// Nav ki ghanti: na-parhi khabron ki ginti aur chhoti list. Khabar par
// tap karne se woh parhi hui ho jati hai aur us ke page par le jati hai.
@Component({
  selector: 'app-notification-bell',
  imports: [DatePipe],
  template: `
    @if (currentUser()) {
      <div class="bell-wrap">
        <button
          class="bell"
          type="button"
          aria-label="Notifications"
          (click)="toggle($event)"
        >
          🔔
          @if (unread() > 0) {
            <span class="bell-count">{{ unread() > 9 ? '9+' : unread() }}</span>
          }
        </button>
        @if (open()) {
          <div class="bell-panel" (click)="$event.stopPropagation()">
            <div class="bell-head">
              <b>Khabrein</b>
              @if (unread() > 0) {
                <button type="button" (click)="markAll()">Sab parha hua</button>
              }
            </div>
            @if (loading()) {
              <p class="bell-empty">Load ho raha hai…</p>
            } @else {
              @for (note of notes(); track note.id) {
                <button
                  class="bell-item"
                  type="button"
                  [class.unread]="!note.is_read"
                  (click)="openNote(note)"
                >
                  <b>{{ note.title }}</b>
                  <span>{{ note.body }}</span>
                  <small>{{ note.created_at | date: 'd MMM, h:mm a' }}</small>
                </button>
              } @empty {
                <p class="bell-empty">
                  Abhi koi khabar nahi. Booking ka faisla ya apni save ki
                  jagah par advisory aaye to yahan nazar aayegi.
                </p>
              }
              <a class="bell-all" href="/notifications">Saari khabrein dekhein →</a>
            }
          </div>
        }
      </div>
    }
  `,
  styleUrl: './community.css',
})
export class NotificationBell implements OnInit {
  private community = inject(CommunityApi);
  private auth = inject(AuthApi);
  private router = inject(Router);

  currentUser = this.auth.currentUser;
  unread = this.community.unreadNotifications;
  open = signal(false);
  loading = signal(false);
  notes = signal<AppNotification[]>([]);

  ngOnInit() {
    this.community.refreshUnreadCount();
    this.community.ensureFavouritesLoaded();
  }

  toggle(event: Event) {
    event.stopPropagation();
    const next = !this.open();
    this.open.set(next);
    if (next) {
      this.loading.set(true);
      this.community.notifications(10).subscribe({
        next: (res) => {
          this.notes.set(res.notifications);
          this.loading.set(false);
        },
        error: () => this.loading.set(false),
      });
    }
  }

  openNote(note: AppNotification) {
    this.open.set(false);
    if (!note.is_read) {
      this.community.markNotificationRead(note.id).subscribe({
        error: () => undefined,
      });
      this.notes.update((rows) =>
        rows.map((row) => (row.id === note.id ? { ...row, is_read: true } : row)),
      );
    }
    if (note.link) {
      this.router.navigateByUrl(note.link);
    }
  }

  markAll() {
    this.community.markAllNotificationsRead().subscribe({
      next: () =>
        this.notes.update((rows) => rows.map((row) => ({ ...row, is_read: true }))),
      error: () => undefined,
    });
  }
}
