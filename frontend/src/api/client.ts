import axios from 'axios'
import type { Envelope } from '../types'

export const API_BASE = '/api/v1'
const TOKEN_KEY = 'nexusai.access'

export const readToken = () => sessionStorage.getItem(TOKEN_KEY)
export function saveToken(token: string | null) {
  if (token) sessionStorage.setItem(TOKEN_KEY, token)
  else sessionStorage.removeItem(TOKEN_KEY)
}

export function expireToken() {
  if (!readToken()) return
  saveToken(null)
  window.dispatchEvent(new Event('nexusai:unauthorized'))
}

export class ApiError extends Error {
  constructor(message: string, public status = 0, public code = '') {
    super(message)
  }
}

export function messageOf(error: unknown) {
  return error instanceof ApiError ? error.message : '操作失败，请稍后重试。'
}

export const http = axios.create({ baseURL: API_BASE, timeout: 25000 })
http.interceptors.request.use((config) => {
  const token = readToken()
  if (token) config.headers.Authorization = 'Bearer ' + token
  return config
})
http.interceptors.response.use((res) => res, (error: unknown) => {
  if (!axios.isAxiosError<Envelope<unknown>>(error)) return Promise.reject(error)
  const status = error.response?.status || 0
  if (status === 401 && error.config?.url !== '/auth/login') expireToken()
  const data = error.response?.data
  const message = data?.message || (status === 413 ? '文件超过上传大小限制。' : status ? '请求失败，请稍后重试。' : '无法连接服务器，请稍后重试。')
  return Promise.reject(new ApiError(message, status, data?.code))
})

export const unwrap = async <T>(promise: Promise<{ data: Envelope<T> }>): Promise<T> => (await promise).data.data

export async function streamEvents<T extends { name: string; data: unknown }>(
  path: string, body: unknown, signal: AbortSignal, onEvent: (event: T) => void,
) {
  const token = readToken()
  let response: Response
  try {
    response = await fetch(API_BASE + path, {
      method: 'POST',
      headers: {
        Accept: 'text/event-stream', ...(body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: 'Bearer ' + token } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      signal,
    })
  } catch (error) {
    if (signal.aborted) throw error
    throw new ApiError('无法连接服务器，请稍后重试。')
  }
  if (!response.ok || !response.body) {
    if (response.status === 401) expireToken()
    const error: Partial<Envelope<unknown>> = await response.json().catch(() => ({}))
    throw new ApiError(error.message || '无法开始生成，请稍后重试。', response.status, error.code)
  }
  if (!response.headers.get('content-type')?.startsWith('text/event-stream')) {
    throw new ApiError('服务返回了无法识别的响应。')
  }

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let name = 'message'
  let lines: string[] = []
  let finished = false

  function readLine(line: string) {
    if (!line) {
      if (lines.length) {
        onEvent({ name, data: JSON.parse(lines.join('\n')) } as T)
        if (name === 'done') finished = true
      }
      name = 'message'
      lines = []
    } else if (line.startsWith('event:')) {
      name = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      const value = line.slice(5)
      lines.push(value.startsWith(' ') ? value.slice(1) : value)
    }
  }

  try {
    while (!finished) {
      const result = await reader.read()
      if (result.done) break
      buffer += result.value
      let newline = buffer.indexOf('\n')
      while (newline >= 0) {
        const line = buffer.slice(0, newline)
        buffer = buffer.slice(newline + 1)
        readLine(line.endsWith('\r') ? line.slice(0, -1) : line)
        newline = buffer.indexOf('\n')
      }
    }
    if (!finished) throw new ApiError('连接已中断，请检查历史记录后重试。')
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}
