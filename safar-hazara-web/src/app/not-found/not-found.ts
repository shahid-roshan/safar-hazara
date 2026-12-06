import { Component } from '@angular/core';
import { RouterLink } from '@angular/router';

// Ghalat address likhne par ye page aata hai (blank screen nahi)
@Component({
  selector: 'app-not-found',
  imports: [RouterLink],
  templateUrl: './not-found.html',
  styleUrl: './not-found.css',
})
export class NotFound {}
