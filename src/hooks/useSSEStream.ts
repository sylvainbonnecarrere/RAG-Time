/**
 * Hook useSSEStream - US-FRONT-04, US-FRONT-06 & J4-3
 * Pattern : Finite State Machine (FSM) & Observer
 * Traitement strict des 8 événements SSE OpenAPI :
 * message.started | retrieval.started | retrieval.completed | generation.started |
 * generation.delta | sources.available | message.completed | message.failed
 * Support Last-Event-ID, AbortController et bascule automatique MemoryApiClient / FetchApiClient
 */

import { useState, useRef, useCallback } from 'react';
import {
  ChatMessageDTO,
  GenerationDeltaPayload,
  MessageCompletedPayload,
  MessageFailedPayload,
  MessageSourceDTO,
  MessageStartedPayload,
  OpenApiMessageSourceDTO,
  SourcesAvailablePayload,
  SSEEventType,
  UUID,
} from '../contracts/api-types';
import { mapOpenApiSourceToDTO } from '../contracts/adapters';
import {
  ApiClientPort,
  defaultApiClient,
  getApiMode,
  StreamChatEventPayload,
} from '../services/apiClient';

export type PipelineStage =
  | 'idle'
  | 'question_received'
  | 'pgvector_search'
  | 'tenant_filter'
  | 'sources_ready'
  | 'ollama_streaming'
  | 'done'
  | 'error';

export interface SSEStreamState {
  status: 'idle' | 'retrieving' | 'generating' | 'completed' | 'failed';
  currentStage: PipelineStage;
  streamedText: string;
  sources: MessageSourceDTO[];
  latencyTTFTMs: number | null;
  tokensPerSec: number | null;
  totalTokens: number | null;
  errorMessage: string | null;
  lastEventId: string | null;
}

export interface StartStreamOptions {
  conversationId?: UUID;
  presetId?: UUID;
  resumeFromLastEventId?: boolean;
}

function normalizeSseSources(rawSources: unknown): MessageSourceDTO[] {
  if (!Array.isArray(rawSources)) return [];
  return rawSources.map((src) => {
    const candidate = src as OpenApiMessageSourceDTO;
    if (candidate?.metadata && 'thermal_status' in candidate.metadata) {
      return mapOpenApiSourceToDTO(candidate);
    }
    return src as MessageSourceDTO;
  });
}

export function useSSEStream(apiClient: ApiClientPort = defaultApiClient) {
  const [streamState, setStreamState] = useState<SSEStreamState>({
    status: 'idle',
    currentStage: 'idle',
    streamedText: '',
    sources: [],
    latencyTTFTMs: null,
    tokensPerSec: null,
    totalTokens: null,
    errorMessage: null,
    lastEventId: null,
  });

  const abortControllerRef = useRef<AbortController | null>(null);
  const streamIntervalRef = useRef<number | null>(null);
  const lastEventIdRef = useRef<string | null>(null);

  const abortStream = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (streamIntervalRef.current) {
      clearInterval(streamIntervalRef.current);
      streamIntervalRef.current = null;
    }
    setStreamState((prev) => ({
      ...prev,
      status: prev.status === 'idle' ? 'idle' : 'completed',
      currentStage: prev.status === 'idle' ? 'idle' : 'done',
    }));
  }, []);

  const resetStream = useCallback(() => {
    abortStream();
    lastEventIdRef.current = null;
    setStreamState({
      status: 'idle',
      currentStage: 'idle',
      streamedText: '',
      sources: [],
      latencyTTFTMs: null,
      tokensPerSec: null,
      totalTokens: null,
      errorMessage: null,
      lastEventId: null,
    });
  }, [abortStream]);

  /**
   * Consomme le flux SSE temps réel (FastAPI /api/v1/chat/stream en mode 'real',
   * ou simulation progressive compatible 8 événements en mode 'memory').
   */
  const startStream = useCallback(
    async (
      question: string,
      tenantId: UUID,
      onComplete?: (msg: ChatMessageDTO) => void,
      options?: StartStreamOptions
    ) => {
      // Annuler toute requête précédente
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      if (streamIntervalRef.current) {
        clearInterval(streamIntervalRef.current);
        streamIntervalRef.current = null;
      }

      const controller = new AbortController();
      abortControllerRef.current = controller;

      const resumeId = options?.resumeFromLastEventId ? lastEventIdRef.current : null;
      lastEventIdRef.current = resumeId ?? 'evt-0';

      setStreamState({
        status: 'retrieving',
        currentStage: 'question_received',
        streamedText: '',
        sources: [],
        latencyTTFTMs: null,
        tokensPerSec: null,
        totalTokens: null,
        errorMessage: null,
        lastEventId: lastEventIdRef.current,
      });

      const startTime = performance.now();
      let firstTokenTime: number | null = null;
      let accumulatedText = '';
      let latestSources: MessageSourceDTO[] = [];
      let messageId = `msg-${Date.now().toString(36)}`;
      let conversationId = options?.conversationId || `conv-${tenantId}`;
      let didFail = false;

      const handleEvent = (evt: StreamChatEventPayload) => {
        if (controller.signal.aborted) return;
        const eventId = evt.id ?? lastEventIdRef.current;
        if (eventId) {
          lastEventIdRef.current = eventId;
        }

        const eventType: SSEEventType = evt.type;
        switch (eventType) {
          case 'message.started': {
            const p = (evt.payload || {}) as Partial<MessageStartedPayload>;
            if (p.message_id) messageId = p.message_id;
            if (p.conversation_id) conversationId = p.conversation_id;
            setStreamState((prev) => ({
              ...prev,
              status: 'retrieving',
              currentStage: 'pgvector_search',
              lastEventId: eventId,
            }));
            break;
          }
          case 'retrieval.started': {
            setStreamState((prev) => ({
              ...prev,
              status: 'retrieving',
              currentStage: 'pgvector_search',
              lastEventId: eventId,
            }));
            break;
          }
          case 'retrieval.completed': {
            setStreamState((prev) => ({
              ...prev,
              status: 'retrieving',
              currentStage: 'tenant_filter',
              lastEventId: eventId,
            }));
            break;
          }
          case 'sources.available': {
            const p = (evt.payload || {}) as Partial<SourcesAvailablePayload>;
            latestSources = normalizeSseSources(p.sources);
            setStreamState((prev) => ({
              ...prev,
              currentStage: 'sources_ready',
              sources: latestSources,
              lastEventId: eventId,
            }));
            break;
          }
          case 'generation.started': {
            setStreamState((prev) => ({
              ...prev,
              status: 'generating',
              currentStage: 'ollama_streaming',
              lastEventId: eventId,
            }));
            break;
          }
          case 'generation.delta': {
            const p = (evt.payload || {}) as Partial<GenerationDeltaPayload> & { text?: string };
            const delta = p.text_delta ?? p.text ?? '';
            if (!firstTokenTime && delta) {
              firstTokenTime = performance.now();
            }
            accumulatedText += delta;
            const ttft = firstTokenTime ? Math.round(firstTokenTime - startTime) : null;
            setStreamState((prev) => ({
              ...prev,
              status: 'generating',
              currentStage: 'ollama_streaming',
              streamedText: accumulatedText,
              latencyTTFTMs: prev.latencyTTFTMs ?? ttft,
              lastEventId: eventId,
            }));
            break;
          }
          case 'message.completed': {
            const p = (evt.payload || {}) as Partial<MessageCompletedPayload>;
            const elapsedMs = Math.max(1, performance.now() - startTime);
            const ttftMs =
              p.time_to_first_token_ms ??
              (firstTokenTime ? Math.round(firstTokenTime - startTime) : Math.round(elapsedMs));
            const totalTokens = p.total_tokens ?? Math.max(1, Math.round(accumulatedText.length / 3.8));
            const tps =
              p.tokens_per_second ?? Math.round((totalTokens / Math.max(0.05, elapsedMs / 1000)) * 10) / 10;

            const finalText = accumulatedText.trim();
            const completedMsg: ChatMessageDTO = {
              id: p.message_id || messageId,
              conversation_id: conversationId,
              role: 'assistant',
              content: finalText,
              created_at: new Date().toISOString(),
              sources: latestSources,
              status: 'completed',
              metrics: {
                ttft_ms: ttftMs,
                tokens_per_second: undefined,
                tokens_per_sec: tps,
                total_tokens: totalTokens,
              } as ChatMessageDTO['metrics'],
            };

            setStreamState((prev) => ({
              ...prev,
              status: 'completed',
              currentStage: 'done',
              streamedText: finalText,
              latencyTTFTMs: ttftMs,
              tokensPerSec: tps,
              totalTokens,
              lastEventId: eventId,
            }));

            if (onComplete) {
              onComplete(completedMsg);
            }
            break;
          }
          case 'message.failed': {
            didFail = true;
            const p = (evt.payload || {}) as Partial<MessageFailedPayload>;
            const errMsg = p.message_user_safe || 'Échec lors du traitement de la requête RAG.';
            setStreamState((prev) => ({
              ...prev,
              status: 'failed',
              currentStage: 'error',
              errorMessage: p.correlation_id ? `${errMsg} (${p.correlation_id})` : errMsg,
              lastEventId: eventId,
            }));
            break;
          }
        }
      };

      const useRealTransport = apiClient !== defaultApiClient || getApiMode() === 'real';

      if (useRealTransport) {
        try {
          await apiClient.streamChat(question, tenantId, handleEvent, {
            conversationId: options?.conversationId,
            presetId: options?.presetId,
            lastEventId: resumeId,
            signal: controller.signal,
          });
        } catch (err) {
          if (controller.signal.aborted || didFail) return;
          const message = err instanceof Error ? err.message : 'Erreur de transport SSE';
          setStreamState((prev) => ({
            ...prev,
            status: 'failed',
            currentStage: 'error',
            errorMessage: message,
          }));
        }
        return;
      }

      // Mode 'memory' : simulation progressive haute fidélité passant par le même réducteur FSM (8 événements)
      let eventCounter = 1;
      const verifiedSources: MessageSourceDTO[] = [
        {
          id: 'src-101-uuid',
          chunk_id: 'chk-84a2-9901',
          document_id: 'doc-fin-01',
          document_name: 'Rapport_Financier_T4_2025.pdf',
          document_type: 'pdf',
          page_number: 14,
          location: 'Page 14, Section II.3 (Fonds Propres & Solvabilité)',
          similarity_score: 0.924,
          lexical_score: 0.81,
          rerank_score: 0.95,
          excerpt:
            'Au 31 décembre 2025, le ratio de solvabilité Common Equity Tier 1 (CET1) ressort à 14,8 %, largement supérieur aux exigences minimales prudentielles Bâle III (10,5 %). Les réserves de liquidité LCR atteignent 162 %.',
          metadata: {
            page_number: 14,
            section: 'Solvabilité Bâle III',
            embedding_model: 'nomic-embed-text-v1.5 (768d)',
            chunk_index: 28,
            tokens_count: 142,
          },
        },
        {
          id: 'src-102-uuid',
          chunk_id: 'chk-71b3-4412',
          document_id: 'doc-fin-02',
          document_name: 'Politique_Provisionnement_Risques.pdf',
          document_type: 'pdf',
          page_number: 7,
          location: 'Page 7, Tableau 1.2 (Provisionnement IFRS 9)',
          similarity_score: 0.871,
          lexical_score: 0.74,
          rerank_score: 0.89,
          excerpt:
            'Le coût du risque reste maîtrisé à 24 points de base des encours sains, reflétant une politique de provisionnement prospective conforme aux exigences de la norme comptable IFRS 9 (Stage 1 et 2).',
          metadata: {
            page_number: 7,
            section: 'IFRS 9 Provisioning',
            embedding_model: 'nomic-embed-text-v1.5 (768d)',
            chunk_index: 15,
            tokens_count: 110,
          },
        },
      ];

      const fullResponseText =
        `D'après les documents certifiés du tenant actuel, voici l'analyse de conformité et de solvabilité :\n\n` +
        `1. **Ratio de Solvabilité CET1 :** Le ratio de fonds propres CET1 s'établit à **14,8 %** au 31 décembre 2025 [Rapport_Financier_T4_2025.pdf, p.14], surpassant le plancher réglementaire Bâle III de 10,5 % avec un coussin de sécurité de 430 points de base.\n\n` +
        `2. **Couverture de Liquidité LCR :** Le ratio LCR atteint **162 %**, garantissant l'absorption de sorties nettes de trésorerie sur un horizon de 30 jours calendaires.\n\n` +
        `3. **Politique de Provisionnement :** Le coût du risque est stabilisé à **24 points de base** [Politique_Provisionnement_Risques.pdf, p.7] sous le modèle prospectif IFRS 9.\n\n` +
        `> **Garantie d'audit :** Ces extraits sont issus de chunks vectorisés par pgvector avec un score de similarité cosinus supérieur à 0.87.`;

      await new Promise((r) => setTimeout(r, 120));
      if (controller.signal.aborted) return;
      handleEvent({
        id: `evt-${eventCounter++}`,
        type: 'message.started',
        payload: { message_id: messageId, conversation_id: conversationId, timestamp: new Date().toISOString() },
      });

      await new Promise((r) => setTimeout(r, 140));
      if (controller.signal.aborted) return;
      handleEvent({
        id: `evt-${eventCounter++}`,
        type: 'retrieval.started',
        payload: { query: question, top_k: 5, similarity_threshold: 0.7 },
      });

      await new Promise((r) => setTimeout(r, 140));
      if (controller.signal.aborted) return;
      handleEvent({
        id: `evt-${eventCounter++}`,
        type: 'retrieval.completed',
        payload: { chunks_found: verifiedSources.length, candidates_evaluated: 12, latency_ms: 42 },
      });

      await new Promise((r) => setTimeout(r, 160));
      if (controller.signal.aborted) return;
      handleEvent({
        id: `evt-${eventCounter++}`,
        type: 'sources.available',
        payload: { sources: verifiedSources },
      });

      await new Promise((r) => setTimeout(r, 140));
      if (controller.signal.aborted) return;
      handleEvent({
        id: `evt-${eventCounter++}`,
        type: 'generation.started',
        payload: { model: 'llama-3.2:3b', system_prompt_tokens: 128 },
      });

      const words = fullResponseText.split(' ');
      let currentWordIndex = 0;

      await new Promise<void>((resolve) => {
        streamIntervalRef.current = window.setInterval(() => {
          if (controller.signal.aborted) {
            if (streamIntervalRef.current) clearInterval(streamIntervalRef.current);
            resolve();
            return;
          }

          const slice = words.slice(currentWordIndex, currentWordIndex + 2).join(' ') + ' ';
          const tokenIdx = Math.floor(currentWordIndex / 2);
          currentWordIndex += 2;

          handleEvent({
            id: `evt-${eventCounter++}`,
            type: 'generation.delta',
            payload: { text_delta: slice, index: tokenIdx },
          });

          if (currentWordIndex >= words.length) {
            if (streamIntervalRef.current) clearInterval(streamIntervalRef.current);
            resolve();
          }
        }, 32);
      });

      if (controller.signal.aborted) return;

      const endTime = performance.now();
      const durationSec = (endTime - (firstTokenTime || startTime)) / 1000;
      const totalTokenCount = Math.round(accumulatedText.length / 3.8);
      const computedTokensPerSec = durationSec > 0 ? Math.round(totalTokenCount / durationSec) : 48;

      handleEvent({
        id: `evt-${eventCounter++}`,
        type: 'message.completed',
        payload: {
          message_id: messageId,
          total_tokens: totalTokenCount,
          time_to_first_token_ms: Math.round((firstTokenTime || startTime) - startTime),
          tokens_per_second: computedTokensPerSec,
          total_duration_ms: Math.round(endTime - startTime),
        },
      });
    },
    [apiClient]
  );

  return {
    streamState,
    startStream,
    abortStream,
    resetStream,
  };
}
