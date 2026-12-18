import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { Icon } from '../shared/icon';

// Ghalat address likhne par ye page aata hai (blank screen nahi)
@Component({
  selector: 'app-not-found',
  imports: [Icon, RouterLink],
  templateUrl: './not-found.html',
  styleUrl: './not-found.css',
})
export class NotFound {}
