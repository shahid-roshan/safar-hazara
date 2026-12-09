import { Component, inject, OnInit, OnDestroy, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { DestinationApi, Destination } from '../destination-api';
import { HotelApi, Hotel } from '../hotel-api';
import { ReportApi, Report, RoadStatus } from '../report-api';
import * as L from 'leaflet';

type Tab = 'overview' | 'hotels' | 'reports';

const STATUS_LABELS: Record<string, string> = {
  open: 'Road Open',
  difficult: 'Road Difficult',
  closed: 'Road Closed',
  unknown: 'Status Unknown',
};

@Component({
  selector: 'app-destination-detail',
  imports: [RouterLink, DatePipe],
  templateUrl: './destination-detail.html',
  styleUrl: './destination-detail.css',
})
export class DestinationDetail implements OnInit, OnDestroy {
  private route = inject(ActivatedRoute);
  private destinationApi = inject(DestinationApi);
  private hotelApi = inject(HotelApi);
  private reportApi = inject(ReportApi);

  destination = signal<Destination | null>(null);
  hotels = signal<Hotel[]>([]);
  reports = signal<Report[]>([]);
  currentStatus = signal<string>('unknown');
  activeTab = signal<Tab>('overview');
  errorMessage = signal('');

  // Report form ki cheezein
  reporterName = signal('');
  reportStatus = signal<RoadStatus>('open');
  reportNote = signal('');
  submitting = signal(false);
  formMessage = signal('');
  formError = signal('');

  private slug = '';
  private map: L.Map | null = null;

  ngOnInit() {
    // Address /destinations/naran se "naran" (slug) nikalta hai
    const slug = this.route.snapshot.paramMap.get('slug');
    if (!slug) {
      return;
    }
    this.slug = slug;

    this.destinationApi.getDestination(slug).subscribe({
      next: (data) => {
        this.destination.set(data);
        this.showMap(data.latitude, data.longitude, data.name);
        this.loadHotels(data.id);
        this.loadReports();
      },
      error: () => this.errorMessage.set('Yeh jagah nahi mili.'),
    });
  }

  ngOnDestroy() {
    // Page chhodte waqt map saaf karo
    this.map?.remove();
  }

  setTab(tab: Tab) {
    this.activeTab.set(tab);
  }

  statusLabel(status: string): string {
    return STATUS_LABELS[status] ?? STATUS_LABELS['unknown'];
  }

  onName(event: Event) {
    this.reporterName.set((event.target as HTMLInputElement).value);
  }

  onStatus(event: Event) {
    this.reportStatus.set((event.target as HTMLSelectElement).value as RoadStatus);
  }

  onNote(event: Event) {
    this.reportNote.set((event.target as HTMLTextAreaElement).value);
  }

  submitReport() {
    this.formMessage.set('');
    this.formError.set('');

    const name = this.reporterName().trim();
    if (name.length < 2) {
      this.formError.set('Apna naam likho (kam se kam 2 harf).');
      return;
    }

    this.submitting.set(true);
    this.reportApi
      .createReport(this.slug, {
        status: this.reportStatus(),
        reporter_name: name,
        note: this.reportNote().trim() || null,
      })
      .subscribe({
        next: () => {
          this.submitting.set(false);
          this.reportNote.set('');
          this.formMessage.set('Shukriya! Report mil gayi. Admin ki manzoori ke baad yahan nazar aayegi.');
        },
        error: () => {
          this.submitting.set(false);
          this.formError.set('Report nahi bheji ja saki. Dobara koshish karo.');
        },
      });
  }

  private loadHotels(destinationId: number) {
    this.hotelApi.getHotels(destinationId).subscribe({
      next: (data) => this.hotels.set(data),
      error: () => this.hotels.set([]),
    });
  }

  private loadReports() {
    this.reportApi.getReports(this.slug).subscribe({
      next: (data) => {
        this.currentStatus.set(data.current_status);
        this.reports.set(data.reports);
      },
      error: () => {
        this.currentStatus.set('unknown');
        this.reports.set([]);
      },
    });
  }

  private showMap(lat: number, lng: number, name: string) {
    if (this.map) {
      return;
    }
    this.map = L.map('map').setView([lat, lng], 11);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap contributors',
    }).addTo(this.map);

    // Leaflet ka default marker Angular ke saath tootta hai, isliye icon haath se diya hai
    const icon = L.icon({
      iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
      iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
      shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
      iconSize: [25, 41],
      iconAnchor: [12, 41],
      popupAnchor: [1, -34],
      shadowSize: [41, 41],
    });
    L.marker([lat, lng], { icon }).addTo(this.map).bindPopup(name).openPopup();
  }
}