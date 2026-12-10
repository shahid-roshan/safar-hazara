import { Component, inject, OnInit, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { forkJoin } from 'rxjs';
import { AdminApi, AdminReport, Approval } from './admin-api';

@Component({
  selector: 'app-admin',
  imports: [DatePipe],
  templateUrl: './admin.html',
  styleUrl: './admin.css',
})
export class Admin implements OnInit {
  api = inject(AdminApi);

  keyInput = signal('');
  loginError = signal('');
  tab = signal<Approval>('pending');
  reports = signal<AdminReport[]>([]);
  counts = signal({ pending: 0, approved: 0, rejected: 0 });
  loading = signal(false);
  message = signal('');

  statusLabels: Record<string, string> = {
    open: 'Road Open',
    difficult: 'Road Difficult',
    closed: 'Road Closed',
  };

  ngOnInit() {
    if (this.api.key()) {
      this.load();
      this.loadCounts();
    }
  }

  onKey(event: Event) {
    this.keyInput.set((event.target as HTMLInputElement).value);
  }

  login() {
    this.loginError.set('');
    this.api.login(this.keyInput().trim()).subscribe({
      next: () => {
        this.keyInput.set('');
        this.load();
        this.loadCounts();
      },
      error: () => this.loginError.set('Admin key sahi nahi hai.'),
    });
  }

  logout() {
    this.api.logout();
    this.reports.set([]);
  }

  setTab(tab: Approval) {
    this.tab.set(tab);
    this.load();
  }

  load() {
    this.loading.set(true);
    this.message.set('');
    this.api.getReports(this.tab()).subscribe({
      next: (data) => {
        this.reports.set(data);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.logout();
        this.loginError.set('Login khatam ho gaya. Dobara key likho.');
      },
    });
  }

  // Teeno cards ke numbers: tino list ek saath mangwata hai
  loadCounts() {
    forkJoin({
      pending: this.api.getReports('pending'),
      approved: this.api.getReports('approved'),
      rejected: this.api.getReports('rejected'),
    }).subscribe({
      next: (r) =>
        this.counts.set({
          pending: r.pending.length,
          approved: r.approved.length,
          rejected: r.rejected.length,
        }),
      error: () => {},
    });
  }

  decide(id: number, decision: 'approved' | 'rejected') {
    this.api.setApproval(id, decision).subscribe({
      next: () => {
        this.message.set(decision === 'approved' ? 'Report approve ho gayi.' : 'Report reject ho gayi.');
        this.reports.update((list) => list.filter((r) => r.id !== id));
        this.loadCounts();
      },
      error: () => this.message.set('Kaam nahi hua. Dobara koshish karo.'),
    });
  }
}