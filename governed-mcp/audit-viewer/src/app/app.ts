import { DatePipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap, tap } from 'rxjs';

import { AuditApi } from './audit-api';
import { AuditEntry, AuditFilters, AuditMeta, AuditPage, EMPTY_FILTERS } from './audit.models';

interface PageRequest {
  filters: AuditFilters;
  limit: number;
  offset: number;
}

@Component({
  selector: 'app-root',
  imports: [DatePipe, FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App {
  private readonly api = inject(AuditApi);
  private readonly requests = new Subject<PageRequest>();

  protected readonly pageSizes = [25, 50, 100];

  /** Filter values being edited in the form; applied on submit. */
  protected readonly draft = signal<AuditFilters>({ ...EMPTY_FILTERS });
  /** datetime-local inputs hold local wall-clock time; converted to UTC ISO on apply. */
  protected readonly fromLocal = signal('');
  protected readonly toLocal = signal('');

  protected readonly applied = signal<AuditFilters>({ ...EMPTY_FILTERS });
  protected readonly limit = signal(50);
  protected readonly offset = signal(0);

  protected readonly meta = signal<AuditMeta | null>(null);
  protected readonly page = signal<AuditPage | null>(null);
  protected readonly loading = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly loadedAt = signal<Date | null>(null);
  protected readonly expandedId = signal<number | null>(null);

  protected readonly rangeLabel = computed(() => {
    const p = this.page();
    if (!p || p.total === 0) return 'No entries';
    const first = p.offset + 1;
    const last = p.offset + p.items.length;
    return `${first}–${last} of ${p.total}`;
  });
  protected readonly hasPrev = computed(() => this.offset() > 0);
  protected readonly hasNext = computed(() => {
    const p = this.page();
    return !!p && p.offset + p.items.length < p.total;
  });
  protected readonly activeFilterCount = computed(
    () => Object.values(this.applied()).filter((v) => v.trim() !== '').length,
  );

  constructor() {
    const destroyRef = inject(DestroyRef);

    // switchMap drops responses from superseded requests (e.g. rapid paging).
    this.requests
      .pipe(
        tap(() => {
          this.loading.set(true);
          this.error.set(null);
        }),
        switchMap(({ filters, limit, offset }) =>
          this.api.list(filters, limit, offset).pipe(
            catchError((err: HttpErrorResponse) => {
              this.error.set(describeError(err));
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(destroyRef),
      )
      .subscribe((page) => {
        this.loading.set(false);
        if (page) {
          this.page.set(page);
          this.loadedAt.set(new Date());
        }
      });

    this.api
      .meta()
      .pipe(takeUntilDestroyed(destroyRef))
      .subscribe({ next: (m) => this.meta.set(m), error: () => this.meta.set(null) });

    this.load();
  }

  protected updateDraft<K extends keyof AuditFilters>(key: K, value: AuditFilters[K]): void {
    this.draft.update((d) => ({ ...d, [key]: value }));
  }

  protected apply(): void {
    this.applied.set({
      ...this.draft(),
      from: localToIso(this.fromLocal()),
      to: localToIso(this.toLocal()),
    });
    this.offset.set(0);
    this.load();
  }

  protected clear(): void {
    this.draft.set({ ...EMPTY_FILTERS });
    this.fromLocal.set('');
    this.toLocal.set('');
    this.apply();
  }

  /** Narrows the log to every call that touched one document. */
  protected filterByDoc(docId: string): void {
    this.draft.set({ ...EMPTY_FILTERS, doc_id: docId });
    this.fromLocal.set('');
    this.toLocal.set('');
    this.apply();
  }

  protected setPageSize(size: number): void {
    this.limit.set(size);
    this.offset.set(0);
    this.load();
  }

  protected prev(): void {
    this.offset.update((o) => Math.max(0, o - this.limit()));
    this.load();
  }

  protected next(): void {
    this.offset.update((o) => o + this.limit());
    this.load();
  }

  protected toggle(entry: AuditEntry): void {
    this.expandedId.update((id) => (id === entry.id ? null : entry.id));
  }

  protected load(): void {
    this.expandedId.set(null);
    this.requests.next({ filters: this.applied(), limit: this.limit(), offset: this.offset() });
  }
}

function localToIso(local: string): string {
  if (!local) return '';
  const date = new Date(local);
  return Number.isNaN(date.getTime()) ? '' : date.toISOString();
}

function describeError(err: HttpErrorResponse): string {
  if (err.status === 0) return 'Cannot reach the audit API. Is audit-api running on port 8000?';
  const detail = typeof err.error?.detail === 'string' ? err.error.detail : err.statusText;
  return `Audit API returned ${err.status}: ${detail}`;
}
