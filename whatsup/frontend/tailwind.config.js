/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: '#075E54',
        secondary: '#25D366',
        accent: '#128C7E',
        dark: '#111B21',
        light: '#ECE5DD',
      },
    },
  },
  plugins: [],
}
