/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        forest: { 950: '#0b1f17', 900: '#0f2a1f', 800: '#143829', 700: '#1b4a36', 600: '#235e45' },
        emerald: { 50: '#ecfdf5', 100: '#d1fae5', 200: '#a7f3d0', 300: '#6ee7b7', 400: '#34d399', 500: '#10b981', 600: '#059669', 700: '#047857' },
        lime: { 300: '#d4f27a', 400: '#c2ea4f', 500: '#a3d12e' },
        paper: { DEFAULT: '#f7f6f1', 50: '#fbfaf7', 100: '#f2f0e8', 200: '#e6e3d7' },
        charcoal: { DEFAULT: '#1f2421', 700: '#2c332f', 600: '#3d4541', 500: '#5b6560', 400: '#7f8984', 300: '#a8b0ac' },
      },
      fontFamily: {
        sans: ['"Inter"', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'Roboto', 'sans-serif'],
        display: ['"Space Grotesk"', '"Inter"', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      boxShadow: { card: '0 1px 2px rgba(15,42,31,.06), 0 4px 16px -8px rgba(15,42,31,.12)' },
    },
  },
  plugins: [],
}
