import { http, streamEvents, unwrap } from './client'
import type {
  AuthResult, ChatEvent, ChatMode, Conversation, Envelope, KnowledgeBase, LocalModelList, LocalModelStatus, Message, ModelSettings, Page,
  Preview, StudyDocument, Summary, SummaryEvent, User,
} from '../types'

const kb = '/knowledge-bases'
const documents = '/documents'
const conversations = '/conversations'
const pageParams = (page = 1, size = 20) => ({ params: { page, page_size: size } })

export const api = {
  register: (body: { email: string; display_name: string; password: string }) =>
    unwrap(http.post<Envelope<User>>('/auth/register', body)),
  login: (body: { email: string; password: string }) =>
    unwrap(http.post<Envelope<AuthResult>>('/auth/login', body)),
  profile: () => unwrap(http.get<Envelope<User>>('/auth/me')),
  updateProfile: (display_name: string) => unwrap(http.patch<Envelope<User>>('/auth/me', { display_name })),
  changePassword: (current_password: string, new_password: string) =>
    unwrap(http.post<Envelope<null>>('/auth/password', { current_password, new_password })),
  logout: () => unwrap(http.post<Envelope<null>>('/auth/logout')),
  settings: () => unwrap(http.get<Envelope<ModelSettings>>('/settings')),
  localModels: (refresh = false) => unwrap(http.get<Envelope<LocalModelList>>('/models', { params: { refresh } })),
  modelStatus: (refresh = false) => unwrap(http.get<Envelope<LocalModelStatus>>('/models/status', { params: { refresh } })),
  modelPreference: (model: string) => unwrap(http.patch<Envelope<{ model: string }>>('/models/preference', { model })),
  knowledge: (page = 1, size = 20) => unwrap(http.get<Envelope<Page<KnowledgeBase>>>(kb, pageParams(page, size))),
  getKnowledge: (id: string) => unwrap(http.get<Envelope<KnowledgeBase>>(kb + '/' + id)),
  createKnowledge: (body: { name: string; description: string }) => unwrap(http.post<Envelope<KnowledgeBase>>(kb, body)),
  updateKnowledge: (id: string, body: { name: string; description: string }) =>
    unwrap(http.patch<Envelope<KnowledgeBase>>(kb + '/' + id, body)),
  deleteKnowledge: (id: string) => unwrap(http.delete<Envelope<{ cleanup_pending: boolean }>>(kb + '/' + id)),
  documents: (id: string, page = 1) =>
    unwrap(http.get<Envelope<Page<StudyDocument>>>(kb + '/' + id + '/documents', pageParams(page))),
  upload: (id: string, file: File, onProgress: (percentage: number) => void) => {
    const form = new FormData()
    form.append('file', file, file.name)
    return unwrap(http.post<Envelope<StudyDocument>>(kb + '/' + id + '/documents', form, {
      timeout: 180000,
      onUploadProgress(event) {
        if (event.total) onProgress(Math.round(event.loaded / event.total * 100))
      },
    }))
  },
  preview: (id: string, page = 1) =>
    unwrap(http.get<Envelope<Preview>>(documents + '/' + id + '/preview', pageParams(page, 50))),
  retry: (id: string) => unwrap(http.post<Envelope<StudyDocument>>(documents + '/' + id + '/retry')),
  deleteDocument: (id: string) =>
    unwrap(http.delete<Envelope<{ cleanup_pending: boolean }>>(documents + '/' + id)),
  summary: (id: string) => unwrap(http.get<Envelope<Summary>>(documents + '/' + id + '/summary')),
  generateSummary: (id: string, signal: AbortSignal, callback: (event: SummaryEvent) => void) =>
    streamEvents<SummaryEvent>(documents + '/' + id + '/summary', undefined, signal, callback),
  createConversation: (body: { mode: ChatMode; knowledge_base_id: string | null; model?: string }) =>
    unwrap(http.post<Envelope<Conversation>>(conversations, body)),
  conversations: (page = 1, size = 20) =>
    unwrap(http.get<Envelope<Page<Conversation>>>(conversations, pageParams(page, size))),
  conversation: (id: string) => unwrap(http.get<Envelope<Conversation>>(conversations + '/' + id)),
  renameConversation: (id: string, title: string) =>
    unwrap(http.patch<Envelope<Conversation>>(conversations + '/' + id, { title })),
  deleteConversation: (id: string) => unwrap(http.delete<Envelope<null>>(conversations + '/' + id)),
  messages: (id: string, page = 1) =>
    unwrap(http.get<Envelope<Page<Message>>>(conversations + '/' + id + '/messages', pageParams(page, 30))),
  send: (id: string, content: string | undefined, thinking: boolean, signal: AbortSignal, callback: (event: ChatEvent) => void) => {
    const path = conversations + '/' + id + (content === undefined ? '/regenerate' : '/messages/stream')
    return streamEvents<ChatEvent>(path, { content, thinking }, signal, callback)
  },
  stop: (id: string, messageId: string) =>
    unwrap(http.post<Envelope<Message>>(conversations + '/' + id + '/messages/' + messageId + '/stop')),
}
