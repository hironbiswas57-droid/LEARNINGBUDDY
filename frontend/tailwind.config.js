/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#17383a', paper: '#fffdf6', teal: '#078b8c', coral: '#ef7180',
        blue: '#4774c5', yellow: '#f0c64e', mist: '#eef4f1', lavender: '#e7e2f6',
      },
      fontFamily: { sans: ['Manrope', 'Arial', 'sans-serif'], serif: ['Georgia', 'serif'], mono: ['ui-monospace', 'monospace'] },
      boxShadow: { card: '0 16px 45px rgba(23,56,58,.08)' },
    },
  },
  plugins: [],
};
