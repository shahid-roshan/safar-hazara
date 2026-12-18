import { Component, inject, signal } from '@angular/core';
import { FormControl, FormGroup, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthApi } from './auth-api';
import { Icon } from '../shared/icon';

@Component({
  selector: 'app-register',
  imports: [Icon, ReactiveFormsModule, RouterLink],
  templateUrl: './register.html',
  styleUrl: './auth.css',
})
export class Register {
  private auth = inject(AuthApi);
  private router = inject(Router);

  errorMessage = signal('');
  busy = signal(false);

  form = new FormGroup({
    name: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(2), Validators.maxLength(100)],
    }),
    email: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.email],
    }),
    phone: new FormControl('', {
      nonNullable: true,
      validators: [Validators.maxLength(30)],
    }),
    password: new FormControl('', {
      nonNullable: true,
      validators: [Validators.required, Validators.minLength(8), Validators.maxLength(100)],
    }),
  });

  submit() {
    if (this.busy()) return;
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      return;
    }
    this.busy.set(true);
    this.errorMessage.set('');
    const { name, email, phone, password } = this.form.getRawValue();
    this.auth.register(name.trim(), email.trim(), password, phone.trim() || undefined).subscribe({
      next: (user) => {
        this.busy.set(false);
        this.router.navigate([this.auth.homeRouteFor(user)]);
      },
      error: (err) => {
        this.busy.set(false);
        if (err?.status === 409) {
          this.errorMessage.set('Is email par account pehle se maujood hai. Login karein.');
        } else if (err?.status === 429) {
          this.errorMessage.set('Bohat zyada koshishen ho gayi hain. Thodi dair baad dobara koshish karein.');
        } else {
          this.errorMessage.set('Account nahi ban saka. Maloomat check karke dobara koshish karein.');
        }
      },
    });
  }
}
