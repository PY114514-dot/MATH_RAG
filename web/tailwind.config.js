/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        bg: {
          DEFAULT: '#FDFCF8',
          panel: '#FEFEFA',
          subtle: '#F0EBE5',
          hover: '#E6DCCD',
        },
        border: {
          DEFAULT: '#DED8CF',
          subtle: '#ECE7DF',
        },
        text: {
          DEFAULT: '#2C2C24',
          dim: '#78786C',
          faint: '#9C9B8E',
        },
        accent: {
          DEFAULT: '#5D7052',
          teal: '#5D7052',
          amber: '#C18C5D',
          red: '#A85448',
        },
      },
      fontFamily: {
        sans: ['Nunito', '"PingFang SC"', '"Microsoft YaHei"', 'system-ui', 'sans-serif'],
        display: ['Fraunces', '"Noto Serif SC"', 'serif'],
        mono: ['"JetBrains Mono"', '"Fira Code"', 'Consolas', 'monospace'],
      },
      animation: {
        'fade-in': 'fadeIn 0.2s ease-out',
        'slide-up': 'slideUp 0.3s ease-out',
        'pulse-slow': 'pulse 2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
    },
  },
  plugins: [],
}
