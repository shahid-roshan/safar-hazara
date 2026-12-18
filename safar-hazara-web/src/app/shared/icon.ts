import { Component, Input } from '@angular/core';

// Poori site ke icons ek hi jagah: inline SVG, stroke style, rang
// currentColor se aata hai taake har jagah ke text rang ke saath mile.
// Size font-size se banta hai (1em), is liye jahan pehle emoji tha
// wahan layout waisa hi rehta hai. Icons sirf sajawat hain — matlab
// hamesha saath wale text mein hota hai, is liye aria-hidden hai.
export const ICON_PATHS = {
  check: ['M20 6 9 17l-5-5'],
  phone: [
    'M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.37 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.33 1.85.57 2.81.7A2 2 0 0 1 22 16.92z',
  ],
  sparkle: ['M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4L12 3z', 'M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z'],
  star: [
    'M12 2.5l2.95 5.98 6.6.96-4.78 4.66 1.13 6.58L12 17.57l-5.9 3.1 1.13-6.57L2.45 9.44l6.6-.96L12 2.5z',
  ],
  warning: ['M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z', 'M12 9v4', 'M12 17h.01'],
  road: ['M5 21 9.5 3', 'M19 21 14.5 3', 'M12 5v2.5', 'M12 10.75v2.5', 'M12 16.5V19'],
  car: [
    'M4 16v3a1 1 0 0 0 1 1h1a1 1 0 0 0 1-1v-1h10v1a1 1 0 0 0 1 1h1a1 1 0 0 0 1-1v-3',
    'M3 16l1.7-6.2A2 2 0 0 1 6.6 8.3h10.8a2 2 0 0 1 1.9 1.5L21 16',
    'M3 16h18',
    'M6.5 13h.01',
    'M17.5 13h.01',
  ],
  mountain: ['M3 20 9 7l4 6 2.5-3.5L21 20H3z', 'M9 7l1.2 2.2L9 10.4 7.8 9.2 9 7z'],
  ticket: [
    'M3 9V7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v2a3 3 0 0 0 0 6v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2a3 3 0 0 0 0-6z',
    'M13 5v2',
    'M13 11v2',
    'M13 17v2',
  ],
  hotel: ['M4 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16', 'M2 21h20', 'M16 9h3a1 1 0 0 1 1 1v11', 'M8 7h.01', 'M12 7h.01', 'M8 11h.01', 'M12 11h.01', 'M10 21v-3h2v3'],
  users: [
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2',
    'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
    'M22 21v-2a4 4 0 0 0-3-3.87',
    'M16 3.13a4 4 0 0 1 0 7.75',
  ],
  heart: [
    'M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7 7-7z',
  ],
  bell: ['M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9', 'M10.3 21a1.94 1.94 0 0 0 3.4 0'],
  snow: ['M12 2v20', 'M4 6l16 12', 'M20 6 4 18', 'M12 2l-2 2.5M12 2l2 2.5M12 22l-2-2.5M12 22l2-2.5'],
  compass: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M15.5 8.5 13 13l-4.5 2.5L11 11l4.5-2.5z'],
  map: ['M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2z', 'M9 4v14', 'M15 6v14'],
  pin: ['M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0z', 'M12 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6z'],
  sun: [
    'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z',
    'M12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  ],
  drop: ['M12 22a7 7 0 0 0 7-7c0-2-1-3.9-3-5.5s-3.5-4-4-6.5c-.5 2.5-2 4.9-4 6.5C6 11.1 5 13 5 15a7 7 0 0 0 7 7z'],
  tree: ['M12 22v-4', 'M12 18 6 12h3L6 6h3l3-4 3 4h3l-3 6h3l-6 6z'],
  leaf: ['M11 20A7 7 0 0 1 4 13c0-4 3-8 8-9 3-.6 6-.5 8 0-.5 2-.4 5-1 8-1 5-4.5 8-8 8z', 'M4 21c4-6 8-10 12-12'],
  family: [
    'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2',
    'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
    'M22 21v-2a4 4 0 0 0-3-3.87',
    'M16 3.13a4 4 0 0 1 0 7.75',
  ],
  tent: ['M12 4 2 20h20L12 4z', 'M12 12l-4 8h8l-4-8z'],
  gear: [
    'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
    'M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h0a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h0a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v0a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z',
  ],
  wave: ['M8 11V5.5a1.5 1.5 0 0 1 3 0V11m0-6.5v-1a1.5 1.5 0 0 1 3 0V11m0-6a1.5 1.5 0 0 1 3 0v7m0-4a1.5 1.5 0 0 1 3 0v5a7 7 0 0 1-7 7h-1c-2.5 0-4-1-5.5-3.5L4 12.6c-.5-.9-.2-2 .7-2.4.7-.3 1.6 0 2 .7L8 12'],
  chart: ['M3 3v18h18', 'M7 15l4-5 3 3 5-7'],
  bolt: ['M13 2 4.5 13.5H11L10 22l8.5-11.5H12L13 2z'],
  receipt: [
    'M5 2h14v20l-2.3-1.5L14.3 22l-2.3-1.5L9.7 22l-2.4-1.5L5 22V2z',
    'M9 7h6M9 11h6M9 15h4',
  ],
  weather: [
    'M17.5 19a4.5 4.5 0 0 0 .4-8.98 6 6 0 0 0-11.6 1.4A4 4 0 0 0 7 19h10.5z',
    'M8 3v1M4.9 4.9l.7.7M3 8h1',
  ],
  megaphone: ['M3 11v3l4 1 2 6h2l-1.8-5.4L21 18V5L7 10H3v1z', 'M7 10v5'],
  shield: ['M12 22s8-3.6 8-10V5l-8-3-8 3v7c0 6.4 8 10 8 10z', 'M9 11.5l2 2 4-4.5'],
  flag: ['M4 22V4c4-2 8 2 12 0v10c-4 2-8-2-12 0'],
  ambulance: [
    'M3 17V7a1 1 0 0 1 1-1h10v11',
    'M14 10h4l3 3v4h-2',
    'M3 17h2M9 17h6M17 17h4',
    'M7.5 19a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6z',
    'M17.5 19a1.8 1.8 0 1 0 0-3.6 1.8 1.8 0 0 0 0 3.6z',
    'M8.5 9v4M6.5 11h4',
  ],
  police: ['M12 22s8-3.6 8-10V5l-8-3-8 3v7c0 6.4 8 10 8 10z', 'M12 8l1 2 2.2.3-1.6 1.6.4 2.2-2-1-2 1 .4-2.2L8.8 10.3 11 10l1-2z'],
  hospital: ['M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16', 'M2 21h20', 'M12 7v6M9 10h6', 'M10 21v-3h4v3'],
  wrench: [
    'M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18v3h3l5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3 3.7-3.7z',
  ],
  fuel: [
    'M5 21V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v16',
    'M3 21h14',
    'M15 9l3 3v5a2 2 0 0 0 4 0V9.8a2 2 0 0 0-.6-1.4L18 5',
    'M8 7h4v4H8z',
  ],
  building: ['M4 21V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v17', 'M2 21h20', 'M16 9h3a1 1 0 0 1 1 1v11', 'M8 7h.01M12 7h.01M8 11h.01M12 11h.01M8 15h.01M12 15h.01'],
  clock: ['M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z', 'M12 7v5l3 2'],
  grid: ['M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z'],
  corner: ['M15 4h5v5', 'M20 4l-8 8', 'M9 20H4v-5', 'M4 20l8-8'],
} as const;

export type IconName = keyof typeof ICON_PATHS;

// Rating ke sitaare: kitne bharay hue, kitne khaali. Rating hamesha
// 1–5 hoti hai; had se bahar aaye to bhi 0–5 mein band kar dete hain.
export function starStates(rating: number): boolean[] {
  const filled = Math.max(0, Math.min(5, Math.round(rating)));
  return Array.from({ length: 5 }, (_, i) => i < filled);
}

// Jahan Angular template nahi hota (Leaflet pin/popup ki HTML string),
// wahan yehi paths string ki shakal mein jaate hain.
export function iconSvg(name: IconName, filled = false): string {
  const paths = ICON_PATHS[name]
    .map((d) => `<path d="${d}"/>`)
    .join('');
  const fill = filled ? 'currentColor' : 'none';
  return (
    `<svg width="1em" height="1em" viewBox="0 0 24 24" fill="${fill}" ` +
    `stroke="currentColor" stroke-width="2" stroke-linecap="round" ` +
    `stroke-linejoin="round" aria-hidden="true" focusable="false" ` +
    `style="vertical-align:-0.125em">${paths}</svg>`
  );
}

@Component({
  selector: 'app-icon',
  template: `
    <svg
      class="icon"
      viewBox="0 0 24 24"
      [attr.fill]="filled ? 'currentColor' : 'none'"
      stroke="currentColor"
      stroke-width="2"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      @for (d of paths; track $index) {
        <path [attr.d]="d" />
      }
    </svg>
  `,
  styles: `
    :host {
      display: inline-flex;
      width: 1.1em;
      height: 1.1em;
      vertical-align: -0.18em;
      flex: none;
    }
    .icon {
      width: 100%;
      height: 100%;
      display: block;
    }
  `,
})
export class Icon {
  @Input({ required: true }) name!: IconName;
  @Input() filled = false;

  get paths(): readonly string[] {
    return ICON_PATHS[this.name] ?? [];
  }
}
