/**
 * Adaptateurs OpenAPI <-> Modèles UI RAGTIME (US-FRONT-01 / TNR-01)
 * Fonctions pures garantissant l'alignement strict avec openapi-generated.ts
 * sans casser les composants React existants.
 */

import {
  ChunkingStrategy,
  CurrentUserResponse,
  DocumentDTO,
  DocumentType,
  DocumentVersionDTO,
  DomainCategory,
  IngestionJobDTO,
  JobStatus,
  MessageSourceDTO,
  OpenApiDocumentRead,
  OpenApiIngestionJobRead,
  OpenApiMessageSourceDTO,
  OpenApiRagPresetCreate,
  OpenApiRagPresetRead,
  OpenApiRagPresetUpdate,
  OpenApiTenantCreate,
  OpenApiTenantRead,
  OpenApiTenantUpdate,
  OpenApiUserSessionResponse,
  RagPresetDTO,
  TenantDTO,
  TenantRole,
  UserDTO,
  UUID,
} from './api-types';

const VALID_DOMAIN_CATEGORIES: readonly DomainCategory[] = [
  'general',
  'legal',
  'tech',
  'health',
  'science',
  'education',
  'hr',
  'finance',
  'custom',
];

const BACKEND_TO_UI_STRATEGY: Record<string, ChunkingStrategy> = {
  fixed_sliding: 'sliding_window',
  sliding_window: 'sliding_window',
  semantic_markdown: 'markdown_sections',
  markdown_sections: 'markdown_sections',
  sentence_boundary: 'sentence_boundary',
};

const UI_TO_BACKEND_STRATEGY: Record<ChunkingStrategy, string> = {
  sliding_window: 'fixed_sliding',
  markdown_sections: 'semantic_markdown',
  sentence_boundary: 'sentence_boundary',
};

function normalizeDomainCategory(raw: string): DomainCategory {
  if (raw === 'medical') {
    return 'health';
  }
  return VALID_DOMAIN_CATEGORIES.includes(raw as DomainCategory)
    ? (raw as DomainCategory)
    : 'custom';
}

function inferEmbeddingDim(embeddingModel: string): number {
  const model = embeddingModel.toLowerCase();
  if (model.includes('bge-m3') || model.includes('mistral-embed')) {
    return 1024;
  }
  if (model.includes('text-embedding-3-large')) {
    return 3072;
  }
  if (model.includes('text-embedding-3-small')) {
    return 1536;
  }
  return 768;
}

function normalizeDocumentType(raw: string): DocumentType {
  switch (raw) {
    case 'pdf':
    case 'markdown':
    case 'sql':
    case 'notion':
      return raw;
    case 'md':
      return 'markdown';
    case 'html_url':
    case 'txt':
    default:
      return 'markdown';
  }
}

function normalizeJobStatus(raw: string): JobStatus {
  switch (raw) {
    case 'pending':
    case 'processing':
    case 'indexed':
    case 'failed':
      return raw;
    default:
      return 'indexed';
  }
}

/**
 * Convertit un TenantRead OpenAPI vers le modèle UI TenantDTO.
 */
export function mapOpenApiTenantToDTO(
  tenant: OpenApiTenantRead,
  opts?: { documentsCount?: number; role?: TenantRole; defaultEmbeddingModel?: string },
): TenantDTO {
  return {
    id: tenant.id,
    name: tenant.name,
    slug: tenant.slug,
    domain: tenant.slug,
    domain_category: normalizeDomainCategory(tenant.category),
    description: tenant.description ?? undefined,
    system_instructions: tenant.system_prompt,
    default_embedding_model: opts?.defaultEmbeddingModel,
    created_at: tenant.created_at,
    is_active: tenant.is_active,
    role: opts?.role ?? 'admin',
    documents_count: opts?.documentsCount ?? 0,
  };
}

/**
 * Convertit une saisie UI de création de tenant vers TenantCreate OpenAPI.
 */
export function mapTenantInputToCreate(input: {
  name: string;
  domain: string;
  domain_category: DomainCategory;
  description?: string;
  system_instructions?: string;
  is_active?: boolean;
}): OpenApiTenantCreate {
  return {
    name: input.name,
    slug: input.domain,
    category: input.domain_category,
    description: input.description ?? null,
    system_prompt: input.system_instructions ?? '',
    is_active: input.is_active ?? true,
  };
}

/**
 * Convertit un RagPresetRead OpenAPI vers le modèle UI RagPresetDTO.
 */
export function mapOpenApiPresetToDTO(preset: OpenApiRagPresetRead): RagPresetDTO {
  return {
    id: preset.id,
    tenant_id: preset.tenant_id,
    name: preset.name,
    version: preset.version,
    is_active: preset.is_active,
    chunk_size: preset.chunk_size,
    chunk_overlap: preset.chunk_overlap,
    similarity_threshold: Number(preset.similarity_threshold),
    retrieval_top_k: preset.retrieval_top_k,
    reranking_enabled: preset.rerank_enabled,
    embedding_model: preset.embedding_model,
    created_at: preset.created_at,
    updated_at: preset.created_at,
    chunking_strategy:
      BACKEND_TO_UI_STRATEGY[preset.chunking_strategy] ?? 'sliding_window',
    prefix_section_title: preset.prefix_section_title,
  };
}

/**
 * Convertit une configuration de preset UI vers RagPresetCreate OpenAPI.
 */
export function mapPresetInputToCreate(
  tenantId: UUID,
  preset: Omit<RagPresetDTO, 'id' | 'version' | 'created_at' | 'updated_at' | 'tenant_id'> & {
    version?: number;
    embedding_dim?: number;
  },
): OpenApiRagPresetCreate {
  const strategy: ChunkingStrategy = preset.chunking_strategy ?? 'sliding_window';
  return {
    tenant_id: tenantId,
    name: preset.name,
    version: preset.version ?? 1,
    is_active: preset.is_active,
    chunking_strategy: UI_TO_BACKEND_STRATEGY[strategy] ?? 'fixed_sliding',
    chunk_size: preset.chunk_size,
    chunk_overlap: preset.chunk_overlap,
    similarity_threshold: preset.similarity_threshold,
    retrieval_top_k: preset.retrieval_top_k,
    rerank_enabled: preset.reranking_enabled,
    prefix_section_title: preset.prefix_section_title ?? true,
    embedding_model: preset.embedding_model,
    embedding_dim: preset.embedding_dim ?? inferEmbeddingDim(preset.embedding_model),
  };
}

/**
 * Convertit un DocumentRead OpenAPI vers le modèle UI DocumentDTO.
 */
export function mapOpenApiDocumentToDTO(doc: OpenApiDocumentRead): DocumentDTO {
  const versions: DocumentVersionDTO[] = (doc.versions ?? []).map((v) => ({
    version_number: v.version_number,
    sha256_checksum: v.sha256_checksum,
    file_size_bytes: v.file_size_bytes,
    created_at: v.created_at,
    status: normalizeJobStatus(v.status),
    chunks_count: v.chunks_count,
  }));

  const latestVersion =
    versions.find((v) => v.version_number === doc.current_version) ??
    versions[versions.length - 1];

  return {
    id: doc.id,
    tenant_id: doc.tenant_id,
    name: doc.name,
    file_type: normalizeDocumentType(doc.file_type),
    current_version: doc.current_version,
    versions,
    created_at: doc.created_at,
    updated_at: doc.updated_at,
    total_chunks: doc.total_chunks,
    status: latestVersion ? latestVersion.status : 'indexed',
    description: doc.description ?? undefined,
  };
}

/**
 * Convertit un MessageSourceDTO OpenAPI vers le modèle UI MessageSourceDTO.
 */
export function mapOpenApiSourceToDTO(source: OpenApiMessageSourceDTO): MessageSourceDTO {
  return {
    id: source.id,
    chunk_id: source.chunk_id,
    document_id: source.document_id,
    document_name: source.document_name,
    document_type: normalizeDocumentType(source.document_type),
    page_number: source.page_number ?? undefined,
    location: source.location,
    similarity_score: source.similarity_score,
    lexical_score: source.lexical_score ?? undefined,
    rerank_score: source.rerank_score ?? undefined,
    excerpt: source.excerpt,
    metadata: {
      page_number: source.metadata.page_number ?? undefined,
      section: source.metadata.section ?? undefined,
      embedding_model: source.metadata.embedding_model,
      chunk_index: source.metadata.chunk_index,
      tokens_count: source.metadata.tokens_count,
    },
  };
}

function normalizeTenantRole(raw?: string | null): TenantRole {
  switch (raw) {
    case 'owner':
    case 'admin':
    case 'member':
    case 'viewer':
      return raw;
    case 'auditor':
      return 'member';
    default:
      return 'member';
  }
}

/**
 * Convertit une mise à jour partielle de TenantDTO vers TenantUpdate OpenAPI.
 */
export function mapTenantUpdateToOpenApi(updates: Partial<TenantDTO>): OpenApiTenantUpdate {
  const payload: OpenApiTenantUpdate = {};
  if (updates.name !== undefined) payload.name = updates.name;
  if (updates.description !== undefined) payload.description = updates.description;
  if (updates.system_instructions !== undefined) payload.system_prompt = updates.system_instructions;
  if (updates.is_active !== undefined) payload.is_active = updates.is_active;
  return payload;
}

/**
 * Convertit une mise à jour partielle de RagPresetDTO vers RagPresetUpdate / VersionCreate OpenAPI.
 */
export function mapPresetUpdateToOpenApi(updates: Partial<RagPresetDTO>): OpenApiRagPresetUpdate {
  const payload: OpenApiRagPresetUpdate = {};
  if (updates.name !== undefined) payload.name = updates.name;
  if (updates.chunk_size !== undefined) payload.chunk_size = updates.chunk_size;
  if (updates.chunk_overlap !== undefined) payload.chunk_overlap = updates.chunk_overlap;
  if (updates.similarity_threshold !== undefined) payload.similarity_threshold = updates.similarity_threshold;
  if (updates.retrieval_top_k !== undefined) payload.retrieval_top_k = updates.retrieval_top_k;
  if (updates.reranking_enabled !== undefined) payload.rerank_enabled = updates.reranking_enabled;
  if (updates.prefix_section_title !== undefined) payload.prefix_section_title = updates.prefix_section_title;
  if (updates.embedding_model !== undefined) {
    payload.embedding_model = updates.embedding_model;
    payload.embedding_dim = inferEmbeddingDim(updates.embedding_model);
  }
  if (updates.chunking_strategy !== undefined) {
    payload.chunking_strategy = UI_TO_BACKEND_STRATEGY[updates.chunking_strategy] ?? updates.chunking_strategy;
  }
  return payload;
}

/**
 * Convertit un IngestionJobRead OpenAPI vers le modèle UI IngestionJobDTO.
 */
export function mapOpenApiIngestionJobToDTO(job: OpenApiIngestionJobRead): IngestionJobDTO {
  return {
    job_id: job.job_id,
    tenant_id: job.tenant_id,
    document_id: job.document_id,
    document_name: job.document_name,
    version: job.version,
    status: normalizeJobStatus(job.status),
    progress_pct: job.progress_pct,
    step_description: job.step_description,
    sha256: job.sha256,
    created_at: job.created_at,
  };
}

/**
 * Convertit une réponse UserSessionResponse (/auth/login) vers UserDTO sans JWT JS.
 */
export function mapUserSessionToDTO(
  session: OpenApiUserSessionResponse,
  fallbackTenantId: UUID = '',
): UserDTO {
  return {
    id: session.username,
    email: session.username,
    name: session.username.split('@')[0] || session.username,
    tenant_id: session.tenant_id ?? fallbackTenantId,
    roles: [normalizeTenantRole(session.role)],
  };
}

/**
 * Convertit CurrentUserResponse (/auth/me) vers UserDTO ou null si non authentifié.
 */
export function mapCurrentUserToDTO(
  current: CurrentUserResponse,
  fallbackTenantId: UUID = '',
): UserDTO | null {
  if (!current.authenticated || !current.username) {
    return null;
  }
  return {
    id: current.user_id ?? current.username,
    email: current.username,
    name: current.username.split('@')[0] || current.username,
    tenant_id: current.tenant_id ?? fallbackTenantId,
    roles: [normalizeTenantRole(current.role)],
  };
}
