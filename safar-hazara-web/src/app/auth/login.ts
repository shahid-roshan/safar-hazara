import { Component, OnInit, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthApi } from './auth-api';
import { Icon } from '../shared/icon';

@Component({
  selector: 'app-login',
  imports: [Icon, ReactiveFormsModule, RouterLink],
  templateUrl: './login.html',
  styleUrl: './auth.css',
})
export class Login implements OnInit {
  private auth = inject(AuthApi);
  private router = inject(Router);

  errorMessage = signal('');
  busy = signal(false);

  form = new FormGroup({
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email],
    }),
    password: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required],
    }),
  });

  ngOnInit() {
    // Pehle se login ho to seedha apni jagah (dashboard ya account).
    const user = this.auth.currentUser();
    if (user) {
      this.router.navigate([this.auth.homeRouteFor(user)]);
    }
  }

  submit() {
    if (this.busy()) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    this.busy.set(true);
    this.errorMessage.set('');
    const { email, password } = this.form.getRawValue();
    this.auth.login(email.trim(), password).subscribe({
      next: (user) => {
        this.busy.set(false);
        this.router.navigate([this.auth.homeRouteFor(user)]);
      },
      error: (err) => {
        this.busy.set(false);
        this.errorMessage.set(
          err?.status === 429
            ? 'Bohat zyada koshishen ho gayi hain. Thodi dair baad dobara koshish karein.'
            : 'Email ya password ghalat hai.',
        );
      },
    });
  }
}
