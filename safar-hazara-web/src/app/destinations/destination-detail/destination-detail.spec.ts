import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { provideRouter } from '@angular/router';
import { DestinationDetail } from './destination-detail';

describe('DestinationDetail', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DestinationDetail],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    }).compileComponents();
  });

  it('should create', () => {
    const fixture = TestBed.createComponent(DestinationDetail);
    expect(fixture.componentInstance).toBeTruthy();
  });
});
