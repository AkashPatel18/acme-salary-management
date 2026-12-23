import { defineConfig } from '@playwright/test'

// Runs against an app that is already up: a local one, or the Docker image in CI.
export default defineConfig({
  testDir: './e2e',
  forbidOnly: !!process.env.CI,
  reporter: 'list',
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:8000',
    // The installed Google Chrome, which GitHub's Ubuntu runners also have: no download.
    channel: 'chrome',
  },
})
