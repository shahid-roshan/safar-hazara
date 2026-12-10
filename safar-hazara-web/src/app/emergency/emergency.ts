import { Component } from '@angular/core';

interface Contact {
  name: string;
  number: string;
  about: string;
}

@Component({
  selector: 'app-emergency',
  templateUrl: './emergency.html',
  styleUrl: './emergency.css',
})
export class Emergency {
  // Sirf wo numbers jo pakke maloom hain. Hospitals aur petrol pumps ka asli data baad mein.
  contacts: Contact[] = [
    { name: 'Tourist Facilitation (KP)', number: '1422', about: 'Khyber Pakhtunkhwa mein tourists ki madad' },
    { name: 'NHMP Highway Police', number: '130', about: 'Motorway aur highway par rasta aur hadsa' },
    { name: 'Rescue 1122', number: '1122', about: 'Hadsa, aag aur medical emergency' },
    { name: 'Police', number: '15', about: 'Jurm ya khatre ki surat mein' },
  ];
}