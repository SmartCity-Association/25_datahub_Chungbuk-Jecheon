export const streamingConfig = {
  interval: Number(process.env.NEXT_PUBLIC_STREAMING_INTERVAL) || 20,
}

export type StreamingConfig = typeof streamingConfig
