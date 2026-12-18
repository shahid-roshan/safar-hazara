import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { AuthApi, UserProfile } from '../auth/auth-api';
import { CommunityApi, ratingLabel } from './community-api';

describe('ratingLabel', () => {
  it('shows the real average only when reviews exist', () => {
    expect(ratingLabel(4.5, 12)).toBe('4.50 (12 reviews)');
    expect(ratingLabel(5, 1)).toBe('5.00 (1 review)');
    expect(ratingLabel(null, 0)).toBe('Abhi koi review nahi');
    expect(ratingLabel(undefined, undefined)).toBe('Abhi koi review nahi');
  });
});

describe('favourites toggle', () => {
  function setup(user: UserProfile | null) {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: AuthApi,
          useValue: { currentUser: signal(user) },
        },
      ],
    });
    return {
      api: TestBed.inject(CommunityApi),
      http: TestBed.inject(HttpTestingController),
    };
  }

  it('guest hearts persist on the device for destinations and hotels', () => {
    const { api } = setup(null);
    api.toggleDestination(3);
    api.toggleHotel(7);
    expect(api.isDestinationSaved(3)).toBe(true);
    expect(api.isHotelSaved(7)).toBe(true);
    expect(localStorage.getItem('safar-favourites')).toBe('[3]');
    expect(localStorage.getItem('safar-favourite-hotels')).toBe('[7]');
    api.toggleDestination(3);
    expect(api.isDestinationSaved(3)).toBe(false);
  });

  it('rolls the heart back when the server refuses', () => {
    const user: UserProfile = {
      id: 1,
      name: 'Test',
      email: 'test@example.com',
      phone: null,
      role: 'tourist',
      is_active: true,
    created_at: '2026-01-01T00:00:00Z',
    };
    const { api, http } = setup(user);
    api.toggleHotel(9);
    expect(api.isHotelSaved(9)).toBe(true);
    const req = http.expectOne((r) => r.url.endsWith('/auth/me/favourites/toggle'));
    expect(req.request.body).toEqual({ hotel_id: 9 });
    req.error(new ProgressEvent('error'));
    expect(api.isHotelSaved(9)).toBe(false);
    http.verify();
  });
});
