import { defineConfig } from "vite";
import { resolve } from "path";
import { copyFileSync, mkdirSync, existsSync, readdirSync } from "fs";
import { join } from "path";

// Plugin: copy static files (manifest.json, HTML, icons) to dist after build.
function copyStaticPlugin() {
  return {
    name: "copy-static",
    closeBundle() {
      const distDir = resolve(__dirname, "dist");
      if (!existsSync(distDir)) mkdirSync(distDir, { recursive: true });
      // manifest.json
      copyFileSync(resolve(__dirname, "manifest.json"), join(distDir, "manifest.json"));
      // sidepanel HTML + CSS
      copyFileSync(resolve(__dirname, "src/sidepanel.html"), join(distDir, "sidepanel.html"));
      copyFileSync(resolve(__dirname, "src/sidepanel.css"), join(distDir, "sidepanel.css"));
      // icons directory
      const iconsDir = resolve(__dirname, "icons");
      if (existsSync(iconsDir)) {
        const iconsDist = join(distDir, "icons");
        if (!existsSync(iconsDist)) mkdirSync(iconsDist);
        for (const f of readdirSync(iconsDir)) {
          copyFileSync(join(iconsDir, f), join(iconsDist, f));
        }
      }
    },
  };
}

export default defineConfig({
  plugins: [copyStaticPlugin()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        background: resolve(__dirname, "src/background.ts"),
        sidepanel: resolve(__dirname, "src/sidepanel.ts"),
      },
      output: {
        entryFileNames: "[name].js",
        chunkFileNames: "[name].js",
        assetFileNames: "[name].[ext]",
      },
    },
  },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.ts"],
    globals: true,
  },
});
