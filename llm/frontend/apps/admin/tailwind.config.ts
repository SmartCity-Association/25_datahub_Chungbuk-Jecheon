import type { Config } from 'tailwindcss'

const config: Config = {
  content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: '#7c5cff',
          soft: 'rgba(124, 92, 255, 0.08)',
          text: '#5b3fe6',
          50: '#f3f0ff',
          100: '#e7e0ff',
          200: '#d4c5ff',
          300: '#a78bff',
          400: '#8a6fff',
          500: '#7c5cff',
          600: '#6a4be6',
          700: '#5b3fe6',
        },
        canvas: '#f0eee9',
        surface: {
          DEFAULT: '#ffffff',
          muted: '#fafafa',
        },
        ink: {
          DEFAULT: '#18181b',
          muted: '#52525b',
          subtle: '#71717a',
          faint: '#a1a1aa',
        },
        hairline: {
          DEFAULT: '#ededed',
          soft: '#f4f4f5',
        },
        success: {
          DEFAULT: '#1b8a52',
          bg: 'rgba(40, 170, 100, 0.1)',
        },
        warning: {
          DEFAULT: '#b25c00',
          bg: 'rgba(245, 158, 11, 0.12)',
        },
        danger: {
          DEFAULT: '#c84343',
          bg: 'rgba(200, 67, 67, 0.1)',
        },
        border: '#ededed',
        input: '#ededed',
        ring: '#7c5cff',
        background: '#ffffff',
        foreground: '#18181b',
        primary: {
          DEFAULT: '#7c5cff',
          foreground: '#ffffff',
        },
        secondary: {
          DEFAULT: '#f4f4f5',
          foreground: '#18181b',
        },
        muted: {
          DEFAULT: '#fafafa',
          foreground: '#71717a',
        },
        accent: {
          DEFAULT: '#f4f4f5',
          foreground: '#18181b',
        },
        destructive: {
          DEFAULT: '#c84343',
          foreground: '#ffffff',
        },
        card: {
          DEFAULT: '#ffffff',
          foreground: '#18181b',
        },
        popover: {
          DEFAULT: '#ffffff',
          foreground: '#18181b',
        },
      },
      fontFamily: {
        sans: [
          'var(--font-pretendard)',
          'Pretendard Variable',
          'Pretendard',
          'system-ui',
          'sans-serif',
        ],
        mono: ['JetBrains Mono', 'SF Mono', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        '2xs': ['10.5px', { lineHeight: '1.3' }],
      },
      borderRadius: {
        lg: '12px',
        md: '8px',
        sm: '6px',
      },
      boxShadow: {
        card: '0 1px 2px rgba(0, 0, 0, 0.04)',
        pop: '0 24px 60px rgba(0, 0, 0, 0.18), 0 2px 6px rgba(0, 0, 0, 0.06)',
        cta: '0 1px 2px rgba(124, 92, 255, 0.3)',
      },
      keyframes: {
        'fade-in': {
          from: { opacity: '0' },
          to: { opacity: '1' },
        },
        'scale-in': {
          from: { opacity: '0', transform: 'scale(0.96)' },
          to: { opacity: '1', transform: 'scale(1)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 120ms ease-out',
        'scale-in': 'scale-in 140ms cubic-bezier(0.2, 0.8, 0.2, 1)',
      },
      maxWidth: {
        reading: '680px',
      },
      screens: {
        tall: { raw: '(min-height: 900px)' },
      },
    },
  },
  plugins: [require('tailwindcss-animate')],
}

export default config
