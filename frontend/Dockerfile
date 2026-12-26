FROM node:22-alpine

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

EXPOSE 5173
# vite preview serves the build and proxies /api to the backend (VITE_API_PROXY, set in docker-compose.yml).
CMD ["npx", "vite", "preview", "--host", "0.0.0.0", "--port", "5173"]
