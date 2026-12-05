/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#eefaf7',
          100: '#d5f2ea',
          500: '#109d7c',
          600: '#0b7e63',
          700: '#09644f'
        }
      }
    }
  },
  plugins: []
}
