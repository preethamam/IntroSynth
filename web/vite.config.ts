import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Older targets would turn light-dark() into rules that follow only the computer, and not the choice in the app
export default defineConfig({ plugins: [react()], build: { outDir: "dist", cssTarget: ["chrome123", "firefox120", "safari17.5"] } });
