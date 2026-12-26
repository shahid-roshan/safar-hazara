import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { AiChat, SUGGESTED_QUESTIONS } from './ai-chat';
import { API_URL } from '../config';

describe('AiChat', () => {
  let httpMock: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AiChat],
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    }).compileComponents();
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => httpMock.verify());

  it('shows the floating button and opens with suggestions', async () => {
    const fixture = TestBed.createComponent(AiChat);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    const fab = el.querySelector('.ai-fab') as HTMLButtonElement;
    expect(fab.textContent).toContain('Ask Safar');
    fab.click();
    await fixture.whenStable();
    expect(el.querySelector('.ai-panel')).toBeTruthy();
    const suggestions = el.querySelectorAll('.ai-suggestions button');
    expect(suggestions.length).toBe(SUGGESTED_QUESTIONS.length);
    expect(el.textContent).toContain('verified data only');
  });

  it('posts the question and shows reply with sources', async () => {
    const fixture = TestBed.createComponent(AiChat);
    await fixture.whenStable();
    const component = fixture.componentInstance;
    component.toggle();
    component.ask('Is the road to Naran open?');
    expect(component.sending()).toBe(true);

    const request = httpMock.expectOne(`${API_URL}/ai/chat`);
    expect(request.request.method).toBe('POST');
    expect(request.request.body.message).toBe('Is the road to Naran open?');
    request.flush({
      reply: 'Kaghan to Naran: status unknown — not verified.',
      sources: [
        {
          type: 'road_segment',
          id: 3,
          title: 'Kaghan to Naran',
          url: '/road-status',
          detail: 'status: unknown',
        },
        {
          type: 'hotel',
          id: 1,
          title: 'Evil link',
          url: 'https://evil.example',
          detail: null,
        },
      ],
      tools_used: ['roads'],
      language: 'en',
    });
    await fixture.whenStable();

    const el = fixture.nativeElement as HTMLElement;
    expect(el.textContent).toContain('not verified');
    const sourceLinks = el.querySelectorAll('.ai-sources a');
    // Sirf apni site ka source link dikhta hai, bahar wala nahi.
    expect(sourceLinks.length).toBe(1);
    expect(sourceLinks[0].textContent).toContain('Kaghan to Naran');
    expect(component.sending()).toBe(false);
  });

  it('shows a plain error message when the API fails', async () => {
    const fixture = TestBed.createComponent(AiChat);
    await fixture.whenStable();
    const component = fixture.componentInstance;
    component.toggle();
    component.ask('Hotels in Naran?');
    httpMock
      .expectOne(`${API_URL}/ai/chat`)
      .flush(
        { detail: 'Too many attempts. Please wait a while and try again.' },
        { status: 429, statusText: 'Too Many Requests' },
      );
    await fixture.whenStable();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'Too many attempts',
    );
  });
});
