import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, downloadAnnotatedJson } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('api', () => {
  it('accepts successful no-content responses such as project deletion', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(api<void>('/api/sessions/example', { method: 'DELETE' })).resolves.toBeUndefined()
    expect(fetchMock).toHaveBeenCalledWith('/api/sessions/example', { credentials: 'same-origin', method: 'DELETE' })
  })

  it('starts a download using the server-provided annotated JSON filename', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response('{"speaker_tags":[{"name":"Narrator","description":"","scope":"global"}],"system_tags":[],"segments":[{"text":"A line","start":0,"end":1,"timestamp":"00:00:00","speaker":"Narrator"}]}', {
      status: 200,
      headers: { 'Content-Disposition': 'attachment; filename="session-annotated.json"', 'Content-Type': 'application/json' },
    }))
    vi.stubGlobal('fetch', fetchMock)
    vi.stubGlobal('URL', { createObjectURL: vi.fn().mockReturnValue('blob:annotated-export'), revokeObjectURL: vi.fn() })
    const append = vi.spyOn(document.body, 'append')
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const remove = vi.spyOn(HTMLAnchorElement.prototype, 'remove').mockImplementation(() => {})

    await downloadAnnotatedJson('session-id', 'Session')

    const anchor = append.mock.calls[0][0] as HTMLAnchorElement
    expect(fetchMock).toHaveBeenCalledWith('/api/sessions/session-id/export', { credentials: 'same-origin' })
    expect(anchor.download).toBe('session-annotated.json')
    expect(anchor.href).toBe('blob:annotated-export')
    expect(click).toHaveBeenCalledOnce()
    expect(remove).toHaveBeenCalledOnce()
  })
})
