import { defineConfig } from 'vitest/config'

// Unit tests for the Pinia stores run in jsdom: the focus timer touches
// sessionStorage, document.visibilitychange and window.setInterval.
export default defineConfig({
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.ts'],
  },
})
