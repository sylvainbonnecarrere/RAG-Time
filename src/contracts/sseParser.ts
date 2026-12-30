/**
 * Parseur SSE W3C Incrémental (US-FRONT-04 & TNR-06)
 * Reconstruit les trames id / event / data découpées entre chunks réseau
 * conformément aux 8 événements SSEEventType d'OpenAPI.
 */

import { SSEEventType } from './api-types';

export interface ParsedSseEvent {
  id?: string;
  type: SSEEventType;
  payload: unknown;
}

const VALID_SSE_EVENTS: ReadonlySet<string> = new Set<SSEEventType>([
  'message.started',
  'retrieval.started',
  'retrieval.completed',
  'generation.started',
  'generation.delta',
  'sources.available',
  'message.completed',
  'message.failed',
]);

function isValidSseEventType(value: string): value is SSEEventType {
  return VALID_SSE_EVENTS.has(value);
}

/**
 * Parseur incrémental W3C EventSource supportant les trames fragmentées
 * et les fins de ligne LF ou CRLF.
 */
export class SseStreamParser {
  private buffer = '';

  /**
   * Ingère un morceau de texte UTF-8 et retourne les événements complets extraits.
   */
  feed(chunk: string): ParsedSseEvent[] {
    if (!chunk) return [];
    this.buffer += chunk.replace(/\r\n/g, '\n');

    const events: ParsedSseEvent[] = [];
    let separatorIndex = this.buffer.indexOf('\n\n');
    while (separatorIndex !== -1) {
      const rawBlock = this.buffer.slice(0, separatorIndex);
      this.buffer = this.buffer.slice(separatorIndex + 2);
      const parsed = this.parseBlock(rawBlock);
      if (parsed) {
        events.push(parsed);
      }
      separatorIndex = this.buffer.indexOf('\n\n');
    }
    return events;
  }

  /**
   * Vide un éventuel dernier bloc en fin de flux lorsque le serveur ferme
   * la connexion sans double saut de ligne final.
   */
  flush(): ParsedSseEvent[] {
    const remaining = this.buffer.trim();
    this.buffer = '';
    if (!remaining) return [];
    const parsed = this.parseBlock(remaining);
    return parsed ? [parsed] : [];
  }

  private parseBlock(block: string): ParsedSseEvent | null {
    const lines = block.split('\n');
    let eventId: string | undefined;
    let eventName = '';
    const dataLines: string[] = [];

    for (const line of lines) {
      if (!line || line.startsWith(':')) {
        continue;
      }
      const colonIdx = line.indexOf(':');
      const field = colonIdx === -1 ? line : line.slice(0, colonIdx);
      let value = colonIdx === -1 ? '' : line.slice(colonIdx + 1);
      if (value.startsWith(' ')) {
        value = value.slice(1);
      }

      if (field === 'id') {
        eventId = value;
      } else if (field === 'event') {
        eventName = value;
      } else if (field === 'data') {
        dataLines.push(value);
      }
    }

    if (!eventName || !isValidSseEventType(eventName)) {
      return null;
    }

    const rawData = dataLines.join('\n');
    let payload: unknown = {};
    if (rawData) {
      try {
        payload = JSON.parse(rawData);
      } catch {
        payload = { raw: rawData };
      }
    }

    return {
      id: eventId,
      type: eventName,
      payload,
    };
  }
}

/**
 * Lit un ReadableStream HTTP `text/event-stream` jusqu'à complétion ou annulation.
 */
export async function readSseResponseStream(
  stream: ReadableStream<Uint8Array>,
  onEvent: (event: ParsedSseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const reader = stream.getReader();
  const decoder = new TextDecoder('utf-8');
  const parser = new SseStreamParser();

  try {
    while (true) {
      if (signal?.aborted) {
        await reader.cancel().catch(() => undefined);
        return;
      }

      const { value, done } = await reader.read();
      if (done) {
        const tailText = decoder.decode();
        for (const evt of parser.feed(tailText)) {
          onEvent(evt);
        }
        for (const evt of parser.flush()) {
          onEvent(evt);
        }
        return;
      }

      const textChunk = decoder.decode(value, { stream: true });
      for (const evt of parser.feed(textChunk)) {
        onEvent(evt);
      }
    }
  } finally {
    reader.releaseLock();
  }
}
