import { Component, inject, signal } from '@angular/core';
import { NavigationEnd, Router, RouterOutlet, RouterLink, RouterLinkActive } from '@angular/router';
import { filter } from 'rxjs';
import { AiChat } from './shared/ai-chat';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, RouterLink, RouterLinkActive, AiChat],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  private router = inject(Router);

  // Har page ka apna final-design nav hai, is liye purani shell
  // (topbar/footer) sirf admin manage par dikhti hai.
  bareLayout = signal(this.isBare(this.router.url));

  constructor() {
    this.router.events
      .pipe(filter((e): e is NavigationEnd => e instanceof NavigationEnd))
      .subscribe((e) => this.bareLayout.set(this.isBare(e.urlAfterRedirects)));
  }

  private isBare(url: string): boolean {
    const path = url.split(/[?#]/)[0];
    // Har page ka apna final-design nav hai (404 ka bhi). Sirf admin
    // manage purani shell mein hai — woh dashboard ke andar ka kaam hai.
    return path !== '/admin/manage';
  }
}
