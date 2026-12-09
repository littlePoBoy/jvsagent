export interface AuthStatus {
  authenticated: boolean
  enabled: boolean
}

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

async function responseError(response: Response): Promise<Error> {
  try {
    const body = (await response.json()) as { detail?: string }
    return new Error(body.detail ?? `请求失败（${response.status}）`)
  } catch {
    return new Error(`请求失败（${response.status}）`)
  }
}

export async function fetchAuthStatus(): Promise<AuthStatus> {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/status`, {
    credentials: 'include',
    cache: 'no-store',
  })
  if (!response.ok) {
    throw await responseError(response)
  }
  return response.json() as Promise<AuthStatus>
}

export async function login(password: string): Promise<AuthStatus> {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  })
  if (!response.ok) {
    throw await responseError(response)
  }
  return response.json() as Promise<AuthStatus>
}

export async function logout(): Promise<void> {
  await fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
    method: 'POST',
    credentials: 'include',
  })
}
