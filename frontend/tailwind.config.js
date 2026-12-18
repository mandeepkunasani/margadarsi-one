/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: { 50: '#eef4fb', 100: '#d7e5f5', 200: '#aecbea', 300: '#7eaad9', 400: '#4f86c4', 500: '#2f68a8', 600: '#21528a', 700: '#1c4370', 800: '#18375b', 900: '#122943' },
        saffron: { 50: '#fff7ea', 100: '#ffebc7', 400: '#f6a531', 500: '#e8891a', 600: '#c96d10' },
      },
      fontFamily: { sans: ['"Inter"', '"Noto Sans Telugu"', 'system-ui', 'sans-serif'] },
    },
  },
  plugins: [],
}
