let _documentSessionId: string | null = null
let _activeJobId: string | null = null

export const documentSessionState = {
  getDocumentSessionId: () => _documentSessionId,
  setDocumentSessionId: (id: string | null) => {
    _documentSessionId = id
  },
  getActiveJobId: () => _activeJobId,
  setActiveJobId: (id: string | null) => {
    _activeJobId = id
  },
  clear: () => {
    _documentSessionId = null
    _activeJobId = null
  },
}
