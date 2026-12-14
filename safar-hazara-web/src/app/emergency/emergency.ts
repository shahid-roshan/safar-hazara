
import { Component } from '@angular/core';

interface Contact {
  name: string;
  number: string;
  about: string;
  icon: string;
  category: string;
}

interface SafetyTip {
  title: string;
  description: string;
  icon: string;
}

@Component({
  selector: 'app-emergency',
  templateUrl: './emergency.html',
  styleUrl: './emergency.css',
})
export class Emergency {
  contacts: Contact[] = [
    {
      name: 'Tourist Facilitation (KP)',
      number: '1422',
      about: 'Khyber Pakhtunkhwa mein tourists ki madad',
      icon: '🏔️',
      category: 'Tourist Support',
    },
    {
      name: 'NHMP Highway Police',
      number: '130',
      about: 'Motorway aur highway par madad',
      icon: '🚔',
      category: 'Road Assistance',
    },
    {
      name: 'Rescue 1122',
      number: '1122',
      about: 'Medical emergency, accident aur rescue',
      icon: '🚑',
      category: 'Emergency Rescue',
    },
    {
      name: 'Police',
      number: '15',
      about: 'Jurm, security ya khatre ki surat mein',
      icon: '👮',
      category: 'Police Support',
    },
  ];

  safetyTips: SafetyTip[] = [
    {
      title: 'Weather check karein',
      description: 'Safar se pehle snowfall, rain aur weather forecast check karein.',
      icon: '🌦️',
    },
    {
      title: 'Road conditions confirm karein',
      description: 'Mountain roads par nikalne se pehle local authorities se rasta confirm karein.',
      icon: '🛣️',
    },
    {
      title: 'Emergency supplies rakhein',
      description: 'First-aid kit, drinking water, torch aur charged phone saath rakhein.',
      icon: '🎒',
    },
    {
      title: 'Night driving se bachein',
      description: 'Pahari ilaqon mein mumkin ho to daylight mein safar karein.',
      icon: '🌄',
    },
    {
      title: 'Family ko inform karein',
      description: 'Apna travel route aur expected arrival time ghar walon ko batayein.',
      icon: '📍',
    },
    {
      title: 'Landslide se door rahein',
      description: 'Barish ya landslide ke baad unstable slopes aur blocked roads se door rahein.',
      icon: '⛰️',
    },
  ];

  emergencySteps = [
    'Apni aur doosron ki safety ko pehle priority dein.',
    'Exact location aur emergency ki nature note karein.',
    'Relevant emergency helpline par call karein.',
    'Rescue team ki instructions follow karein.',
    'Unstable roads, slopes aur damaged buildings se door rahein.',
  ];
}
