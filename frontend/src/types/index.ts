export interface Envelope<T> {
  success: boolean
  data: T
  message: string
  code?: string
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface User {
  id: string
  email: string
  display_name: string
  created_at: string
}

export interface AuthResult {
  access_token: string
  token_type: 'bearer'
  user: User
}

export interface KnowledgeBase {
  id: string
  name: string
  description: string
  file_count: number
  completed_count: number
  created_at: string
  updated_at: string
}

export type DocumentStatus = 'pending' | 'processing' | 'completed' | 'failed'

export interface StudyDocument {
  id: string
  knowledge_base_id: string
  filename: string
  extension: 'pdf' | 'docx' | 'txt' | 'md'
  size_bytes: number
  status: DocumentStatus
  error_message: string | null
  chunk_count: number
  summarized_at: string | null
  created_at: string
  updated_at: string
}

export interface Preview {
  text: string
  offset: number
  total_characters: number
}

export interface Summary {
  content: string
  summarized_at: string | null
}

export interface Citation {
  number: number
  document_id: string
  filename: string
  chunk_id: string
  chunk_index: number
  page_number: number | null
  excerpt: string
  score: number
}

export type ChatMode = 'general' | 'rag'

export interface Conversation {
  id: string
  knowledge_base_id: string | null
  title: string
  mode: ChatMode
  model: string | null
  created_at: string
  updated_at: string
}

export interface Message {
  id: string
  conversation_id: string
  sequence: number
  role: 'user' | 'assistant'
  status: 'completed' | 'generating' | 'stopping' | 'cancelled' | 'failed'
  content: string
  citations: Citation[]
  error_message: string | null
  model: string | null
  thinking: string | null
  thinking_enabled: boolean | null
  metrics: GenerationMetrics | null
  created_at: string
  updated_at: string
}

export interface ModelSettings {
  llm_model: string
  embedding_model: string
  llm_configured: boolean
  embedding_configured: boolean
  max_upload_size_mb: number
}

export type ChatEvent =
  | { name: 'start'; data: { question: Message; answer: Message } }
  | { name: 'delta'; data: { text: string } }
  | { name: 'thinking'; data: { text: string } }
  | { name: 'phase'; data: { stage: 'retrieving' | 'waiting_model' } }
  | { name: 'error'; data: { code: string; message: string } }
  | { name: 'done'; data: { message: Message | null } }

export interface GenerationMetrics {
  model: string | null
  prompt_tokens: number | null
  output_tokens: number | null
  tokens_per_second: number | null
  load_ms: number | null
  model_ms: number | null
  first_answer_ms: number | null
  retrieval_ms: number | null
  elapsed_ms: number | null
}

export interface LocalModel {
  name: string
  parameter_size: string | null
  size_bytes: number | null
  chat: boolean
  embedding: boolean
  thinking: 'toggle' | 'required' | 'unsupported' | 'unknown'
}

export interface LocalModelList {
  connected: boolean
  default_model: string
  preferred_model: string | null
  models: LocalModel[]
  error: string | null
}

export interface LocalModelStatus extends LocalModelList {
  version: string | null
  running: {
    name: string
    memory_bytes: number | null
    vram_bytes: number | null
    context_tokens: number | null
  }[] | null
  last_generation: GenerationMetrics | null
  last_generated_at: string | null
}

export type SummaryEvent =
  | { name: 'start'; data: { sections_estimate: number } }
  | { name: 'progress'; data: { completed: number; total: number } }
  | { name: 'error'; data: { code: string; message: string } }
  | { name: 'done'; data: { summary: Summary | null } }
