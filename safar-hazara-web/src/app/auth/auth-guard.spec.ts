import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router, UrlTree } from '@angular/router';
import { of, throwError } from 'rxjs';
import { ADMIN_ROLES, AuthApi, Role, UserProfile } from './auth-api';
import { authGuard, roleGuard } from './auth-guard';

function profile(role: Role): UserProfile {
  return {
    id: 1,
    name: 'Test',
    email: 'test@example.com',
    phone: null,
    role,
    is_active: true,
    created_at: '2026-01-01T00:00:00Z',
  };
}

describe('auth guards', () => {
  function setup(token: string | null, user: UserProfile | null, me?: unknown) {
    const fakeAuth = {
      token: signal(token),
      currentUser: signal(user),
      me: () => me,
    };
    const fakeRouter = {
      createUrlTree: (commands: string[]) =>
        ({ toString: () => commands.join('/') }) as UrlTree,
    };
    TestBed.configureTestingModule({
      providers: [
        { provide: AuthApi, useValue: fakeAuth },
        { provide: Router, useValue: fakeRouter },
      ],
    });
  }

  it('authGuard sends guests to login and lets members through', () => {
    setup(null, null);
    const guest = TestBed.runInInjectionContext(() =>
      authGuard({} as never, {} as never),
    );
    expect(String(guest)).toBe('/login');
    TestBed.resetTestingModule();
    setup('token', profile('tourist'));
    const member = TestBed.runInInjectionContext(() =>
      authGuard({} as never, {} as never),
    );
    expect(member).toBe(true);
  });

  it('roleGuard allows an admin and redirects a tourist to account', () => {
    setup('token', profile('moderator'));
    const admin = TestBed.runInInjectionContext(() =>
      roleGuard(ADMIN_ROLES)({} as never, {} as never),
    );
    expect(admin).toBe(true);
    TestBed.resetTestingModule();
    setup('token', profile('tourist'));
    const tourist = TestBed.runInInjectionContext(() =>
      roleGuard(ADMIN_ROLES)({} as never, {} as never),
    );
    expect(String(tourist)).toBe('/account');
  });

  it('roleGuard asks the server when the stored profile is missing', async () => {
    setup('token', null, of(profile('super_admin')));
    const result = TestBed.runInInjectionContext(() =>
      roleGuard(ADMIN_ROLES)({} as never, {} as never),
    );
    const value = await new Promise((resolve) =>
      (result as ReturnType<typeof of>).subscribe(resolve),
    );
    expect(value).toBe(true);
  });

  it('roleGuard sends an invalid session back to login', async () => {
    setup('token', null, throwError(() => new Error('401')));
    const result = TestBed.runInInjectionContext(() =>
      roleGuard(ADMIN_ROLES)({} as never, {} as never),
    );
    const value = await new Promise((resolve) =>
      (result as ReturnType<typeof of>).subscribe(resolve),
    );
    expect(String(value)).toBe('/login');
  });
});
