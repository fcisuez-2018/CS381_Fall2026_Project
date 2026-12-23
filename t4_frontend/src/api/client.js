// all backend calls go through this file

export class ApiError extends Error {
  constructor(code, message) {
    super(message)
    this.code = code
  }
}

const OFFLINE = 'The simulator isn’t running. Start it with “scpp serve --demo-sensors” in the backend folder, then try again.'

// builds the query string, empty values are skipped
export function toQuery(params = {}) {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(params)) {
    if (value === null || value === undefined || value === '' || value.length === 0) continue
    const text = typeof value === 'object' ? (typeof value[0] === 'object' ? JSON.stringify(value) : value.join(',')) : value
    query.set(name, text)
  }
  const text = query.toString()
  return text ? `?${text}` : ''
}

async function send(path, { params, ...options } = {}) {
  let response
  try {
    response = await fetch(path + toQuery(params), options)
  } catch (error) {
    if (options.signal?.aborted) throw error
    throw new ApiError('offline', OFFLINE)
  }
  if (response.ok) return response
  const problem = await response.json().catch(() => null)
  // the backend always replies with json, so this means it is not reachable
  if (!problem?.error) throw new ApiError('offline', OFFLINE)
  throw new ApiError(problem.error.code, problem.error.message)
}

export const get = async (path, params, signal) => (await send(path, { params, signal })).json()

export const getFile = async (path, params) => (await send(path, { params })).blob()

export const post = async (path, body, { signal, headers } = {}) =>
  (await send(path, {
    method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json', ...headers }, signal,
  })).json()

// live events, reconnects if the stream is closed or silent
export function follow(path, { event, onEvent, onConnected, silence = 5_000 }) {
  let stream
  let last
  const open = () => {
    stream?.close()
    last = Date.now()
    stream = new EventSource(path)
    stream.onopen = () => onConnected(true)
    stream.onerror = () => onConnected(false)
    stream.addEventListener(event, (message) => {
      last = Date.now()
      onEvent(JSON.parse(message.data))
    })
  }
  open()
  const watch = setInterval(() => {
    if (stream.readyState === EventSource.CLOSED || Date.now() - last > silence) open()
  }, 2_000)
  return () => {
    clearInterval(watch)
    stream.close()
  }
}
