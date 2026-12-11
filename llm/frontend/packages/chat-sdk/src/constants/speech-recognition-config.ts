export const speechRecognitionConfig = {
  lang: 'ko-KR',
  continuous: false,
  interimResults: true,
} as const

export const speechRecognitionMessages = {
  statusLabel: {
    idle: '음성 입력',
    listening: '듣고 있어요',
    processing: '변환 중...',
  },
  permissionDialog: {
    title: '마이크 사용 안내',
    description:
      '음성으로 질문을 입력하려면 마이크 권한이 필요합니다.\n허용하시면 음성 입력을 시작합니다.',
    confirm: '음성 입력 시작',
    cancel: '취소',
  },
  permissionDenied: {
    title: '마이크 권한이 차단되어 있어요',
    description: '브라우저 설정에서 마이크 권한을 허용한 뒤 다시 시도해 주세요.',
    confirm: '확인',
  },
  error: {
    notAllowed: '마이크 권한이 거부되었습니다.\n브라우저 설정에서 권한을 허용해 주세요.',
    audioCapture: '마이크를 찾을 수 없습니다.\n마이크 연결 상태를 확인해 주세요.',
    noSpeech: '음성이 감지되지 않았습니다.\n다시 시도해 주세요.',
    network: '네트워크 오류로 음성 인식에 실패했습니다.\n잠시 후 다시 시도해 주세요.',
    unknown: '음성 인식 중 오류가 발생했습니다.\n다시 시도해 주세요.',
  },
  unsupported:
    '현재 브라우저에서는 음성 입력을 지원하지 않습니다.\nChrome 또는 Edge를 이용해 주세요.',
} as const
