export async function apiFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  const response = await fetch(input, { credentials: 'include', ...init })
  if (response.status === 401 && typeof window !== 'undefined') {
    window.dispatchEvent(new Event('jvs:unauthorized'))
  }
  return response
}
