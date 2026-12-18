import { TestBed } from '@angular/core/testing';
import { ICON_PATHS, Icon, iconSvg, starStates } from './icon';

describe('Icon', () => {
  it('renders the named icon as inline SVG paths', async () => {
    await TestBed.configureTestingModule({ imports: [Icon] }).compileComponents();
    const fixture = TestBed.createComponent(Icon);
    fixture.componentRef.setInput('name', 'phone');
    fixture.detectChanges();
    const svg = (fixture.nativeElement as HTMLElement).querySelector('svg');
    expect(svg).toBeTruthy();
    expect(svg?.getAttribute('aria-hidden')).toBe('true');
    expect(svg?.querySelectorAll('path').length).toBe(ICON_PATHS.phone.length);
    expect(svg?.getAttribute('fill')).toBe('none');
  });

  it('fills the shape when filled is set (saved heart, rating star)', async () => {
    await TestBed.configureTestingModule({ imports: [Icon] }).compileComponents();
    const fixture = TestBed.createComponent(Icon);
    fixture.componentRef.setInput('name', 'heart');
    fixture.componentRef.setInput('filled', true);
    fixture.detectChanges();
    const svg = (fixture.nativeElement as HTMLElement).querySelector('svg');
    expect(svg?.getAttribute('fill')).toBe('currentColor');
  });

  it('every icon name has at least one path', () => {
    for (const [name, paths] of Object.entries(ICON_PATHS)) {
      expect(paths.length, name).toBeGreaterThan(0);
      for (const d of paths) expect(d.startsWith('M'), name).toBe(true);
    }
  });
});

describe('starStates', () => {
  it('marks the rating count as filled', () => {
    expect(starStates(3)).toEqual([true, true, true, false, false]);
    expect(starStates(5)).toEqual([true, true, true, true, true]);
    expect(starStates(0)).toEqual([false, false, false, false, false]);
  });

  it('clamps out-of-range ratings', () => {
    expect(starStates(9)).toEqual([true, true, true, true, true]);
    expect(starStates(-2)).toEqual([false, false, false, false, false]);
  });
});

describe('iconSvg', () => {
  it('builds a decorative SVG string for Leaflet pins', () => {
    const svg = iconSvg('mountain');
    expect(svg).toContain('<svg');
    expect(svg).toContain('aria-hidden="true"');
    expect(svg).toContain(ICON_PATHS.mountain[0]);
  });
});
