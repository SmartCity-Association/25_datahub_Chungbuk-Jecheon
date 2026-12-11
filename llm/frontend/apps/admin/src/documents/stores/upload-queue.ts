import { create } from 'zustand'
import { persist } from 'zustand/middleware'

/**
 * 업로드 진행 큐. 이 저장소의 첫 zustand 스토어다(설계 5.2).
 *
 * 서버에는 인제스트가 끝나기 전까지 문서 행이 없어서(ingest-worker `metadata_db.py`),
 * "업로드 중" 목록을 내려주는 API 가 없다. 대신 우리가 시작한 job_id 를 들고 있다가
 * 화면이 뜰 때마다 `GET /documents/jobs/{job_id}` 로 결론을 맞춘다.
 *
 * Context 가 아니라 모듈 스토어인 이유는 수명이다. Context 는 React 트리에 묶여
 * 페이지를 옮기면 큐가 사라진다. 여기 두면 어느 화면에서도 같은 큐를 본다.
 */
export type UploadItem = {
  /** 서버가 준 유일한 키. 큐 항목의 신원이다. */
  jobId: string
  filename: string
  /** 유령 판정에만 쓴다(upload-job-outcome 참고). */
  startedAt: number
  progress: number
  message: string | null
  /** completed 는 두지 않는다 — 완료 즉시 큐에서 빠지고 아래 문서 목록이 이어받는다. */
  state: 'processing' | 'failed'
  error: string | null
}

type UploadQueueStore = {
  uploads: UploadItem[]
  registerOpen: boolean
  isUploading: boolean
  openRegisterDialog: () => void
  closeRegisterDialog: () => void
  setUploading: (value: boolean) => void
  enqueue: (item: Pick<UploadItem, 'jobId' | 'filename'>) => void
  patch: (jobId: string, patch: Partial<UploadItem>) => void
  remove: (jobId: string) => void
}

export const useUploadQueue = create<UploadQueueStore>()(
  persist(
    (set) => ({
      uploads: [],
      registerOpen: false,
      isUploading: false,

      openRegisterDialog: () => set({ registerOpen: true }),
      closeRegisterDialog: () => set({ registerOpen: false }),
      setUploading: (value) => set({ isUploading: value }),

      enqueue: ({ jobId, filename }) =>
        set((state) =>
          // 같은 job 을 두 번 넣지 않는다. 대조 중 재진입해도 행이 늘지 않아야 한다.
          state.uploads.some((item) => item.jobId === jobId)
            ? state
            : {
                uploads: [
                  {
                    jobId,
                    filename,
                    startedAt: Date.now(),
                    progress: 0,
                    message: null,
                    state: 'processing',
                    error: null,
                  },
                  ...state.uploads,
                ],
              }
        ),

      patch: (jobId, patch) =>
        set((state) => ({
          uploads: state.uploads.map((item) =>
            item.jobId === jobId ? { ...item, ...patch } : item
          ),
        })),

      remove: (jobId) =>
        set((state) => ({ uploads: state.uploads.filter((item) => item.jobId !== jobId) })),
    }),
    {
      // localStorage 키가 된다. 바꾸면 사용자들이 보관 중이던 큐를 잃는다.
      name: 'admin.upload-queue',
      // 다이얼로그 열림·업로드 중 플래그까지 저장하면 새로고침에 다이얼로그가 혼자 뜨거나
      // 끝난 업로드가 계속 진행 중으로 굳는다.
      partialize: (state) => ({ uploads: state.uploads }),
      // 첫 렌더는 서버와 같은 빈 배열이어야 한다. 복원은 마운트 뒤 rehydrate() 로 한다.
      skipHydration: true,
    }
  )
)
