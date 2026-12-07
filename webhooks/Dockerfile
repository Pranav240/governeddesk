# Webhook receiver for Cloud Run (week 11). Built by Cloud Build from this folder only
# (webhooks/.gcloudignore keeps .env and node_modules out of the upload).
# Same Node version as the laptop, where `npm test` runs.
FROM node:24.18.0-bookworm-slim

WORKDIR /srv
ENV NODE_ENV=production HOST=0.0.0.0
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY src ./src

# Cloud Run sets PORT (8080). Secrets come from Secret Manager, not from a .env file.
USER node
CMD ["node", "src/server.mjs"]
