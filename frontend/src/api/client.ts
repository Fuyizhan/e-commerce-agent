import axios, { AxiosError } from 'axios'

export const api = axios.create({
  baseURL: '',
  timeout: 30000,
})

export function authHeaders(token: string) {
  return { Authorization: `Bearer ${token}` }
}

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<{ detail?: string; message?: string }>
    return axiosError.response?.data?.detail || axiosError.response?.data?.message || axiosError.message
  }
  return error instanceof Error ? error.message : '请求失败'
}