import { Component, ElementRef, HostListener, inject, signal, viewChild } from '@angular/core';
import { retry, timeout } from 'rxjs';
import { HttpClient } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { API_URL } from '../config';
import { Icon } from './icon';
import { apiErrorMessage, isInternalLink } from './error-message';

// Phase 4a AI assistant ka floating chat widget: har page par neeche
// dayein taraf. UI English hai (site ka usool), lekin sawal English ya
// Roman Urdu dono mein pooch sakte hain — jawab usi zuban mein aata hai.
// Assistant sirf verified data se jawab deta hai aur sources dikhata
// hai; jo confirm na ho woh saaf "not verified" kehta hai.

export interface AiSource {
  type: string;
  id: number | null;
  title: string;
  url: string | null;
  detail: string | null;
}

export interface AiChatResponse {
  reply: string;
  sources: AiSource[];
  tools_used: string[];
  language: 'en' | 'roman_urdu';
}

interface ChatMessage {
  role: 'user' | 'assistant';
  text: string;
  sources?: AiSource[];
}

export const SUGGESTED_QUESTIONS = [
  'Is the road to Naran open?',
  'Hotels in Shogran under Rs 10,000?',
  'Plan a 3-day family trip to Naran, budget Rs 80,000',
  'Emergency numbers for tourists',
];

const WELCOME =
  'Assalam-o-Alaikum! I answer from Safar Hazara\'s verified data only — ' +
  'destinations, road status, hotels, trip budgets, advisories and ' +
  'emergency numbers. Ask in English or Roman Urdu. If something is ' +
  'not verified, I will say so instead of guessing.';

@Component({
  selector: 'app-ai-chat',
  imports: [Icon, RouterLink],
  templateUrl: './ai-chat.html',
  styleUrl: './ai-chat.css',
})
export class AiChat {
  private http = inject(HttpClient);
  private scrollBox = viewChild<ElementRef<HTMLElement>>('scrollBox');

  open = signal(false);
  sending = signal(false);
  draft = signal('');
  messages = signal<ChatMessage[]>([{ role: 'assistant', text: WELCOME }]);
  suggestions = SUGGESTED_QUESTIONS;

  @HostListener('window:safar:open-ai')
  openFromHeader() {
    this.open.set(true);
    this.warmUp();
    this.scrollToEnd();
  }

  private warmed = false;
  private warmUp() {
    if (this.warmed) return;
    this.warmed = true;
    // Server so raha ho to pehle jaga lo, jawab jaldi aayega.
    fetch(`${API_URL}/`, { mode: 'no-cors' }).catch(() => {});
  }

  toggle() {
    this.warmUp();
    this.open.update((value) => !value);
    if (this.open()) this.scrollToEnd();
  }

  ask(question: string) {
    const message = question.trim();
    if (!message || this.sending()) return;
    const history = this.messages()
      .slice(-8)
      .map((item) => ({ role: item.role, content: item.text.slice(0, 2000) }));
    this.messages.update((items) => [...items, { role: 'user', text: message }]);
    this.draft.set('');
    this.sending.set(true);
    this.scrollToEnd();
    this.http
      .post<AiChatResponse>(`${API_URL}/ai/chat`, { message, history })
      .pipe(timeout(45000), retry({ count: 2, delay: 3000 }))
      .subscribe({
        next: (response) => {
          this.messages.update((items) => [
            ...items,
            {
              role: 'assistant',
              text: response.reply,
              sources: (response.sources ?? []).filter((source) =>
                isInternalLink(source.url),
              ),
            },
          ]);
          this.sending.set(false);
          this.scrollToEnd();
        },
        error: (error) => {
          this.messages.update((items) => [
            ...items,
            {
              role: 'assistant',
              text: apiErrorMessage(
                error,
                'Sorry, the assistant could not be reached just now. ' +
                  'Please try again in a little while.',
              ),
            },
          ]);
          this.sending.set(false);
          this.scrollToEnd();
        },
      });
  }

  onSubmit(event: Event) {
    event.preventDefault();
    this.ask(this.draft());
  }

  private scrollToEnd() {
    // Naya message render honay ke baad neeche scroll karo.
    setTimeout(() => {
      const box = this.scrollBox()?.nativeElement;
      if (box) box.scrollTop = box.scrollHeight;
    }, 0);
  }
}
