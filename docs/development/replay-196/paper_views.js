// @vitest-environment happy-dom
// Copy into the #165 web/tests directory. Only the transport is replaced.
import { readFileSync } from 'node:fs'
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import PapersView from '../src/views/PapersView.vue'
import RetestView from '../src/views/RetestView.vue'

const get = vi.hoisted(() => vi.fn())
vi.mock('../src/api/http', () => ({ http: { get } }))

for (const ref of ['129c66bd', '89aee4c7', '82329dec', '9a89aa82', '0fb4da41']) {
  const data = JSON.parse(readFileSync(`tests/pages-${ref}.json`, 'utf8'))
  const paged = ref === '129c66bd'
  for (const [label, view] of [['套卷', PapersView], ['二刷', RetestView]]) {
    it.each([199, 200, 401, 501])(`${ref} ${label} %i 条`, async count => {
      const pages = data[count]
      const cursors = paged
        ? Array.from({ length: Math.floor(count / 200) + 1 }, (_, i) => i * 200)
        : count < 200 ? [0] : [0, Math.min(500, count)]
      expect(Object.keys(pages).map(Number)).toEqual(cursors)
      if (!paged && count >= 200) expect(pages[cursors[1]]).toEqual(pages[0])
      get.mockReset().mockImplementation(async (_, { query }) => {
        const page = pages[query.after_id]
        if (!page || get.mock.calls.length > cursors.length) throw new Error('unexpected cursor')
        return page.map(row => ({ ...row }))
      })
      const wrapper = mount(view)
      try {
        await flushPromises()
        expect(get.mock.calls).toEqual(cursors.map(after_id => [
          '/v3/paper-scores', { query: { after_id, limit: 200 } },
        ]))
        if (paged || count < 200) {
          expect(wrapper.find('[role="alert"]').exists()).toBe(false)
          const papers = label === '套卷'
          expect(wrapper.findAll(papers ? '.record-list li' : '.retest-item'))
            .toHaveLength(papers ? count : Math.ceil(count / 2))
        } else {
          expect(wrapper.get('[role="alert"]').text()).toContain('历史得分加载失败')
          expect(wrapper.find('.summary-row').exists()).toBe(false)
          expect(wrapper.findAll('.record-list li, .retest-item')).toHaveLength(0)
        }
      } finally {
        wrapper.unmount()
      }
    })
  }
}
