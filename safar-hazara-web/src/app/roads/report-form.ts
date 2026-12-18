import { Component, OnInit, inject, input, output, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import {
  ClosureReason,
  NewRoadReport,
  RoadApi,
  RoadCondition,
  RoadRoute,
  RoadStatus,
} from './road-api';
import { AuthApi } from '../auth/auth-api';
import { apiErrorMessage } from '../shared/error-message';

// "Report a road" form: tourist hisse (segment) ki halat batata hai.
// Report seedhi publish nahi hoti — pehle moderator verify karta hai,
// is liye kamyabi ka paigham bhi yehi saaf batata hai.
@Component({
  selector: 'app-road-report-form',
  imports: [ReactiveFormsModule],
  templateUrl: './report-form.html',
  styleUrl: './report-form.css',
})
export class RoadReportForm implements OnInit {
  private roadApi = inject(RoadApi);
  private auth = inject(AuthApi);

  routes = input<RoadRoute[]>([]);
  // Kisi hisse ke "Report" button se aaye hon to woh pehle se chuna hota hai.
  preselectedSegmentId = input<number | null>(null);
  submitted = output<void>();

  submitting = signal(false);
  message = signal('');
  isError = signal(false);

  form = new FormGroup({
    segment_id: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
    reporter_name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(50)],
    }),
    status: new FormControl<RoadStatus>('open', { nonNullable: true }),
    condition: new FormControl('', { nonNullable: true }),
    closure_reason: new FormControl('', { nonNullable: true }),
    note: new FormControl('', { nonNullable: true, validators: [Validators.maxLength(300)] }),
  });

  ngOnInit() {
    const user = this.auth.currentUser();
    if (user?.name) {
      this.form.controls.reporter_name.setValue(user.name);
    }
    const preselected = this.preselectedSegmentId();
    if (preselected) {
      this.form.controls.segment_id.setValue(String(preselected));
    }
  }

  // Band ya restricted ho tabhi wajah poochte hain.
  needsClosureReason(): boolean {
    const status = this.form.controls.status.value;
    return status === 'closed' || status === 'restricted';
  }

  submit() {
    if (this.form.invalid || this.submitting()) {
      this.form.markAllAsTouched();
      return;
    }
    const value = this.form.getRawValue();
    const report: NewRoadReport = {
      status: value.status,
      reporter_name: value.reporter_name.trim(),
      note: value.note.trim() || null,
      condition: (value.condition || null) as RoadCondition | null,
      closure_reason: this.needsClosureReason()
        ? ((value.closure_reason || null) as ClosureReason | null)
        : null,
      evidence_url: null,
    };
    this.submitting.set(true);
    this.message.set('');
    this.roadApi.submitReport(Number(value.segment_id), report).subscribe({
      next: (res) => {
        this.submitting.set(false);
        this.isError.set(false);
        this.message.set(
          'Thank you! ' + res.message + ' Your report will help keep other travellers safe.',
        );
        this.form.controls.note.reset('');
        this.submitted.emit();
      },
      error: (err) => {
        this.submitting.set(false);
        this.isError.set(true);
        this.message.set(
          apiErrorMessage(err, 'The report could not be sent. Please try again in a little while.'),
        );
      },
    });
  }
}
