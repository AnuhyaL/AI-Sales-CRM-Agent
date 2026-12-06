/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        forest: { 50: '#f0f7f2', 100: '#dcece1', 200: '#b9d9c4', 300: '#8bbf9e', 400: '#5a9f76', 500: '#3a8259', 600: '#2a6745', 700: '#1f5237', 800: '#17402b', 900: '#0f2e1f', 950: '#081d13' },
        emerald: { 50: '#ecfdf5', 100: '#d1fae5', 200: '#a7f3d0', 300: '#6ee7b7', 400: '#34d399', 500: '#10b981', 600: '#059669', 700: '#047857', 800: '#065f46', 900: '#064e3b' },
      },
      fontFamily: { sans: ['Inter', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'sans-serif'] },
      boxShadow: { card: '0 1px 2px rgba(16,24,20,0.04), 0 4px 16px rgba(16,24,20,0.05)' },
    },
  },
  plugins: [],
}
