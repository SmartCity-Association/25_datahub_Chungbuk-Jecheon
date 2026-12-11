import React, { useEffect, useState } from 'react'

export const useFileDragAndDrop = (
  shouldListen: boolean,
  fileInputRef: React.RefObject<HTMLInputElement>,
  accepts?: string[]
) => {
  const [isDragging, setIsDragging] = useState(false)

  // 화면 전체에 드래그 앤 드롭 이벤트 리스너 등록
  useEffect(() => {
    if (!shouldListen || !fileInputRef.current) return

    const handleGlobalDragEnter = (e: DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(true)
    }

    const handleGlobalDragOver = (e: DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
    }

    const handleGlobalDragLeave = (e: DragEvent) => {
      e.preventDefault()
      e.stopPropagation()

      // document 밖으로 나가는 경우에만 isDragging을 false로 설정
      if (e.clientX === 0 && e.clientY === 0) {
        setIsDragging(false)
      }
    }

    const handleGlobalDrop = (e: DragEvent) => {
      e.preventDefault()
      e.stopPropagation()
      setIsDragging(false)

      const droppedFiles = e.dataTransfer?.files
      if (!droppedFiles || droppedFiles.length === 0) return

      const fileArray = Array.from(droppedFiles)

      // DataTransfer 객체 생성
      const dataTransfer = new DataTransfer()
      fileArray.forEach((file) => {
        dataTransfer.items.add(file)
      })

      // input의 files 속성에 할당
      if (fileInputRef.current) {
        fileInputRef.current.files = dataTransfer.files

        const event = new Event('change', { bubbles: true }) // change event trigger
        fileInputRef.current.dispatchEvent(event)
      }
    }

    // 전역 이벤트 리스너 등록
    document.addEventListener('dragenter', handleGlobalDragEnter)
    document.addEventListener('dragover', handleGlobalDragOver)
    document.addEventListener('dragleave', handleGlobalDragLeave)
    document.addEventListener('drop', handleGlobalDrop)

    return () => {
      document.removeEventListener('dragenter', handleGlobalDragEnter)
      document.removeEventListener('dragover', handleGlobalDragOver)
      document.removeEventListener('dragleave', handleGlobalDragLeave)
      document.removeEventListener('drop', handleGlobalDrop)
    }
  }, [shouldListen, fileInputRef])

  return { isDragging }
}
