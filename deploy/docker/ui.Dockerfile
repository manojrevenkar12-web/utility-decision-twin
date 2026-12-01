FROM node:20-slim AS build
WORKDIR /app
COPY ui/package*.json ./ui/
RUN cd ui && npm ci
COPY ui ./ui
COPY reports ./reports
ARG VITE_OPERATOR_API=""
RUN cd ui && npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine
COPY --from=build /app/ui/dist /usr/share/nginx/html
EXPOSE 8080
