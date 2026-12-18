import { Component, input } from '@angular/core';
import {
  ADVISORY_TYPE_ICONS,
  ADVISORY_TYPE_LABELS,
  Advisory,
  SEVERITY_LABELS,
  publishedLabel,
  validityLabel,
} from './assistance-api';
import { Icon, IconName } from '../shared/icon';

// Ek advisory ka card — homepage, advisories page, destination page
// aur road-status page sab yahi istemal karte hain taake har jagah
// ek jaisi saaf shakal mile. Rang severity batata hai: danger laal,
// warning narangi, caution peela, info hara.
@Component({
  imports: [Icon],
  selector: 'app-advisory-card',
  template: `
    <article class="adv" [class]="advisory().severity">
      <div class="adv-top">
        <span class="sev"><i></i>{{ severityLabel() }}</span>
        <span class="kind"><app-icon [name]="typeIcon()" /> {{ typeLabel() }}</span>
        <span class="scope"><app-icon name="pin" /> {{ advisory().scope_label }}</span>
      </div>
      <h3>{{ advisory().title }}</h3>
      <p>{{ advisory().body }}</p>
      <div class="adv-meta">
        <span><app-icon name="clock" /> {{ validity() }}</span>
        @if (advisory().source) {
          <span>Source: {{ advisory().source }}</span>
        }
        <span>{{ published() }} ko publish hui</span>
      </div>
    </article>
  `,
  styles: `
    :host { display: block; }
    .adv {
      background: #fff;
      border: 1px solid #e4e7e1;
      border-left: 6px solid #35c4a8;
      border-radius: 18px;
      padding: 20px 22px;
      box-shadow: 0 10px 30px rgba(5, 22, 15, 0.05);
      font-family: 'Noto Sans', Arial, sans-serif;
      color: #0e2a1f;
    }
    .adv.caution { border-left-color: #d9a404; }
    .adv.warning { border-left-color: #e07b1f; }
    .adv.danger { border-left-color: #b3261e; }
    .adv-top {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
      margin-bottom: 10px;
    }
    .sev {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 800;
      letter-spacing: 0.4px;
      background: #e6f4ec;
      color: #1e7a3c;
    }
    .sev i { width: 8px; height: 8px; border-radius: 50%; background: #1e7a3c; }
    .caution .sev { background: #fff8de; color: #8a6d14; }
    .caution .sev i { background: #d9a404; }
    .warning .sev { background: #fdf0e2; color: #9a5410; }
    .warning .sev i { background: #e07b1f; }
    .danger .sev { background: #fdecea; color: #b3261e; }
    .danger .sev i { background: #b3261e; }
    .kind, .scope {
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 800;
      background: #eef1ee;
      color: #4c5a50;
    }
    h3 {
      font-family: 'Montserrat', sans-serif;
      font-weight: 800;
      font-size: 19px;
      line-height: 1.3;
      margin: 0 0 8px;
    }
    p { color: #33463b; font-size: 15px; line-height: 1.65; margin: 0; }
    .adv-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 8px 18px;
      margin-top: 14px;
      padding-top: 12px;
      border-top: 1px solid #eef1ee;
      font-size: 12.5px;
      font-weight: 700;
      color: #66736a;
    }
  `,
})
export class AdvisoryCard {
  advisory = input.required<Advisory>();

  severityLabel(): string {
    return SEVERITY_LABELS[this.advisory().severity];
  }

  typeLabel(): string {
    return ADVISORY_TYPE_LABELS[this.advisory().advisory_type];
  }

  typeIcon(): IconName {
    return ADVISORY_TYPE_ICONS[this.advisory().advisory_type];
  }

  validity(): string {
    return validityLabel(this.advisory());
  }

  published(): string {
    return publishedLabel(this.advisory());
  }
}
