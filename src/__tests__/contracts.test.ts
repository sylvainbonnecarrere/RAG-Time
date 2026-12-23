/**
 * Tests Unitaires & TNR : US-FRONT-01 & TNR-01
 * Vérification des contrats OpenAPI générés depuis /openapi.json et des adaptateurs typés.
 */

import {
  ChatStreamRequest,
  DocumentDTO,
  MessageSourceDTO,
  OpenApiDocumentRead,
  OpenApiMessageSourceDTO,
  OpenApiPaths,
  OpenApiRagPresetRead,
  OpenApiSchemas,
  OpenApiTenantRead,
  SSEEventType,
} from '../contracts/api-types';
import {
  mapOpenApiDocumentToDTO,
  mapOpenApiPresetToDTO,
  mapOpenApiSourceToDTO,
  mapOpenApiTenantToDTO,
  mapPresetInputToCreate,
  mapTenantInputToCreate,
} from '../contracts/adapters';
import { MemoryApiClient } from '../services/apiClient';

describe('US-FRONT-01 : Contrats OpenAPI & ApiClientPort', () => {
  const client = new MemoryApiClient();

  test('Doit récupérer la liste des tenants avec leurs rôles sans altération', async () => {
    const tenants = await client.getTenants();
    expect(tenants.length).toBeGreaterThan(0);
    expect(tenants[0]).toHaveProperty('id');
    expect(tenants[0]).toHaveProperty('name');
    expect(tenants[0]).toHaveProperty('slug');
    expect(tenants[0]).toHaveProperty('role');
  });

  test('TNR-01 : Vérification de la compatibilité des 8 types d\'événements SSE générés par OpenAPI', () => {
    const expectedEvents: SSEEventType[] = [
      'message.started',
      'retrieval.started',
      'retrieval.completed',
      'generation.started',
      'generation.delta',
      'sources.available',
      'message.completed',
      'message.failed',
    ];

    expect(expectedEvents).toHaveLength(8);
  });

  test('TNR-01 : Vérification des chemins OpenAPI & schémas Pydantic v2 générés', () => {
    const chatStreamPath: keyof OpenApiPaths = '/api/v1/chat/stream';
    const presetSetDefaultPath: keyof OpenApiPaths = '/api/v1/tenants/{tenant_id}/presets/{preset_id}/set-default';
    const dryRunPath: keyof OpenApiPaths = '/api/v1/tenants/{tenant_id}/documents/dry-run';

    expect(chatStreamPath).toBe('/api/v1/chat/stream');
    expect(presetSetDefaultPath).toBe('/api/v1/tenants/{tenant_id}/presets/{preset_id}/set-default');
    expect(dryRunPath).toBe('/api/v1/tenants/{tenant_id}/documents/dry-run');

    const streamReq: ChatStreamRequest = {
      query: 'Quel est le ratio CET1 ?',
      tenant_id: '11111111-1111-1111-1111-111111111111',
    };
    expect(streamReq.query).toContain('CET1');

    // Vérification de présence typée dans OpenApiSchemas
    const schemaCheck: Array<keyof OpenApiSchemas> = [
      'TenantRead',
      'RagPresetRead',
      'DocumentRead',
      'SSEStreamEvent',
      'MessageSourceDTO',
      'StructuredErrorDTO',
    ];
    expect(schemaCheck).toHaveLength(6);
  });

  test('TNR-01 : Mapping strict bidirectionnel via src/contracts/adapters.ts', () => {
    const backendTenant: OpenApiTenantRead = {
      id: '11111111-1111-1111-1111-111111111111',
      name: 'Finance & Fiscalité',
      slug: 'finance-fiscalite',
      category: 'finance',
      description: 'Domaine audit IFRS',
      system_prompt: 'Tu es un auditeur financier.',
      is_active: true,
      created_at: '2026-12-01T10:00:00Z',
      updated_at: '2026-12-01T10:00:00Z',
    };
    const mappedTenant = mapOpenApiTenantToDTO(backendTenant, { documentsCount: 4 });
    expect(mappedTenant.domain).toBe('finance-fiscalite');
    expect(mappedTenant.domain_category).toBe('finance');
    expect(mappedTenant.system_instructions).toBe('Tu es un auditeur financier.');
    expect(mappedTenant.documents_count).toBe(4);

    const createPayload = mapTenantInputToCreate({
      name: 'Juridique RGPD',
      domain: 'juridique-rgpd',
      domain_category: 'legal',
      system_instructions: 'Citer les articles RGPD.',
    });
    expect(createPayload.slug).toBe('juridique-rgpd');
    expect(createPayload.category).toBe('legal');
    expect(createPayload.system_prompt).toBe('Citer les articles RGPD.');

    const backendPreset: OpenApiRagPresetRead = {
      id: '22222222-2222-2222-2222-222222222222',
      tenant_id: backendTenant.id,
      name: 'Équilibré et standard',
      version: 1,
      is_active: true,
      chunking_strategy: 'fixed_sliding',
      chunk_size: 512,
      chunk_overlap: 64,
      similarity_threshold: '0.700',
      retrieval_top_k: 5,
      rerank_enabled: true,
      prefix_section_title: true,
      embedding_model: 'nomic-embed-text-v1.5',
      embedding_dim: 768,
      created_at: '2026-12-01T10:00:00Z',
    };
    const mappedPreset = mapOpenApiPresetToDTO(backendPreset);
    expect(mappedPreset.similarity_threshold).toBeCloseTo(0.7, 3);
    expect(mappedPreset.reranking_enabled).toBe(true);
    expect(mappedPreset.chunking_strategy).toBe('sliding_window');

    const presetCreate = mapPresetInputToCreate(backendTenant.id, {
      name: 'Audit Fin',
      is_active: false,
      chunk_size: 384,
      chunk_overlap: 48,
      similarity_threshold: 0.85,
      retrieval_top_k: 4,
      reranking_enabled: true,
      embedding_model: 'nomic-embed-text-v1.5',
      chunking_strategy: 'markdown_sections',
    });
    expect(presetCreate.rerank_enabled).toBe(true);
    expect(presetCreate.chunking_strategy).toBe('semantic_markdown');

    const backendDoc: OpenApiDocumentRead = {
      id: '33333333-3333-3333-3333-333333333333',
      tenant_id: backendTenant.id,
      name: 'Rapport_2026.pdf',
      file_type: 'pdf',
      source_url: null,
      extraction_method: 'native_parser',
      description: 'Rapport annuel',
      cleaning_stats: {},
      current_version: 1,
      total_chunks: 12,
      created_at: '2026-12-01T10:00:00Z',
      updated_at: '2026-12-01T10:00:00Z',
      versions: [
        {
          id: '44444444-4444-4444-4444-444444444444',
          document_id: '33333333-3333-3333-3333-333333333333',
          version_number: 1,
          sha256_checksum: 'a'.repeat(64),
          file_size_bytes: 2048,
          chunks_count: 12,
          status: 'indexed',
          storage_path: '/vault/doc.pdf',
          created_at: '2026-12-01T10:00:00Z',
        },
      ],
    };
    const mappedDoc: DocumentDTO = mapOpenApiDocumentToDTO(backendDoc);
    expect(mappedDoc.status).toBe('indexed');
    expect(mappedDoc.versions[0].sha256_checksum).toHaveLength(64);

    const backendSource: OpenApiMessageSourceDTO = {
      id: '55555555-5555-5555-5555-555555555555',
      chunk_id: '55555555-5555-5555-5555-555555555555',
      document_id: backendDoc.id,
      document_name: 'Rapport_2026.pdf',
      document_type: 'pdf',
      page_number: 14,
      location: '[Rapport_2026.pdf, p.14]',
      similarity_score: 0.91,
      lexical_score: 0.78,
      rerank_score: 0.94,
      excerpt: 'Le ratio CET1 atteint 14,8 %.',
      metadata: {
        page_number: 14,
        section: 'Solvabilité',
        embedding_model: 'nomic-embed-text-v1.5',
        chunk_index: 3,
        tokens_count: 96,
        thermal_status: 'emerald',
        delta_top1: 0.0,
        sha256_hash: 'b'.repeat(64),
      },
    };
    const mappedSource: MessageSourceDTO = mapOpenApiSourceToDTO(backendSource);
    expect(mappedSource.location).toBe('[Rapport_2026.pdf, p.14]');
    expect(mappedSource.metadata.page_number).toBe(14);
  });

  test('Doit calculer correctement la structure des sources et métadonnées JSONB', async () => {
    const chunk = await client.getChunkDetail('test-chunk-id');
    expect(chunk).not.toBeNull();
    const source = chunk as MessageSourceDTO;
    expect(source.similarity_score).toBeGreaterThanOrEqual(0);
    expect(source.similarity_score).toBeLessThanOrEqual(1);
    expect(source.metadata).toHaveProperty('embedding_model');
    expect(source.metadata).toHaveProperty('chunk_index');
  });
});
