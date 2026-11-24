/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        'amz-dark': '#131921',
        'amz-sub': '#232F3E',
        'amz-hover': '#37475A',
        'amz-orange': '#FF9900',
        'amz-search': '#FEBD69',
        'amz-yellow': '#FFD814',
        'amz-yellow-hover': '#F7CA00',
        'amz-amber': '#FFA41C',
        'amz-amber-hover': '#FA8900',
        'amz-teal': '#007185',
        'amz-rust': '#C7511F',
        'amz-star': '#DE7921',
        'amz-badge': '#E47911',
        'amz-canvas': '#E3E6E6',
      },
      fontFamily: {
        sans: [
          '"PingFang SC"',
          '"Microsoft YaHei"',
          '"Amazon Ember"',
          'Arial',
          'sans-serif',
        ],
      },
    },
  },
  plugins: [],
}
