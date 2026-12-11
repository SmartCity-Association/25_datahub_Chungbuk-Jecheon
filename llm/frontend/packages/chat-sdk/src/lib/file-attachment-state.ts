let _hasFiles = false

export const fileAttachmentState = {
  getHasFiles: () => _hasFiles,
  setHasFiles: (value: boolean) => {
    _hasFiles = value
  },
}
