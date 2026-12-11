export enum ChatFileAttachmentActionType {
  FilesAdded = 'files_added',
  FileUploaded = 'file_uploaded',
  FileUploadedFailed = 'file_upload_failed',
  FileRemoved = 'file_removed',
  Reset = 'reset',
}

export enum ChatFileUploadStatus {
  Idle = 'idle',
  Uploading = 'uploading',
  Queued = 'queued',
  Processing = 'processing',
  Completed = 'completed',
  Failed = 'failed',
  Success = 'success',
  Error = 'error',
}
