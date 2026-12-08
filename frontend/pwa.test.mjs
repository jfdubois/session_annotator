import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

describe('Android install metadata', () => {
  it('declares a standalone app and the required installed icons', () => {
    const publicDir = resolve(process.cwd(), 'public')
    const manifest = JSON.parse(readFileSync(resolve(publicDir, 'manifest.webmanifest'), 'utf8'))
    const html = readFileSync(resolve(process.cwd(), 'index.html'), 'utf8')

    expect(manifest.name).toBe('Session Annotator')
    expect(manifest.short_name).toBe('Annotator')
    expect(manifest.start_url).toBe('/')
    expect(manifest.display).toBe('standalone')
    expect(manifest.icons.map(icon => icon.sizes)).toEqual(expect.arrayContaining(['192x192', '512x512']))
    for (const icon of manifest.icons) {
      expect(() => readFileSync(resolve(publicDir, icon.src.slice(1)))).not.toThrow()
    }
    expect(html).toContain('<link rel="manifest" href="/manifest.webmanifest"')
  })
})
