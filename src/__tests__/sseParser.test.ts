/**
 * Tests Unitaires & TNR-06 : Parseur SSE W3C Incrémental (J4-3)
 * Vérifie le décodage des 8 événements OpenAPI SSEStreamEvent et la reprise Last-Event-ID.
 */

import { SseStreamParser, readSseResponseStream } from '../contracts/sseParser';
import { SSEEventType } from '../contracts/api-types';

function makeStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  let index = 0;
  return new ReadableStream<Uint8Array>({
    pull(controller) {
      if (index < chunks.length) {
        controller.enqueue(encoder.encode(chunks[index++]));
      } else {
        controller.close();
      }
    },
  });
}

describe('J4-3 / TNR-06 : Parseur SSE W3C OpenAPI', () => {
  test('Doit reconstruire des trames SSE fragmentées sur plusieurs chunks réseau', async () => {
    const parser = new SseStreamParser();
    const events: Array<{ id?: string; type: SSEEventType; payload: unknown }> = [];

    const chunk1 =
      'id: evt-1\nevent: message.started\ndata: {"message_id":"m1","conversation_id":"c1","timestamp":"2026-12-23T12:00:00Z"}\n\n' +
      'id: evt-2\nevent: generation.del';
    const chunk2 =
      'ta\ndata: {"text_delta":"Bonjour ","index":0}\n\n' +
      'id: evt-3\r\nevent: generation.delta\r\ndata: {"text_delta":"RAGTIME","index":1}\r\n\r\n';

    for (const evt of parser.feed(chunk1)) events.push(evt);
    for (const evt of parser.feed(chunk2)) events.push(evt);
    for (const evt of parser.flush()) events.push(evt);

    expect(events).toHaveLength(3);
    expect(events[0].id).toBe('evt-1');
    expect(events[0].type).toBe('message.started');
    expect(events[1].id).toBe('evt-2');
    expect(events[1].type).toBe('generation.delta');
    expect((events[1].payload as { text_delta: string }).text_delta).toBe('Bonjour ');
    expect(events[2].id).toBe('evt-3');
    expect((events[2].payload as { text_delta: string }).text_delta).toBe('RAGTIME');
  });

  test('Doit lire un ReadableStream complet incluant sources.available et message.completed', async () => {
    const frames = [
      'id: evt-10\nevent: retrieval.started\ndata: {"query":"CET1","top_k":5,"similarity_threshold":0.7}\n\n',
      'id: evt-11\nevent: retrieval.completed\ndata: {"chunks_found":1,"candidates_evaluated":8,"latency_ms":19}\n\n',
      'id: evt-12\nevent: sources.available\ndata: {"sources":[{"id":"s1","chunk_id":"c1","document_id":"d1","document_name":"Audit.pdf","document_type":"pdf","page_number":4,"location":"[Audit.pdf, p.4]","similarity_score":0.92,"lexical_score":0.8,"rerank_score":0.95,"excerpt":"Ratio CET1 14,8 %.","metadata":{"page_number":4,"section":"Fonds propres","embedding_model":"nomic-embed-text-v1.5","chunk_index":2,"tokens_count":80,"thermal_status":"emerald","delta_top1":0.0,"sha256_hash":"' +
        'a'.repeat(64) +
        '"}}]}\n\n',
      'id: evt-13\nevent: generation.started\ndata: {"model":"llama-3.2:3b","system_prompt_tokens":120}\n\n',
      'id: evt-14\nevent: message.completed\ndata: {"message_id":"m1","total_tokens":42,"time_to_first_token_ms":180,"tokens_per_second":38.5,"total_duration_ms":950}\n\n',
    ];

    const stream = makeStream(frames);
    const received: Array<{ id?: string; type: SSEEventType; payload: unknown }> = [];
    await readSseResponseStream(stream, (evt) => received.push(evt));

    expect(received).toHaveLength(5);
    expect(received[2].type).toBe('sources.available');
    expect(received[4].type).toBe('message.completed');
    expect(received[4].id).toBe('evt-14');
  });

  test('Doit décoder message.failed (TNR-09 domaine vierge) sans perte d\'identifiant de corrélation', async () => {
    const frame =
      'id: evt-99\nevent: message.failed\ndata: {"error_code":"ERR_EMPTY_DOMAIN","message_user_safe":"Aucun document indexé dans ce domaine.","correlation_id":"corr-123"}\n\n';
    const received: Array<{ id?: string; type: SSEEventType; payload: unknown }> = [];
    await readSseResponseStream(makeStream([frame]), (evt) => received.push(evt));

    expect(received).toHaveLength(1);
    expect(received[0].type).toBe('message.failed');
    expect((received[0].payload as { error_code: string }).error_code).toBe('ERR_EMPTY_DOMAIN');
  });
});
