// @vitest-environment happy-dom
import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import AiSources from '../src/components/AiSources.vue'

it('labels the actual destination of mapped references separately from their titles', () => {
  const wrapper = mount(AiSources, {
    props: {
      sources: [
        { title: '学习资料', url: 'https://example.test/unit' },
        { title: '未映射', url: 'not a URL' },
      ],
    },
  })
  expect(wrapper.get('summary').text()).toBe('参考资料 1 条')
  const link = wrapper.get('a')
  expect(link.text()).toBe('学习资料 · example.test')
  expect(link.attributes('href')).toBe('https://example.test/unit')
  expect(link.attributes('rel')).toBe('noopener noreferrer')
})
it('does not present absent or unmapped data as sources', () => {
  for (const sources of [[], [{ title: '正文提到资料' }], [{ url: 'file:local-note' }]]) {
    expect(mount(AiSources, { props: { sources } }).find('details').exists()).toBe(false)
  }
})
