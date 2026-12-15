import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('public pages apni final nav khud laate hain, purani shell nahi', async () => {
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const compiled = fixture.nativeElement as HTMLElement;
    // Root par bare layout hai: sirf router-outlet, legacy topbar nahi.
    expect(compiled.querySelector('router-outlet')).toBeTruthy();
    expect(compiled.querySelector('.legacy-shell')).toBeFalsy();
  });
});
