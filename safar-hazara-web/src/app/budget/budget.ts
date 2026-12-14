
import { Component, signal, computed, WritableSignal } from '@angular/core';
import { DecimalPipe } from '@angular/common';

type Plan = 'economy' | 'standard' | 'premium';

const PLANS: Record<Plan, {
  hotel: number;
  food: number;
  other: number;
}> = {
  economy: { hotel: 4000, food: 1000, other: 3000 },
  standard: { hotel: 8000, food: 1800, other: 5000 },
  premium: { hotel: 15000, food: 3000, other: 10000 },
};

@Component({
  selector: 'app-budget',
  imports: [DecimalPipe],
  templateUrl: './budget.html',
  styleUrl: './budget.css',
})
export class Budget {
  plan = signal<Plan>('standard');

  distance = signal(350);
  average = signal(12);
  petrol = signal(300);

  nights = signal(3);
  rooms = signal(2);
  hotelRate = signal(8000);

  travellers = signal(4);
  foodPerPerson = signal(1800);

  other = signal(5000);
  reservePercent = signal(10);

  // Fuel estimate for a return journey.
  fuel = computed(() => {
    if (this.average() <= 0) return 0;

    return (
      (this.distance() * 2 / this.average()) *
      this.petrol()
    );
  });

  // Accommodation cost.
  hotel = computed(() =>
    this.nights() * this.rooms() * this.hotelRate()
  );

  // Food cost for all travellers and trip days.
  food = computed(() =>
    this.travellers() *
    (this.nights() + 1) *
    this.foodPerPerson()
  );

  // Total before emergency reserve.
  baseTotal = computed(() =>
    this.fuel() +
    this.hotel() +
    this.food() +
    this.other()
  );

  // Emergency / unexpected expense reserve.
  reserve = computed(() =>
    this.baseTotal() * this.reservePercent() / 100
  );

  // Final estimated budget.
  total = computed(() =>
    this.baseTotal() + this.reserve()
  );

  perPerson = computed(() =>
    this.travellers() > 0
      ? this.total() / this.travellers()
      : 0
  );

  tripDays = computed(() => this.nights() + 1);

  rows = computed(() => {
    const total = this.total();

    const items = [
      { label: 'Fuel & transport', amount: this.fuel(), cls: 'fuel' },
      { label: 'Hotel accommodation', amount: this.hotel(), cls: 'hotel' },
      { label: 'Food & meals', amount: this.food(), cls: 'food' },
      { label: 'Activities & extras', amount: this.other(), cls: 'other' },
      { label: 'Emergency reserve', amount: this.reserve(), cls: 'reserve' },
    ];

    return items.map(item => ({
      ...item,
      pct: total > 0
        ? (item.amount / total) * 100
        : 0,
    }));
  });

  setNum(
    target: WritableSignal<number>,
    event: Event,
    minimum = 0
  ) {
    const input = event.target as HTMLInputElement;
    const value = input.value.trim() === ''
      ? minimum
      : Number(input.value);

    const safeValue = Number.isFinite(value)
      ? Math.max(minimum, value)
      : minimum;

    target.set(safeValue);
  }

  choose(plan: Plan) {
    this.plan.set(plan);
    this.hotelRate.set(PLANS[plan].hotel);
    this.foodPerPerson.set(PLANS[plan].food);
    this.other.set(PLANS[plan].other);
  }

  reset() {
    this.plan.set('standard');
    this.distance.set(350);
    this.average.set(12);
    this.petrol.set(300);
    this.nights.set(3);
    this.rooms.set(2);
    this.hotelRate.set(8000);
    this.travellers.set(4);
    this.foodPerPerson.set(1800);
    this.other.set(5000);
    this.reservePercent.set(10);
  }
}
