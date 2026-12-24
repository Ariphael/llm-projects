import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { AuditFilters, AuditMeta, AuditPage } from './audit.models';

/** Client for the read-only audit-api backend (proxied at /api in development). */
@Injectable({ providedIn: 'root' })
export class AuditApi {
  private readonly http = inject(HttpClient);

  list(filters: AuditFilters, limit: number, offset: number): Observable<AuditPage> {
    let params = new HttpParams().set('limit', limit).set('offset', offset);
    for (const [key, value] of Object.entries(filters)) {
      const trimmed = value.trim();
      if (trimmed) params = params.set(key, trimmed);
    }
    return this.http.get<AuditPage>('/api/audit', { params });
  }

  meta(): Observable<AuditMeta> {
    return this.http.get<AuditMeta>('/api/meta');
  }
}
