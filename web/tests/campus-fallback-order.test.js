import { expect, it } from 'vitest'
import { resolveCampusPhotos } from '../src/data/schools'

it('uses an actual school photo ahead of an obsolete pending inventory hint; uploads always win', () => {
  const local = { view: '/campus-photo.jpg', logo: 'crest', assetsPending: false }
  for (const assets_pending of [true, false, undefined]) {
    expect(resolveCampusPhotos({ assets_pending, album_keys: ['crest'] }, local).album).toEqual([
      '/campus-photo.jpg',
    ])
    const r = resolveCampusPhotos(
      { assets_pending, album_keys: ['custom', 'custom', 'next'] },
      local,
    )
    expect(r.album).toEqual(['custom', 'next'])
    expect(r.photosPending).toBe(false)
  }
})
it('neither a stale flag nor a crest is evidence of a photograph', () => {
  for (const assets_pending of [true, false, undefined]) {
    expect(
      resolveCampusPhotos(
        { assets_pending },
        { view: 'crest', logo: 'crest', assetsPending: true },
      ),
    ).toMatchObject({ album: [], assetsPending: true, photosPending: true })
    expect(resolveCampusPhotos({ assets_pending }, {}).photosPending).toBe(true)
  }
})
