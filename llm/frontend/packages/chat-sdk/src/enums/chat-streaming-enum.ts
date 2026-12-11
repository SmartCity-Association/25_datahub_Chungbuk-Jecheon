export const STREAMING_TIMEOUT_MS = 15000

export enum ChatStreamEventType {
  Stream = 'stream',
  Error = 'error',
  Done = 'done',
  Message = 'message',
}

export enum ChatThreadActionType {
  Reset = 'reset',
  ClearThread = 'clear_thread',
  TruncateAfter = 'truncate_after',
  Cancel = 'cancel',
  Restore = 'restore',
  Input = 'input',
  Start = 'start',
  Metadata = 'metadata',
  End = 'end',
  Like = 'like',
  Error = 'error',
  Done = 'done',
  MessageDelta = 'message_delta',
  MessageStart = 'message_start',
  RichResponse = 'rich_response',
  Sources = 'sources',
  ProcessChapterDelta = 'process_chapter_delta',
  ProcessBodyDelta = 'process_body_delta',
  ProcessDone = 'process_done',
  FollowUpQuestions = 'follow_up_questions',

  ToolCall = 'tool_call',
  ToolResult = 'tool_result',
  Block = 'block',
}
