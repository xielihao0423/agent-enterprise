/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: 'var(--brand-color-primary)',
          hover: 'var(--brand-color-primary-hover)',
          active: 'var(--brand-color-primary-active)',
          surface: 'var(--brand-color-primary-bg)',
        },
        canvas: 'var(--brand-color-bg-container)',
        ink: 'var(--brand-color-text)',
        muted: 'var(--brand-color-text-secondary)',
        success: 'var(--brand-color-success)',
        warning: 'var(--brand-color-warning)',
        danger: 'var(--brand-color-error)',
        border: 'var(--brand-color-border)'
      },
      borderRadius: {
        DEFAULT: 'var(--brand-border-radius)',
        lg: 'var(--brand-border-radius-lg)'
      },
      fontFamily: {
        sans: 'var(--brand-font-family)',
        mono: 'var(--brand-font-family-code)'
      }
    }
  },
  plugins: []
};
