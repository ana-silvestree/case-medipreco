/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#071A26', // Azul-noturno real do cabeçalho Medipreço
          900: '#0C2536',
          800: '#16384E',
        },
        brand: {
          50: '#ECFDF8',
          100: '#D1FAE5',
          500: '#00A88F',
          600: '#008F7A',
          700: '#007363',
        },
      },
      fontFamily: {
        display: ['"Plus Jakarta Sans"', 'system-ui', 'sans-serif'],
        sans: ['"DM Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 2px rgba(7, 26, 38, 0.04), 0 1px 3px rgba(7, 26, 38, 0.02)',
        elevated: '0 8px 24px -6px rgba(7, 26, 38, 0.08), 0 2px 6px -2px rgba(7, 26, 38, 0.04)',
      },
    },
  },
  plugins: [],
}
