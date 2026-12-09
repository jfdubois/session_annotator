const speechErrorKeys: Record<string, string> = {
  transcription_failed: 'player.transcriptionFailed',
  invalid_response: 'player.invalidTranscriptionResponse',
}

export function speechErrorMessageKey(error: unknown): string {
  if (typeof error === 'string') return speechErrorKeys[error] ?? 'player.speechFailed'
  return 'player.speechFailed'
}
