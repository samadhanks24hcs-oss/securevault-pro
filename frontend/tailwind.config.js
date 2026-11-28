const c = (v) => `rgb(var(--${v}) / <alpha-value>)`
/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        bg: c('bg'), surface: c('surface'), raised: c('raised'), line: c('line'),
        ink: c('ink'), muted: c('muted'), accent: c('accent'), pop: c('pop'),
        'on-accent': c('on-accent'), 'on-pop': c('on-pop'),
        ok: c('ok'), warn: c('warn'), danger: c('danger'),
      },
      fontFamily: {
        sans: ['"Instrument Sans Variable"', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
        display: ['"Bricolage Grotesque Variable"', '"Instrument Sans Variable"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"Martian Mono Variable"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'monospace'],
      },
      borderRadius: { sm: '2px', DEFAULT: '4px', md: '5px', lg: '8px', xl: '10px', '2xl': '14px', '3xl': '18px' },
      boxShadow: { card: '6px 6px 0 0 rgb(var(--hard))', hard: '3px 3px 0 0 rgb(var(--ink))' },
    },
  },
  plugins: [],
}
