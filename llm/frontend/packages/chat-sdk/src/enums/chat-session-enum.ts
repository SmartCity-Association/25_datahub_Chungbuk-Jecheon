export enum ChatSessionAuditEventType {
  PersonalInfo = 'PERSONAL_INFO',
  SemanticRepeat = 'SEMANTIC_REPEAT',
  SensitiveInfo = 'SENSITIVE_INFO',
  TemporalRepeat = 'TEMPORAL_REPEAT',
  Unknown = 'UNKNOWN',
}

export enum ChatSessionType {
  Conversation = 'CONVERSATION',
  Document = 'DOCUMENT',
}

export enum ChatConversationType {
  FileUploadMode = 'fileUploadMode',
  TextOnlyMode = 'onlyTextMode',
}
