export type TokenKind = 'chat' | 'agent'

const keyFor = (kind: TokenKind) => `${kind}_token`

export function getToken(kind: TokenKind): string | null {
  return localStorage.getItem(keyFor(kind))
}

export function setToken(kind: TokenKind, token: string) {
  localStorage.setItem(keyFor(kind), token)
}

export function clearToken(kind: TokenKind) {
  localStorage.removeItem(keyFor(kind))
}

export function decodeToken(token: string | null): { sub?: string; role?: string } {
  if (!token) return {}
  try {
    const payload = token.split('.')[1]
    const base64 = payload.replace(/-/g, '+').replace(/_/g, '/')
    const json = decodeURIComponent(
      atob(base64)
        .split('')
        .map((c) => '%' + ('00' + c.charCodeAt(0).toString(16)).slice(-2))
        .join(''),
    )
    return JSON.parse(json)
  } catch {
    return {}
  }
}