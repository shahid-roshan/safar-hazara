import { Component, signal, computed, WritableSignal } from '@angular/core';
import { DecimalPipe } from '@angular/common';

type Plan = 'economy' | 'standard' | 'premium';

// Teen qism ke safar ke namoona andaze. Tourist inhein badal sakta hai.
const PLANS: Record<Plan, { hotel: number; food: number }> = {
  economy: { hotel: 4000, food: 1000 },
  standard: { hotel: 8000, food: 1800 },
  premium: { hotel: 15000, food: 3000 },
};

@Component({
  selector: 'app-budget',
  imports: [DecimalPipe],
  templateUrl: './budget.html',
  styleUrl: './budget.css',
})
export class Budget {
  plan = signal<Plan>('standard');
  distance = signal(350); // ek taraf ka safar, km
  average = signal(12); // gaadi kitne km per litre chalti hai
  petrol = signal(300); // Rs per litre (taaza qeemat khud likho)
  nights = signal(3);
  rooms = signal(2);
  hotelRate = signal(PLANS.standard.hotel); // Rs per room per raat
  travellers = signal(4);
  foodPerPerson = signal(PLANS.standard.food); // Rs per din
  other = signal(5000); // entry, jeep, ghalat-fehmi ka kharcha

  // Petrol = (aana + jaana km) / average x qeemat
  fuel = computed(() => (this.average() > 0 ? ((this.distance() * 2) / this.average()) * this.petrol() : 0));
  hotel = computed(() => this.nights() * this.rooms() * this.hotelRate());
  food = computed(() => this.travellers() * (this.nights() + 1) * this.foodPerPerson());
  total = computed(() => this.fuel() + this.hotel() + this.food() + this.other());
  perPerson = computed(() => (this.travellers() > 0 ? this.total() / this.travellers() : 0));

  // Har kharche ka hissa (percent), taake bar bana sakein
  rows = computed(() => {
    const total = this.total() || 1;
    const items = [
      { label: 'Petrol', amount: this.fuel(), cls: 'fuel' },
      { label: 'Hotel', amount: this.hotel(), cls: 'hotel' },
      { label: 'Khana', amount: this.food(), cls: 'food' },
      { label: 'Baaki kharcha', amount: this.other(), cls: 'other' },
    ];
    return items.map((r) => ({ ...r, pct: Math.round((r.amount / total) * 100) }));
  });

  // Form ke number box se value parh kar signal mein rakhta hai (manfi number nahi)
  setNum(target: WritableSignal<number>, event: Event) {
    const value = Number((event.target as HTMLInputElement).value);
    target.set(Number.isNaN(value) ? 0 : Math.max(0, value));
  }

  choose(plan: Plan) {
    this.plan.set(plan);
    this.hotelRate.set(PLANS[plan].hotel);
    this.foodPerPerson.set(PLANS[plan].food);
  }
}