import { Component, Input, OnChanges, OnInit, SimpleChanges, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { AuthApi } from '../auth/auth-api';
import { CommunityApi, Review, ReviewList } from './community-api';
import { Icon, starStates } from '../shared/icon';
import { apiErrorMessage } from '../shared/error-message';

// Reviews ka hissa destination aur hotel dono pages par ek hi hai:
// asal average, approved reviews ki list, aur login wale ke liye likhne
// ka form. Naya review pehle moderator ke paas jata hai — ye baat form
// par saaf likhi hai taake user ko ghalat umeed na ho.
@Component({
  selector: 'app-reviews',
  imports: [Icon, DatePipe, RouterLink],
  template: `
    <section class="reviews">
      <div class="reviews-head">
        <div>
          <div class="eyebrow">Reviews</div>
          <h2>Musafiron ki raaye</h2>
        </div>
        <div class="reviews-score">
          @if (data()?.rating_count) {
            <b><app-icon name="star" [filled]="true" /> {{ data()!.rating_average?.toFixed(2) }}</b>
            <span>{{ data()!.rating_count }} approved review{{ data()!.rating_count === 1 ? '' : 's' }}</span>
          } @else {
            <b>—</b>
            <span>Abhi koi review nahi</span>
          }
        </div>
      </div>

      @if (loading()) {
        <p class="reviews-note">Reviews load ho rahe hain…</p>
      } @else if (errorMessage()) {
        <p class="reviews-note">{{ errorMessage() }}</p>
      } @else {
        @for (review of data()?.reviews ?? []; track review.id) {
          <article class="review-card">
            <div class="review-top">
              <span class="review-stars">@for (filled of stars(review.rating); track $index) {<app-icon name="star" [filled]="filled" />}</span>
              <b>{{ review.author_name }}</b>
              <small>{{ review.created_at | date: 'd MMM yyyy' }}</small>
            </div>
            @if (review.title) {
              <h3>{{ review.title }}</h3>
            }
            <p>{{ review.body }}</p>
          </article>
        } @empty {
          <p class="reviews-note">
            Is jagah ka pehla review aap likhein — asal tajurba dusre
            musafiron ke bohat kaam aata hai.
          </p>
        }
      }

      @if (data()?.my_review; as mine) {
        <div class="my-review">
          <b>Aap ka review:</b>
          <span class="review-stars">@for (filled of stars(mine.rating); track $index) {<app-icon name="star" [filled]="filled" />}</span>
          @switch (mine.status) {
            @case ('pending') {
              <span class="pill pending">Moderator ki nazar mein hai</span>
            }
            @case ('approved') {
              <span class="pill open">Publish ho chuka hai</span>
            }
            @case ('rejected') {
              <span class="pill closed">Publish nahi hua</span>
            }
          }
          @if (mine.status === 'rejected' && mine.rejection_reason) {
            <p class="reviews-note">Wajah: {{ mine.rejection_reason }}</p>
          }
          <p>{{ mine.body }}</p>
          <div class="review-actions">
            <button type="button" (click)="startEdit(mine)">Review badlein</button>
            <button type="button" class="danger" (click)="removeMine(mine)">
              Review hatayein
            </button>
          </div>
        </div>
      }

      @if (currentUser()) {
        @if (!data()?.my_review || editing()) {
          <form class="review-form" (submit)="submit(); $event.preventDefault()">
            <h3>{{ editing() ? 'Apna review badlein' : 'Apna review likhein' }}</h3>
            <div class="star-row" role="radiogroup" aria-label="Rating">
              @for (value of [1, 2, 3, 4, 5]; track value) {
                <button
                  type="button"
                  class="star"
                  [class.on]="rating() >= value"
                  [attr.aria-label]="value + ' sitaare'"
                  [attr.aria-pressed]="rating() >= value"
                  (click)="rating.set(value)"
                >
                  <app-icon name="star" [filled]="true" />
                </button>
              }
              <span>{{ rating() }} / 5</span>
            </div>
            <input
              type="text"
              maxlength="120"
              aria-label="Review ka unwaan (ikhtiyari)"
              placeholder="Unwaan (ikhtiyari) — masalan: Barf mein Naran"
              [value]="title()"
              (input)="title.set($any($event.target).value)"
            />
            <textarea
              rows="4"
              minlength="10"
              maxlength="2000"
              required
              aria-label="Apna review"
              placeholder="Apna asal tajurba likhein — road, mosam, hotel, khana, jo dekha wohi…"
              [value]="body()"
              (input)="body.set($any($event.target).value)"
            ></textarea>
            @if (formError()) {
              <p class="form-error">{{ formError() }}</p>
            }
            @if (formMessage()) {
              <p class="form-ok">{{ formMessage() }}</p>
            }
            <button class="btn teal" type="submit" [disabled]="saving()">
              {{ saving() ? 'Bhej raha hai…' : 'Review bhejein' }}
            </button>
            <p class="reviews-note">
              Review pehle moderator check karta hai, phir publish hota hai.
              Farzi ya na-munasib review publish nahi hota.
            </p>
          </form>
        }
      } @else {
        <p class="reviews-note">
          Review likhne ke liye <a routerLink="/login">login karein</a> ya
          <a routerLink="/register">account banayein</a> — taake har raaye
          ke peeche asal musafir ho.
        </p>
      }
    </section>
  `,
  styleUrl: './community.css',
})
export class Reviews implements OnInit, OnChanges {
  // Dono mein se ek diya jata hai: destination ka slug ya hotel ki id.
  @Input() destinationSlug: string | null = null;
  @Input() hotelId: number | null = null;

  private community = inject(CommunityApi);
  private auth = inject(AuthApi);

  currentUser = this.auth.currentUser;
  data = signal<ReviewList | null>(null);
  loading = signal(true);
  errorMessage = signal('');
  editing = signal(false);
  rating = signal(5);
  title = signal('');
  body = signal('');
  saving = signal(false);
  formError = signal('');
  formMessage = signal('');

  ngOnInit() {
    this.load();
  }

  // Jagah badle (qareebi jagah par click) to reviews bhi nayi jagah ke hon.
  ngOnChanges(changes: SimpleChanges) {
    if (
      (changes['destinationSlug'] || changes['hotelId']) &&
      !changes['destinationSlug']?.firstChange &&
      !changes['hotelId']?.firstChange
    ) {
      this.editing.set(false);
      this.formError.set('');
      this.formMessage.set('');
      this.load();
    }
  }

  load() {
    this.loading.set(true);
    const request = this.destinationSlug
      ? this.community.destinationReviews(this.destinationSlug)
      : this.community.hotelReviews(this.hotelId as number);
    request.subscribe({
      next: (res) => {
        this.data.set(res);
        this.loading.set(false);
      },
      error: () => {
        this.errorMessage.set('Reviews abhi load nahi hue.');
        this.loading.set(false);
      },
    });
  }

  stars(rating: number): boolean[] {
    return starStates(rating);
  }

  startEdit(review: Review) {
    this.rating.set(review.rating);
    this.title.set(review.title ?? '');
    this.body.set(review.body);
    this.editing.set(true);
    this.formMessage.set('');
    this.formError.set('');
  }

  submit() {
    if (this.saving()) return;
    if (this.body().trim().length < 10) {
      this.formError.set('Review kam se kam 10 huroof ka likhein.');
      return;
    }
    this.saving.set(true);
    this.formError.set('');
    const request = this.destinationSlug
      ? this.community.writeDestinationReview(
          this.destinationSlug,
          this.rating(),
          this.title(),
          this.body().trim(),
        )
      : this.community.writeHotelReview(
          this.hotelId as number,
          this.rating(),
          this.title(),
          this.body().trim(),
        );
    request.subscribe({
      next: () => {
        this.saving.set(false);
        this.editing.set(false);
        this.formMessage.set(
          'Shukriya! Aap ka review moderator ke paas chala gaya hai — approve hote hi yahan nazar aayega.',
        );
        this.load();
      },
      error: (e) => {
        this.saving.set(false);
        this.formError.set(apiErrorMessage(e, 'Review save nahi hua. Dobara koshish karein.'));
      },
    });
  }

  removeMine(review: Review) {
    if (!confirm('Apna review hata dein?')) return;
    this.community.deleteReview(review.id).subscribe({
      next: () => this.load(),
      error: () => this.formError.set('Review nahi hata. Dobara koshish karein.'),
    });
  }
}
