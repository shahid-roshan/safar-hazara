import { Component, inject, OnInit, OnDestroy, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { DestinationApi, Destination } from '../destination-api';
import { HotelApi, Hotel } from '../hotel-api';
import { ReportApi, Report, ReportStatus, CurrentStatus } from '../report-api';
import * as L from 'leaflet';

@Component({
  selector: 'app-destination-detail',
  imports: [RouterLink, ReactiveFormsModule, DatePipe],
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
  currentStatus = signal<CurrentStatus>('unknown');
  errorMessage = signal('');
  submitting = signal(false);
  formMessage = signal('');
  private map: L.Map | null = null;

  // Screen par dikhane ke naam
  statusLabel: Record<CurrentStatus, string> = {
    open: 'Open',
    difficult: 'Difficult',
    closed: 'Closed',
    unknown: 'No recent report',
  };

  // Report ka form. Qaide yahan likhe hain, aur backend bhi yehi qaide dobara check karta hai.
  form = new FormGroup({
    reporter_name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(50)],
    }),
    status: new FormControl<ReportStatus>('open', { nonNullable: true }),
    note: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(300)] }),
  });

  ngOnInit() {
    // Address /destinations/naran se "naran" (slug) nikalta hai
    const slug = this.route.snapshot.paramMap.get('slug');
    if (!slug) {
      return;
    }

    this.destinationApi.getDestination(slug).subscribe({
      next: (data) => {
        this.destination.set(data);
        this.showMap(data.latitude, data.longitude, data.name);
        this.loadHotels(data.id);
        this.loadReports(data.slug);
      },
      error: () => {
        this.errorMessage.set('Yeh jagah nahi mili.');
      },
    });
  }

  ngOnDestroy() {
    // Page chhodte waqt map saaf karo
    this.map?.remove();
  }

  submitReport() {
    const slug = this.destination()?.slug;
    if (this.form.invalid || !slug) {
      return;
    }

    const value = this.form.getRawValue();
    this.submitting.set(true);
    this.formMessage.set('');

    this.reportApi
      .addReport(slug, { ...value, note: value.note.trim() || null })
      .subscribe({
        next: () => {
          this.form.patchValue({ note: '' });
          this.formMessage.set('Thank you! Your report was added.');
          this.submitting.set(false);
          this.loadReports(slug);
        },
        error: () => {
          this.formMessage.set('The report could not be sent. Please try again.');
          this.submitting.set(false);
        },
      });
  }

  private loadReports(slug: string) {
    this.reportApi.getReports(slug).subscribe({
      next: (data) => {
        this.currentStatus.set(data.current_status);
        this.reports.set(data.reports);
      },
      error: () => this.reports.set([]),
    });
  }

  private loadHotels(destinationId: number) {
    this.hotelApi.getHotels(destinationId).subscribe({
      next: (data) => this.hotels.set(data),
      error: () => this.hotels.set([]),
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
