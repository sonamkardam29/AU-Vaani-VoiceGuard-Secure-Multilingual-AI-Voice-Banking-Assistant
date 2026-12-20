/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        au: {
          purple: '#3B1F5C',
          violet: '#6B3FA0',
          orange: '#E4580B',
          teal: '#1F8F89',
          lavender: '#F4EFF9',
        },
      },
    },
  },
  plugins: [],
}
