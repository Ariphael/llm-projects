import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { App } from './app';
import { AuditPage } from './audit.models';

const PAGE: AuditPage = {
  total: 2,
  limit: 50,
  offset: 0,
  items: [
    {
      id: 2, log_timestamp: '2026-12-20T10:00:00Z', agent_id: 'TtjU1zkvPRzn', tool: 'get_record',
      query: null, doc_id: 'doc_57fd8491465d65ed', returned_ids: [], withheld_ids: ['doc_57fd8491465d65ed'],
      outcome: 'denied', error: 'Insufficient permissions to access confidential document',
    },
    {
      id: 1, log_timestamp: '2026-12-20T09:00:00Z', agent_id: '36LhoOSMhifH', tool: 'search_records',
      query: 'billing', doc_id: null, returned_ids: ['doc_a', 'doc_b'], withheld_ids: [],
      outcome: 'allowed', error: null,
    },
  ],
};

describe('App', () => {
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  async function render() {
    const fixture = TestBed.createComponent(App);
    http.expectOne('/api/meta').flush({ agents: ['36LhoOSMhifH', 'TtjU1zkvPRzn'], tools: [], outcomes: [] });
    http.expectOne((r) => r.url === '/api/audit').flush(PAGE);
    await fixture.whenStable();
    return { fixture, el: fixture.nativeElement as HTMLElement };
  }

  it('renders one row per audit entry with its outcome', async () => {
    const { el } = await render();
    const rows = el.querySelectorAll('tbody tr.entry');
    expect(rows.length).toBe(2);
    expect(rows[0].textContent).toContain('denied');
    expect(rows[1].textContent).toContain('billing');
    expect(el.querySelector('.summary')?.textContent).toContain('1–2 of 2');
  });

  it('shows the withheld ids and denial reason when a row is expanded', async () => {
    const { fixture, el } = await render();
    expect(el.querySelector('tr.detail')).toBeNull();

    (el.querySelector('tbody tr.entry button.link') as HTMLButtonElement).click();
    await fixture.whenStable();

    const detail = el.querySelector('tr.detail');
    expect(detail?.querySelector('.chip.withheld')?.textContent).toContain('doc_57fd8491465d65ed');
    expect(detail?.querySelector('.reason')?.textContent).toContain('Insufficient permissions');
  });

  it('sends applied filters as query parameters', async () => {
    const fixture = TestBed.createComponent(App);
    http.expectOne('/api/meta').flush({ agents: [], tools: [], outcomes: [] });
    http.expectOne((r) => r.url === '/api/audit').flush(PAGE);
    await fixture.whenStable();

    const app = fixture.componentInstance as unknown as { updateDraft: Function; apply: Function };
    app.updateDraft('outcome', 'denied');
    app.updateDraft('agent_id', 'TtjU1zkvPRzn');
    app.apply();

    const req = http.expectOne((r) => r.url === '/api/audit');
    expect(req.request.params.get('outcome')).toBe('denied');
    expect(req.request.params.get('agent_id')).toBe('TtjU1zkvPRzn');
    expect(req.request.params.get('offset')).toBe('0');
    expect(req.request.params.has('search')).toBe(false);
    req.flush(PAGE);
  });
});
