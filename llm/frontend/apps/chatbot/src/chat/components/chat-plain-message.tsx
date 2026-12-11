export type ChatPlainMessageProps = {
  text?: string
}

export const ChatPlainParagraphMessage = ({ text = '' }: ChatPlainMessageProps) => {
  return <p className="text-muted-foreground whitespace-pre-wrap break-all">{text}</p>
}

export const ChatPlainHeading1Message = ({ text = '' }: ChatPlainMessageProps) => {
  return <h1 className="my-[0.67em] whitespace-pre-wrap break-all text-[2em] font-bold">{text}</h1>
}

export const ChatPlainHeading2Message = ({ text = '' }: ChatPlainMessageProps) => {
  return (
    <h2 className="my-[0.75em] whitespace-pre-wrap break-all text-[1.5em] font-bold">{text}</h2>
  )
}

export const ChatPlainHeading3Message = ({ text = '' }: ChatPlainMessageProps) => {
  return (
    <h3 className="my-[0.83em] whitespace-pre-wrap break-all text-[1.17em] font-bold">{text}</h3>
  )
}

export const ChatPlainHeading4Message = ({ text = '' }: ChatPlainMessageProps) => {
  return <h4 className="my-[1.12em] whitespace-pre-wrap break-all text-[1em] font-bold">{text}</h4>
}

export const ChatPlainHeading5Message = ({ text = '' }: ChatPlainMessageProps) => {
  return (
    <h5 className="my-[1.5em] whitespace-pre-wrap break-all text-[0.83em] font-bold">{text}</h5>
  )
}

export const ChatPlainHeading6Message = ({ text = '' }: ChatPlainMessageProps) => {
  return (
    <h6 className="my-[1.67em] whitespace-pre-wrap break-all text-[0.67em] font-bold">{text}</h6>
  )
}
