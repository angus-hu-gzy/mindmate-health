/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#F6F5F0',
        surface: '#FFFFFF',
        ink: {
          DEFAULT: '#1B201E',
          muted: '#5E6863',
          subtle: '#8B9590'
        },
        line: '#E8E5DC',
        brand: {
          50: '#ECF7F3',
          100: '#D2EDE4',
          200: '#A6DBCA',
          500: '#1C8A70',
          600: '#156F5A',
          700: '#105746'
        },
        warm: {
          50: '#FDF7ED',
          100: '#F9EBD3',
          600: '#C97A1A',
          700: '#9A5B10'
        }
      },
      fontFamily: {
        sans: [
          '-apple-system',
          'BlinkMacSystemFont',
          '"PingFang SC"',
          '"Hiragino Sans GB"',
          '"Microsoft YaHei"',
          'Inter',
          'sans-serif'
        ]
      },
      boxShadow: {
        soft: '0 2px 12px -2px rgba(27, 32, 30, 0.05), 0 1px 3px 0 rgba(27, 32, 30, 0.03)',
        float: '0 8px 28px -6px rgba(27, 32, 30, 0.12)'
      }
    }
  },
  plugins: []
}
