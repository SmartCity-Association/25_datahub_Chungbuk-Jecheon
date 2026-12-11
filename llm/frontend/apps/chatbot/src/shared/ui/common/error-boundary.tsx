import React, { type PropsWithChildren } from 'react'

import { logger } from 'chat-sdk/logging'
import { Button } from '@/shared/ui/atom/button'

export type ErrorBoundaryProps = {
  fallback?: React.ReactNode | ((error: Error) => React.ReactNode)
}

type State = { hasError: boolean; error: Error | null }

export class ErrorBoundary extends React.Component<PropsWithChildren<ErrorBoundaryProps>, State> {
  constructor(props: PropsWithChildren<ErrorBoundaryProps>) {
    super(props)
    this.state = { hasError: false, error: null }
  }
  static getDerivedStateFromError(error: Error) {
    // Update state so the next render will show the fallback UI
    return { hasError: true, error }
  }
  componentDidCatch(error: Error) {
    logger.error('react_error_boundary', { errorName: error.name })
  }

  render() {
    if (this.state.hasError) {
      const { fallback } = this.props
      if (typeof fallback === 'function') return fallback(this.state.error!)

      return (
        fallback ?? (
          <div className="space-y-3">
            <h2 className="text-muted-foreground">오류가 발생했습니다.</h2>
            <Button onClick={() => this.setState({ hasError: false })}>다시 시도</Button>
          </div>
        )
      )
    }

    // Return children components in case of no error

    return this.props.children
  }
}
