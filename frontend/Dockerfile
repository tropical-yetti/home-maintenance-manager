# ---- base: install dependencies ----
FROM node:20-alpine AS base
WORKDIR /app
COPY package.json ./
RUN npm install

# ---- dev: vite dev server with hot reload (used by docker-compose) ----
FROM base AS dev
COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

# ---- build: production bundle ----
FROM base AS build
COPY . .
RUN npm run build

# ---- prod: static bundle served by nginx ----
FROM nginx:alpine AS prod
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
