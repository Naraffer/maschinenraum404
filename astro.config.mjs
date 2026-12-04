import { defineConfig } from 'astro/config';
import tailwind from '@astrojs/tailwind';
import sitemap from '@astrojs/sitemap';

export default defineConfig({
  site: 'https://maschinenraum404.com',
  integrations: [tailwind(), sitemap()],
});
