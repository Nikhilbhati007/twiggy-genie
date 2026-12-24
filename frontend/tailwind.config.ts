import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#FAF8F2",
        brand: {
          DEFAULT: "#174C38",
          hover: "#123C2C",
          soft: "#DDE9DF",
          muted: "#2D6A52",
        },
        accent: {
          DEFAULT: "#F28C45",
          hover: "#E07932",
          soft: "#FDF0E6",
        },
        ink: {
          DEFAULT: "#242824",
          secondary: "#777F78",
          subtle: "#9AA29B",
        },
        surface: {
          DEFAULT: "#FFFFFF",
          subtle: "#F3F1EA",
          border: "#E5E2D9",
        },
      },
      borderRadius: {
        card: "16px",
        panel: "18px",
      },
      boxShadow: {
        card: "0 1px 2px rgba(23, 76, 56, 0.04), 0 4px 16px rgba(36, 40, 36, 0.04)",
        panel: "0 2px 12px rgba(23, 76, 56, 0.05)",
        float: "0 8px 30px rgba(23, 76, 56, 0.08)",
      },
      fontFamily: {
        sans: [
          "Inter",
          "Geist",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};

export default config;
