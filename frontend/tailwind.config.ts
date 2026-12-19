import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0a0b0d",
        panel: "#111317",
        panel2: "#16181d",
        line: "#23262d",
        muted: "#8a909b",
        accent: "#ff6a3d",
        ok: "#3ecf8e",
        warn: "#f5a623",
        danger: "#ff5c5c",
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;
