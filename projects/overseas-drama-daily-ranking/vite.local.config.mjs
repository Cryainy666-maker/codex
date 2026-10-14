import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
import path from 'node:path';
export default defineConfig({root:path.resolve('standalone'),plugins:[react()],publicDir:path.resolve('public'),build:{outDir:path.resolve('local-dist'),emptyOutDir:true}});
