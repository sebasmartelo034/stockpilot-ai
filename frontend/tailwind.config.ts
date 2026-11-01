import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./features/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: { DEFAULT: "#0E1B36", 800: "#16264A", 700: "#22345C", 300: "#9AA6C0" },
        pilot: { DEFAULT: "#1D5BD6", 600: "#1849AE", 50: "#EAF0FC" },
        surface: "#F4F6F9",
        line: "#E1E5EC",
        ink: { DEFAULT: "#0E1B36", muted: "#677285" },
        ok: { DEFAULT: "#2E8B57", 50: "#E8F4ED" },
        warn: { DEFAULT: "#B4741A", 50: "#FBF2E3" },
        danger: { DEFAULT: "#C23A2F", 50: "#FBEBE9" },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      fontSize: {
        // Escala modular 1.2 sobre 15px.
        xs: ["12.5px", "18px"],
        sm: ["13.5px", "20px"],
        base: ["15px", "23px"],
        lg: ["18px", "26px"],
        xl: ["21.6px", "29px"],
        "2xl": ["26px", "32px"],
        "3xl": ["31px", "37px"],
      },
    },
  },
  plugins: [],
};

export default config;
