/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: '#4f46e5',
          hover: '#4338ca',
          active: '#3730a3',
          soft: '#eef2ff',
          border: '#c7d2fe',
        },
        sidebar: '#0f172a',
        sidebarHover: '#1e293b',
        canvas: '#f8fafc',
        ink: '#0f172a',
        ink700: '#334155',
        ink600: '#475569',
        muted: '#64748b',
        line: '#e2e8f0',
        lineSoft: '#f1f5f9',
        success: '#059669',
        successBg: '#ecfdf5',
        warning: '#d97706',
        warningBg: '#fffbeb',
        danger: '#e11d48',
        dangerBg: '#fff1f2',
        info: '#0284c7',
        infoBg: '#f0f9ff',
        violet: '#7c3aed',
        violetBg: '#f5f3ff',
      },
      borderRadius: {
        DEFAULT: '8px',
        card: '12px',
        badge: '6px',
      },
      boxShadow: {
        card: '0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 1px rgba(15, 23, 42, 0.02)',
        modal: '0 20px 45px rgba(15, 23, 42, 0.18)',
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'PingFang SC', 'Microsoft YaHei', 'Helvetica Neue', 'Arial', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Menlo', 'Consolas', 'Liberation Mono', 'monospace'],
      },
    },
  },
  plugins: [],
};
