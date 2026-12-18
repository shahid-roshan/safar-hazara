import {
  AfterViewInit,
  Component,
  OnDestroy,
  OnInit,
  inject,
  signal,
} from '@angular/core';
import { RouterLink } from '@angular/router';
import * as L from 'leaflet';
import { AuthApi } from '../auth/auth-api';
import { NotificationBell } from '../community/notification-bell';
import {
  CommunityApi,
  MapEmergency,
  MapHotel,
  MapLayers,
  MapSegment,
  ratingLabel,
} from '../community/community-api';
import { ROAD_STATUS_LABELS, CurrentRoadStatus } from '../roads/road-api';
import { Icon, IconName, iconSvg } from '../shared/icon';
import { escapeHtml } from '../shared/escape-html';

// Interactive tourism map (Sir ke roadmap Module 13): destinations,
// hotels, road status aur emergency — chaar layers, har ek on/off ho
// sakti hai. Road ka rang sirf verified report se banta hai; taaza
// khabar na ho to segment surmai (unknown) rehta hai, andaza nahi.
const STATUS_COLORS: Record<string, string> = {
  open: '#1e9e62',
  difficult: '#f5a623',
  restricted: '#e07b39',
  closed: '#d64545',
  unknown: '#9aa79d',
};

const CATEGORY_LABELS: Record<string, string> = {
  town: 'Town',
  valley: 'Valley',
  lake: 'Lake',
  pass: 'Mountain pass',
  hill_station: 'Hill station',
  waterfall: 'Waterfall',
  historical: 'Historical',
};

@Component({
  selector: 'app-map',
  imports: [Icon, RouterLink, NotificationBell],
  templateUrl: './map.html',
  styleUrls: ['./map.css', '../../../node_modules/leaflet/dist/leaflet.css'],
})
export class MapPage implements OnInit, AfterViewInit, OnDestroy {
  private community = inject(CommunityApi);
  private auth = inject(AuthApi);

  currentUser = this.auth.currentUser;
  data = signal<MapLayers | null>(null);
  loading = signal(true);
  errorMessage = signal('');

  showDestinations = signal(true);
  showHotels = signal(true);
  showRoads = signal(true);
  showEmergency = signal(false);

  private map: L.Map | null = null;
  private fittedOnce = false;
  private layers: Record<string, L.LayerGroup> = {};

  ngOnInit() {
    this.community.mapLayers().subscribe({
      next: (layers) => {
        this.data.set(layers);
        this.loading.set(false);
        this.drawLayers();
      },
      error: () => {
        this.errorMessage.set(
          'Map data could not be loaded right now. Please try again in a little while.',
        );
        this.loading.set(false);
      },
    });
  }

  ngAfterViewInit() {
    // Hazara ka markaz takreeban Mansehra/Abbottabad ke darmiyan hai.
    this.map = L.map('safar-map', { scrollWheelZoom: true }).setView(
      [34.55, 73.45],
      9,
    );
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
      maxZoom: 17,
    }).addTo(this.map);
    this.drawLayers();
  }

  ngOnDestroy() {
    this.map?.remove();
    this.map = null;
  }

  toggleLayer(name: 'destinations' | 'hotels' | 'roads' | 'emergency') {
    const flags = {
      destinations: this.showDestinations,
      hotels: this.showHotels,
      roads: this.showRoads,
      emergency: this.showEmergency,
    };
    flags[name].update((value) => !value);
    this.drawLayers();
  }

  statusColor(status: string): string {
    return STATUS_COLORS[status] ?? STATUS_COLORS['unknown'];
  }

  statusLabel(status: string): string {
    return (
      ROAD_STATUS_LABELS[status as CurrentRoadStatus] ?? 'No verified report'
    );
  }

  private pinIcon(color: string, icon: IconName): L.DivIcon {
    return L.divIcon({
      className: 'map-pin-wrap',
      html: `<span class="map-pin" style="background:${color}">${iconSvg(icon)}</span>`,
      iconSize: [30, 30],
      iconAnchor: [15, 28],
      popupAnchor: [0, -26],
    });
  }

  private drawLayers() {
    if (!this.map || !this.data()) return;
    for (const group of Object.values(this.layers)) {
      group.remove();
    }
    this.layers = {};
    const data = this.data() as MapLayers;
    const bounds: L.LatLngExpression[] = [];

    if (this.showRoads()) {
      const group = L.layerGroup();
      for (const segment of data.road_segments) {
        if (
          segment.from_latitude === null ||
          segment.to_latitude === null ||
          segment.from_longitude === null ||
          segment.to_longitude === null
        ) {
          continue;
        }
        const line = L.polyline(
          [
            [segment.from_latitude, segment.from_longitude],
            [segment.to_latitude, segment.to_longitude],
          ],
          {
            color: this.statusColor(segment.current_status),
            weight: 5,
            opacity: 0.85,
            dashArray: segment.current_status === 'unknown' ? '2 8' : undefined,
          },
        );
        line.bindPopup(this.segmentPopup(segment));
        line.addTo(group);
      }
      group.addTo(this.map);
      this.layers['roads'] = group;
    }

    if (this.showDestinations()) {
      const group = L.layerGroup();
      for (const place of data.destinations) {
        bounds.push([place.latitude, place.longitude]);
        const marker = L.marker([place.latitude, place.longitude], {
          icon: this.pinIcon('#177e6c', 'mountain'),
        });
        marker.bindPopup(
          `<div class="map-pop">
             ${place.image_url ? `<img src="${escapeHtml(place.image_url)}" alt="">` : ''}
             <b>${escapeHtml(place.name)}</b>
             <span>${escapeHtml(CATEGORY_LABELS[place.category] ?? place.category)} · ${place.rating_count ? iconSvg('star', true) + ' ' : ''}${ratingLabel(place.rating_average, place.rating_count)}</span>
             <a href="/destinations/${encodeURIComponent(place.slug)}">View place →</a>
           </div>`,
        );
        marker.addTo(group);
      }
      group.addTo(this.map);
      this.layers['destinations'] = group;
    }

    if (this.showHotels()) {
      const group = L.layerGroup();
      for (const hotel of data.hotels) {
        const marker = L.marker([hotel.latitude, hotel.longitude], {
          icon: this.pinIcon('#0e2a1f', 'hotel'),
        });
        marker.bindPopup(this.hotelPopup(hotel));
        marker.addTo(group);
      }
      group.addTo(this.map);
      this.layers['hotels'] = group;
    }

    if (this.showEmergency()) {
      const group = L.layerGroup();
      for (const contact of data.emergency) {
        if (contact.latitude === null || contact.longitude === null) continue;
        const marker = L.marker([contact.latitude, contact.longitude], {
          icon: this.pinIcon('#d64545', 'phone'),
        });
        marker.bindPopup(this.emergencyPopup(contact));
        marker.addTo(group);
      }
      group.addTo(this.map);
      this.layers['emergency'] = group;
    }

    // Sirf pehli dafa frame set karo; layer on/off par user ka zoom
    // aur jagah waisi hi rahe.
    if (bounds.length && !this.fittedOnce) {
      this.fittedOnce = true;
      this.map.fitBounds(L.latLngBounds(bounds).pad(0.12));
    }
  }

  private segmentPopup(segment: MapSegment): string {
    return `<div class="map-pop">
      <b>${escapeHtml(segment.from_place)} → ${escapeHtml(segment.to_place)}</b>
      <span>${escapeHtml(segment.route_name)}</span>
      <span class="map-status" style="color:${this.statusColor(segment.current_status)}">
        <span class="status-dot" style="background:${this.statusColor(segment.current_status)}"></span>${this.statusLabel(segment.current_status)}${segment.stale ? ' (report is out of date)' : ''}
      </span>
      <a href="/road-status">Road status details →</a>
    </div>`;
  }

  private hotelPopup(hotel: MapHotel): string {
    return `<div class="map-pop">
      <b>${escapeHtml(hotel.name)}</b>
      <span>${escapeHtml(hotel.destination_name ?? 'Hazara')} · Rs ${hotel.price_min.toLocaleString('en-US')} – ${hotel.price_max.toLocaleString('en-US')} / night (indicative)</span>
      <span>${hotel.rating_count ? iconSvg('star', true) + ' ' : ''}${ratingLabel(hotel.rating_average, hotel.rating_count)}</span>
      ${hotel.approximate ? '<span>The pin is at the centre of the place, not the hotel’s exact location.</span>' : ''}
      <a href="/hotels/${hotel.id}">View hotel →</a>
    </div>`;
  }

  private emergencyPopup(contact: MapEmergency): string {
    return `<div class="map-pop">
      <b>${escapeHtml(contact.name)}</b>
      <span>${escapeHtml(contact.scope_label)}${contact.approximate ? ' · pin at the centre of the place' : ''}</span>
      <a href="tel:${escapeHtml(contact.phone.replace(/[^+0-9]/g, ''))}">${iconSvg('phone')} ${escapeHtml(contact.phone)} — call now</a>
    </div>`;
  }
}
