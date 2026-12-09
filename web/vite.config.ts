import { svelte } from "@sveltejs/vite-plugin-svelte";
import tailwindcss from "@tailwindcss/vite";
import { defineConfig, lazyPlugins } from "vite-plus";

// csi_motion.py serves the build from ../out/web. `vp dev` proxies the data
// endpoints to a csi_motion.py on port 8550 (CSI_BACKEND to change it).
const backend = process.env.CSI_BACKEND ?? "http://127.0.0.1:8550";

export default defineConfig({
  base: "./",
  build: {
    outDir: "../out/web",
    emptyOutDir: true,
  },
  server: {
    proxy: {
      "/events": backend,
      "/api": backend,
    },
  },
  test: {
    include: ["src/**/*.test.ts"],
  },
  fmt: {},
  lint: {
    jsPlugins: [{ name: "vite-plus", specifier: "vite-plus/oxlint-plugin" }],
    rules: { "vite-plus/prefer-vite-plus-imports": "error" },
    options: { typeAware: true, typeCheck: true },
  },
  // Tailwind must come before Svelte
  plugins: lazyPlugins(() => [tailwindcss(), svelte()]),
});
