/**
 * Tests Unitaires : Raccordement FetchApiClient <-> Contrats OpenAPI (J4-3)
 * Vérifie les routes, verbes HTTP, headers X-Tenant-ID / Last-Event-ID,
 * cookies HTTP-Only (TNR-13), FormData multipart et décodage SSE.
 */

import { FetchApiClient } from '../services/apiClient';

interface MockCall {
  url: string;
  init?: RequestInit;
}

function createMockFetch(
  handler: (url: string, init?: RequestInit) => Response | Promise<Response>,
): { calls: MockCall[]; restore: () => void } {
  const calls: MockCall[] = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    calls.push({ url, init });
    return handler(url, init);
  }) as typeof fetch;
  return {
    calls,
    restore: () => {
      globalThis.fetch = originalFetch;
    },
  };
}

describe('J4-3 : FetchApiClient raccordé aux routes /openapi.json', () => {
  test('TNR-13 : login envoie username/password avec credentials=include sans exposer de JWT en JSON', async () => {
    const mock = createMockFetch(() =>
      new Response(
        JSON.stringify({
          status: 'authenticated',
          username: 'admin@ragtime.local',
          role: 'admin',
          tenant_id: '11111111-1111-1111-1111-111111111111',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    );
    try {
      const client = new FetchApiClient('/api/v1');
      const res = await client.login('admin@ragtime.local', 'test-password-123');

      expect(mock.calls).toHaveLength(1);
      expect(mock.calls[0].url).toBe('/api/v1/auth/login');
      expect(mock.calls[0].init?.credentials).toBe('include');
      const sentBody = JSON.parse(String(mock.calls[0].init?.body));
      expect(sentBody.username).toBe('admin@ragtime.local');
      expect(sentBody.password).toBe('test-password-123');
      expect(res.user.email).toBe('admin@ragtime.local');
      expect(res.token).toBe('');
    } finally {
      mock.restore();
    }
  });

  test('TNR-13 : aucune requête réelle n’envoie de header Authorization Bearer', async () => {
    const tenantId = '11111111-1111-1111-1111-111111111111';
    const mock = createMockFetch(
      () => new Response('[]', { status: 200, headers: { 'Content-Type': 'application/json' } }),
    );
    try {
      const client = new FetchApiClient('/api/v1');
      client.switchTenant(tenantId);
      await client.getTenants();

      const headers = mock.calls[0].init?.headers as Record<string, string>;
      expect(mock.calls[0].init?.credentials).toBe('include');
      expect(headers['X-Tenant-ID']).toBe(tenantId);
      expect(headers['Authorization']).toBeUndefined();
    } finally {
      mock.restore();
    }
  });

  test('updateTenant utilise PUT /tenants/{id} avec TenantUpdate et X-Tenant-ID', async () => {
    const tenantId = '11111111-1111-1111-1111-111111111111';
    const mock = createMockFetch(() =>
      new Response(
        JSON.stringify({
          id: tenantId,
          name: 'Finance Audit',
          slug: 'finance-audit',
          category: 'finance',
          description: 'Desc',
          system_prompt: 'Nouveau prompt',
          is_active: true,
          created_at: '2026-12-01T10:00:00Z',
          updated_at: '2026-12-23T10:00:00Z',
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    );
    try {
      const client = new FetchApiClient('/api/v1');
      client.switchTenant(tenantId);
      const updated = await client.updateTenant(tenantId, {
        name: 'Finance Audit',
        system_instructions: 'Nouveau prompt',
      });

      expect(mock.calls[0].url).toBe(`/api/v1/tenants/${tenantId}`);
      expect(mock.calls[0].init?.method).toBe('PUT');
      const headers = mock.calls[0].init?.headers as Record<string, string>;
      expect(headers['X-Tenant-ID']).toBe(tenantId);
      const body = JSON.parse(String(mock.calls[0].init?.body));
      expect(body.system_prompt).toBe('Nouveau prompt');
      expect(updated.domain).toBe('finance-audit');
    } finally {
      mock.restore();
    }
  });

  test('uploadDocument envoie FormData multipart vers /tenants/{id}/documents/upload', async () => {
    const tenantId = '11111111-1111-1111-1111-111111111111';
    const mock = createMockFetch(() =>
      new Response(
        JSON.stringify({
          document: {
            id: '22222222-2222-2222-2222-222222222222',
            tenant_id: tenantId,
            name: 'policy.md',
            file_type: 'markdown',
            extraction_method: 'native_parser',
            current_version: 1,
            total_chunks: 0,
            created_at: '2026-12-23T10:00:00Z',
            updated_at: '2026-12-23T10:00:00Z',
            versions: [],
          },
          job: {
            job_id: '33333333-3333-3333-3333-333333333333',
            tenant_id: tenantId,
            document_id: '22222222-2222-2222-2222-222222222222',
            document_name: 'policy.md',
            version: 1,
            status: 'pending',
            progress_pct: 0,
            step_description: 'Enregistré en file ARQ',
            sha256: 'b'.repeat(64),
            created_at: '2026-12-23T10:00:00Z',
          },
        }),
        { status: 202, headers: { 'Content-Type': 'application/json' } },
      ),
    );
    try {
      const client = new FetchApiClient('/api/v1');
      client.switchTenant(tenantId);
      const blob = new File(['# Titre\nContenu'], 'policy.md', { type: 'text/markdown' });
      const res = await client.uploadDocument(tenantId, {
        name: 'policy.md',
        size: blob.size,
        type: 'text/markdown',
        sha256: 'b'.repeat(64),
        description: 'Note conformité',
        rawFile: blob,
      });

      expect(mock.calls[0].url).toBe(`/api/v1/tenants/${tenantId}/documents/upload`);
      expect(mock.calls[0].init?.method).toBe('POST');
      expect(mock.calls[0].init?.body instanceof FormData).toBe(true);
      const headers = mock.calls[0].init?.headers as Record<string, string>;
      expect(headers['Content-Type']).toBe(undefined);
      expect(res.document.name).toBe('policy.md');
      expect(res.job.status).toBe('pending');
    } finally {
      mock.restore();
    }
  });

  test('streamChat envoie ChatStreamRequest + Last-Event-ID et décode le flux SSE réel', async () => {
    const tenantId = '11111111-1111-1111-1111-111111111111';
    const encoder = new TextEncoder();
    const sseBody = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(
          encoder.encode(
            'id: evt-1\nevent: message.started\ndata: {"message_id":"m1","conversation_id":"c1","timestamp":"2026-12-23T12:00:00Z"}\n\n',
          ),
        );
        controller.enqueue(
          encoder.encode(
            'id: evt-2\nevent: generation.delta\ndata: {"text_delta":"Conforme","index":0}\n\n' +
              'id: evt-3\nevent: message.completed\ndata: {"message_id":"m1","total_tokens":12,"time_to_first_token_ms":110,"tokens_per_second":35,"total_duration_ms":300}\n\n',
          ),
        );
        controller.close();
      },
    });

    const mock = createMockFetch(() =>
      new Response(sseBody, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }),
    );

    try {
      const client = new FetchApiClient('/api/v1');
      client.switchTenant(tenantId);
      const events: Array<{ id?: string; type: string; payload: unknown }> = [];

      await client.streamChat(
        'Quel est le statut ?',
        tenantId,
        (evt) => events.push(evt),
        { lastEventId: 'evt-0' },
      );

      expect(mock.calls[0].url).toBe('/api/v1/chat/stream');
      const headers = mock.calls[0].init?.headers as Record<string, string>;
      expect(headers['Last-Event-ID']).toBe('evt-0');
      expect(events).toHaveLength(3);
      expect(events[1].type).toBe('generation.delta');
      expect((events[1].payload as { text_delta: string }).text_delta).toBe('Conforme');
    } finally {
      mock.restore();
    }
  });
});
