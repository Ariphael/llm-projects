# --- Build the Angular app ---
FROM node:24-alpine AS build

ENV NG_CLI_ANALYTICS=false
WORKDIR /app

COPY package.json package-lock.json ./
# Use the npm version pinned in package.json ("packageManager"), which wrote the lockfile;
# newer npm releases reject this lockfile's optional @emnapi entries.
RUN --mount=type=cache,target=/root/.npm \
    npm install -g "$(node -p "require('./package.json').packageManager")" && \
    npm ci

COPY . .
RUN npx ng build --configuration production

# --- Serve it with nginx (runs as non-root, listens on 8080) ---
FROM nginxinc/nginx-unprivileged:1.29-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/audit-viewer/browser /usr/share/nginx/html

EXPOSE 8080
