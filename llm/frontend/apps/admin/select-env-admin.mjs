import { execSync } from 'child_process'
import { dirname, resolve } from 'path'
import { fileURLToPath } from 'url'

import { select } from '@inquirer/prompts' 
import dotenv from 'dotenv'


const __dirname = dirname(fileURLToPath(import.meta.url))
dotenv.config({ path: resolve(__dirname, '.env.local') })

async function run() {
  try {
    // select 함수를 직접 호출합니다.
    const targetBackendUrl = await select({
      message: '--- admin 백엔드 서버 선택 ---',
      choices: [
        { name: 'mock-server', value: process.env.BACKEND_SERVER_LOCAL },
        { name: 'real-server', value: process.env.BACKEND_SERVER_DEVELOP },
      ],
    })

    console.log(`\n✅ 선택된 서버 URL : ${targetBackendUrl}\n`)

    // Next.js 개발 서버 실행
    execSync('next dev -p 4000', {
      stdio: 'inherit',
      env: {
        ...process.env,
        CHAT_API_URL: targetBackendUrl,
      },
    })
  } catch (error) {
    // Ctrl+C 등으로 종료했을 때 에러 처리
    if (error.name === 'ExitPromptError') {
      console.log('\n선택을 취소했습니다.')
    } else {
      console.error('\n에러 발생:', error)
    }
  }
}

run()
