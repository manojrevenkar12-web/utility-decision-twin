FROM node:20-slim AS build
WORKDIR /app
COPY services/operator-api/package*.json ./
RUN npm ci
COPY services/operator-api/tsconfig.json ./
COPY services/operator-api/src ./src
RUN npm run build && npm prune --omit=dev

FROM node:20-slim
WORKDIR /app
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY services/operator-api/package.json ./
USER node
ENV PORT=8080 UDT_AUDIT_PATH=/audit/audit.jsonl
EXPOSE 8080
CMD ["node", "dist/server.js"]
