/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Origin only (e.g. http://localhost:8000), never a path prefix like /api. */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
