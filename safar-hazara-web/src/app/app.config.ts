import { ApplicationConfig, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideRouter, withInMemoryScrolling, withRouterConfig } from '@angular/router';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { authInterceptor } from './auth/auth-interceptor';

import { routes } from './app.routes';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(
      routes,
      // Page badalne par upar se shuru ho, aur /#destinations par us hisse tak scroll kare
      withInMemoryScrolling({ anchorScrolling: 'enabled', scrollPositionRestoration: 'enabled' }),
      // Same address dobara dabane par bhi scroll chale
      withRouterConfig({ onSameUrlNavigation: 'reload' }),
    ),
    // Har API request ke saath token, aur 401 par khud refresh (auth-interceptor)
    provideHttpClient(withInterceptors([authInterceptor])),
  ],
};
