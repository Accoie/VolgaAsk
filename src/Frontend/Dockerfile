FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
COPY patches/ ./patches/
RUN npm ci
COPY . .
RUN npm run build

FROM scratch
COPY --from=build /app/dist /dist
