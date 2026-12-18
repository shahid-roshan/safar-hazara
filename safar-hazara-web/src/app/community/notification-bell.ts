import {
  Component,
  ElementRef,
  HostListener,
  OnInit,
  inject,
  signal,
} from '@angular/core';
import { DatePipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { AppNotification, CommunityApi } from './community-api';
import { Icon } from '../shared/icon';
import { isInternalLink } from '../shared/error-message';

// Nav ki ghanti: na-parhi khabron ki ginti aur chhoti list. Khabar par
// tap karne se woh parhi hui ho jati hai aur us ke page par le jati hai.
// Panel bahar click ya Escape se band ho jata hai.
@Component({
  selector: 'app-notification-bell',
  imports: [Icon, DatePipe, RouterLink],
  template: `
    @if (currentUser()) {
      <div class="bell-wrap">
        <button
          class="bell"
          type="button"
          aria-label="Notifications"
          aria-haspopup="true"
          [attr.aria-expanded]="open()"
          (click)="toggle($event)"
        >
          <app-icon name="bell" />
          @if (unread() > 0) {
            <span class="bell-count">{{ unread() > 9 ? '9+' : unread() }}</span>
          }
        </button>
        @if (open()) {
          <div class="bell-panel">
            <div class="bell-head">
              <b>Notifications</b>
              @if (unread() > 0) {
                <button type="button" (click)="markAll()">Mark all as read</button>
              }
            </div>
            @if (loading()) {
              <p class="bell-empty">Loading…</p>
            } @else if (loadError()) {
              <p class="bell-empty">{{ loadError() }}</p>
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
                  No notifications yet. Booking decisions and advisories for
                  your saved places will appear here.
                </p>
              }
              <a class="bell-all" routerLink="/notifications" (click)="open.set(false)">
                View all notifications →
              </a>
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
  private host = inject(ElementRef<HTMLElement>);

  currentUser = this.auth.currentUser;
  unread = this.community.unreadNotifications;
  open = signal(false);
  loading = signal(false);
  loadError = signal('');
  notes = signal<AppNotification[]>([]);

  ngOnInit() {
    this.community.refreshUnreadCount();
    this.community.ensureFavouritesLoaded();
  }

  @HostListener('document:click', ['$event'])
  onDocumentClick(event: Event) {
    if (this.open() && !this.host.nativeElement.contains(event.target as Node)) {
      this.open.set(false);
    }
  }

  @HostListener('document:keydown.escape')
  onEscape() {
    this.open.set(false);
  }

  toggle(event: Event) {
    event.stopPropagation();
    const next = !this.open();
    this.open.set(next);
    if (next) {
      this.loading.set(true);
      this.loadError.set('');
      this.community.notifications(10).subscribe({
        next: (res) => {
          this.notes.set(res.notifications);
          this.loading.set(false);
        },
        error: () => {
          this.loading.set(false);
          this.loadError.set('Notifications could not be loaded. Please try again.');
        },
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
    if (isInternalLink(note.link)) {
      this.router.navigateByUrl(note.link);
    }
  }

  markAll() {
    this.community.markAllNotificationsRead().subscribe({
      next: () =>
        this.notes.update((rows) => rows.map((row) => ({ ...row, is_read: true }))),
      error: () =>
        this.loadError.set('Notifications could not be marked as read. Please try again.'),
    });
  }
}
