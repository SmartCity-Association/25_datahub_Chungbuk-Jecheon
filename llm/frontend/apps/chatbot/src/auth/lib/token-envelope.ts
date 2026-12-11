export type TokenEnvelope = {
  prefix: string
  token: string
}

export const splitTokenEnvelope = (value: string): TokenEnvelope => {
  const separatorIndex = value.indexOf('-')
  if (separatorIndex <= 0 || separatorIndex === value.length - 1) {
    throw new Error('Invalid token envelope')
  }
  return {
    prefix: value.slice(0, separatorIndex),
    token: value.slice(separatorIndex + 1),
  }
}
