import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const read = (path) => readFileSync(new URL(path, import.meta.url))

describe('footer filing icon', () => {
  it('uses a WebP URL while retaining identical bytes at the legacy URL', () => {
    const current = read('../public/police-beian.webp')
    expect(current.toString('ascii', 0, 4)).toBe('RIFF')
    expect(current.toString('ascii', 8, 12)).toBe('WEBP')
    expect(current.equals(read('../public/police-beian.png'))).toBe(true)
    expect(read('../src/components/SiteFooter.vue').toString()).toContain(
      '${import.meta.env.BASE_URL}police-beian.webp',
    )
  })
})
