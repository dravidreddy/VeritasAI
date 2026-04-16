FROM node:20-alpine

WORKDIR /app

# Install dependencies based on the preferred package manager
COPY package.json package-lock.json* ./
RUN npm install

# Copy application source
COPY . .

# Expose Next.js server port
EXPOSE 3000

# Start development server (or customize for build/start in prod)
CMD ["npm", "run", "dev"]
