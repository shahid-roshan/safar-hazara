import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { API_URL } from '../config';
import { Hotel } from '../destinations/hotel-api';

// Homepage ko saare hotels ek saath chahiye hote hain (kisi ek jagah ke nahi),
// is liye /hotels bina destination_id ke call hota hai.
@Injectable({ providedIn: 'root' })
export class HomeApi {
  private http = inject(HttpClient);

  getAllHotels(): Observable<Hotel[]> {
    return this.http.get<Hotel[]>(`${API_URL}/hotels`);
  }
}
