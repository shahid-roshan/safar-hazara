import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { Destinations } from './destinations';
import { API_URL } from '../config';

const sample = [
  { id: 1, name: 'Naran', slug: 'naran', description: 'd', latitude: 1, longitude: 1,
    best_season: 'June', transport: null, packing_tips: null, local_tips: null, image_url: null },
  { id: 2, name: 'Shogran', slug: 'shogran', description: 'd', latitude: 1, longitude: 1,
    best_season: 'May', transport: null, packing_tips: null, local_tips: null, image_url: null },
];

describe('Destinations', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Destinations],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    }).compileComponents();
  });

  it('shows one card per destination', async () => {
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(Destinations);
    fixture.detectChanges();
    http.expectOne(API_URL + '/destinations').flush(sample);
    await fixture.whenStable();
    const cards = (fixture.nativeElement as HTMLElement).querySelectorAll('.card');
    expect(cards.length).toBe(2);
  });

  it('search filters the cards by name', async () => {
    const http = TestBed.inject(HttpTestingController);
    const fixture = TestBed.createComponent(Destinations);
    fixture.detectChanges();
    http.expectOne(API_URL + '/destinations').flush(sample);
    fixture.componentInstance.searchText.set('nar');
    await fixture.whenStable();
    const cards = (fixture.nativeElement as HTMLElement).querySelectorAll('.card');
    expect(cards.length).toBe(1);
  });
});
