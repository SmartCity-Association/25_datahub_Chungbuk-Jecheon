/** ValidationError */
export interface ValidationError {
  loc: (string | number)[]
  msg: string
  type: string
  input?: unknown
  ctx?: object
}

/** HTTPValidationError */
export interface HTTPValidationError {
  detail?: ValidationError[]
}
